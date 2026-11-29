"""Búsqueda híbrida: coseno exacto, BM25 y fusión por rango recíproco."""

from __future__ import annotations

import math
import re
import time

import numpy as np
import pandas as pd

from src.config import ARTIFACTS
from src.rag.constantes import RRF_K, TEMAS_NORMA, TOP_CONTEXTO, TOP_RECUPERAR, UMBRAL_DENSO, UMBRAL_LEXICO
from src.rag.indice import asegurar_indice, cargar_modelo, chroma_responde, leer_puntero
from src.rag.texto import sin_acentos

_STOP = {
    "a", "al", "algo", "ante", "con", "como", "de", "del", "el", "ella", "en", "es",
    "esa", "ese", "eso", "esta", "este", "esto", "ha", "hay", "la", "las", "le", "lo",
    "los", "mas", "me", "mi", "muy", "o", "para", "por", "que", "se", "si", "su", "sus",
    "te", "un", "una", "y", "ya", "no", "cual", "cuando", "donde",
}


def recuperar(
    pregunta: str,
    k: int = TOP_CONTEXTO,
    tema: str | None = None,
    solo_vigentes: bool = True,
) -> dict:
    """Devuelve los fragmentos fusionados, sin llamar al modelo generativo."""
    asegurar_indice()
    carpeta = ARTIFACTS / "rag"
    fragmentos = pd.read_parquet(carpeta / "fragmentos.parquet")
    matriz = np.load(carpeta / "vectores.npy")
    puntero = leer_puntero()
    corpus = _filtrar(fragmentos, tema, solo_vigentes)
    ambito = "filtrado" if tema else ambito_pregunta(pregunta, corpus)
    if tema is None:
        corpus = _restringir_corpus(corpus, ambito)
    if corpus.empty or len(matriz) != len(fragmentos):
        return _vacio(puntero, "sin_corpus")

    inicio_embedding = time.perf_counter()
    consulta = np.asarray(cargar_modelo().encode([pregunta], show_progress_bar=False)[0], dtype=np.float32)
    ms_embedding = int((time.perf_counter() - inicio_embedding) * 1000)
    inicio = time.perf_counter()
    n = min(TOP_RECUPERAR, len(corpus))
    densos, motor_denso = _densos(consulta, matriz, corpus, n, tema, solo_vigentes)
    lexicos = _lexicos(pregunta, corpus, n)
    fusion = _fusionar(densos, lexicos, corpus)
    enviados = fusion[: max(k, 1)]
    ms_recuperacion = int((time.perf_counter() - inicio) * 1000)
    base = "hibrido" if motor_denso == "chroma" else "hibrido_matriz"
    return {
        "citas": enviados,
        "modo": f"{base}:{ambito}",
        "version_manual": puntero.get("version_manual"),
        "coleccion": puntero.get("coleccion"),
        "sin_evidencia_suficiente": not _hay_evidencia(enviados),
        "tiempos_ms": {"embedding": ms_embedding, "recuperacion": ms_recuperacion},
    }


_PISTAS_NORMA = (
    "25326", "25.326", "1558", "habeas", "datos personales",
    "codigo civil", "codigo urbanistico", "codigo de edificacion",
    "ley 6100", "ley 6764", "ley 26994", "edificacion", "urbanistico",
    "decreto",
)
_VOCABULARIOS: dict[str, set[str]] = {}


def ambito_pregunta(pregunta: str, corpus: pd.DataFrame | None = None) -> str:
    """Elige manual o normativa según lo que la pregunta nombra y las palabras que usa."""
    texto = sin_acentos(pregunta.lower())
    if any(pista in texto for pista in _PISTAS_NORMA):
        return "norma"
    if corpus is None or "tema" not in corpus.columns or corpus.empty:
        return "manual"
    tokens = [token for token in tokenizar(pregunta) if len(token) >= 4]
    if not tokens:
        return "manual"
    if _algun_token_cubre(tokens, _vocabulario(corpus, manual=True)):
        return "manual"
    if _algun_token_cubre(tokens, _vocabulario(corpus, manual=False)):
        return "norma"
    return "manual"


def _vocabulario(corpus: pd.DataFrame, manual: bool) -> set[str]:
    es_norma = corpus["tema"].isin(TEMAS_NORMA)
    textos = corpus.loc[~es_norma if manual else es_norma, "texto"]
    version = str(corpus["version_manual"].iloc[0]) if "version_manual" in corpus.columns else ""
    clave = f"{'manual' if manual else 'norma'}:{version}:{len(textos)}"
    guardado = _VOCABULARIOS.get(clave)
    if guardado is not None:
        return guardado
    vocabulario: set[str] = set()
    for texto in textos.astype(str):
        vocabulario.update(tokenizar(texto))
    _VOCABULARIOS[clave] = vocabulario
    return vocabulario


def _algun_token_cubre(tokens: list[str], vocabulario: set[str]) -> bool:
    return any(_cubre(token, vocabulario) for token in tokens)


def _cubre(token: str, vocabulario: set[str]) -> bool:
    if token in vocabulario:
        return True
    if len(token) < 4:
        return False
    return any(len(palabra) >= 4 and palabra.startswith(token) for palabra in vocabulario)


def tokenizar(texto: str) -> list[str]:
    plano = sin_acentos(str(texto).lower().replace("m²", "m2"))
    plano = re.sub(r"(\d+(?:[.,]\d+)?)\s*%", r" \1% ", plano)
    tokens = re.findall(r"\d+%|\d+(?:[.,]\d+)?|[a-z][a-z0-9]*", plano)
    return [token for token in tokens if token not in _STOP and len(token) > 1]


def _densos(consulta, matriz, corpus, n, tema, solo_vigentes):
    posiciones = {str(fila["id_fragmento"]): int(fila["_pos"]) for fila in corpus.to_dict(orient="records")}
    ordenados = sorted(
        ((identificador, _coseno(matriz[pos], consulta)) for identificador, pos in posiciones.items()),
        key=lambda par: -par[1],
    )
    if chroma_responde(consulta, n, tema, solo_vigentes):
        return ordenados[:n], "chroma"
    return ordenados[:n], "matriz"


def _lexicos(pregunta: str, corpus: pd.DataFrame, n: int) -> list[tuple[str, float]]:
    documentos = [tokenizar(texto) for texto in corpus["texto"].astype(str)]
    if not documentos:
        return []
    motor = _BM25(documentos)
    puntajes = motor.puntajes(tokenizar(pregunta))
    orden = np.argsort(-np.asarray(puntajes))
    salida = []
    for pos in orden[:n]:
        if puntajes[pos] <= 0:
            continue
        salida.append((str(corpus.iloc[int(pos)]["id_fragmento"]), float(puntajes[pos])))
    return salida


def _fusionar(densos, lexicos, corpus) -> list[dict]:
    listas = [[ident for ident, _ in densos], [ident for ident, _ in lexicos]]
    rrf: dict[str, float] = {}
    for lista in listas:
        for puesto, identificador in enumerate(lista, start=1):
            rrf[identificador] = rrf.get(identificador, 0.0) + 1.0 / (RRF_K + puesto)
    denso = dict(densos)
    lexico = dict(lexicos)
    por_id = {str(fila["id_fragmento"]): fila for fila in corpus.to_dict(orient="records")}
    citas = []
    for identificador in sorted(rrf, key=lambda item: -rrf[item]):
        fila = por_id.get(identificador)
        if fila is None:
            continue
        citas.append({
            "id": identificador,
            "fuente": fila.get("fuente"),
            "documento": fila.get("documento") or fila.get("fuente"),
            "titulo": fila.get("titulo"),
            "seccion": fila.get("seccion"),
            "tema": fila.get("tema"),
            "version_manual": fila.get("version_manual"),
            "texto": fila.get("texto"),
            "pagina": int(fila.get("pagina") or 0),
            "score_denso": round(float(denso.get(identificador, 0.0)), 4),
            "score_lexico": round(float(lexico.get(identificador, 0.0)), 4),
            "score_rrf": round(float(rrf[identificador]), 6),
        })
    return citas


def _hay_evidencia(citas: list[dict]) -> bool:
    if not citas:
        return False
    return (
        max(cita["score_denso"] for cita in citas) >= UMBRAL_DENSO
        or max(cita["score_lexico"] for cita in citas) >= UMBRAL_LEXICO
    )


def _restringir_corpus(corpus: pd.DataFrame, ambito: str) -> pd.DataFrame:
    if "tema" not in corpus.columns or corpus.empty:
        return corpus
    es_norma = corpus["tema"].isin(TEMAS_NORMA)
    elegido = corpus[es_norma] if ambito == "norma" else corpus[~es_norma]
    if elegido.empty:
        return corpus
    return elegido.reset_index(drop=True)


def _filtrar(fragmentos: pd.DataFrame, tema: str | None, solo_vigentes: bool) -> pd.DataFrame:
    salida = fragmentos.copy()
    salida["_pos"] = np.arange(len(salida))
    if solo_vigentes and "vigente" in salida.columns:
        salida = salida[salida["vigente"].astype(bool)]
    if tema and "tema" in salida.columns:
        salida = salida[salida["tema"].astype(str) == tema]
    return salida.reset_index(drop=True)


def _coseno(vector: np.ndarray, consulta: np.ndarray) -> float:
    norma = float(np.linalg.norm(vector) * np.linalg.norm(consulta))
    if norma <= 1e-9:
        return 0.0
    return float(np.dot(vector, consulta) / norma)


def _vacio(puntero: dict, modo: str) -> dict:
    return {
        "citas": [],
        "modo": modo,
        "version_manual": puntero.get("version_manual"),
        "coleccion": puntero.get("coleccion"),
        "sin_evidencia_suficiente": True,
        "tiempos_ms": {"embedding": 0, "recuperacion": 0},
    }


class _BM25:
    def __init__(self, documentos: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.n = len(documentos)
        self.largos = [len(doc) for doc in documentos]
        self.promedio = (sum(self.largos) / self.n) if self.n else 0.0
        df: dict[str, int] = {}
        for doc in documentos:
            for token in set(doc):
                df[token] = df.get(token, 0) + 1
        self.idf = {
            token: math.log(1 + (self.n - freq + 0.5) / (freq + 0.5))
            for token, freq in df.items()
        }
        self.tfs = [self._tf(doc) for doc in documentos]

    def puntajes(self, consulta: list[str]) -> list[float]:
        salida = []
        for tf, largo in zip(self.tfs, self.largos):
            score = 0.0
            for token in consulta:
                frecuencia = tf.get(token, 0)
                if not frecuencia:
                    continue
                idf = self.idf.get(token, 0.0)
                norma = 1 - self.b + self.b * (largo / self.promedio if self.promedio else 1)
                score += idf * (frecuencia * (self.k1 + 1)) / (frecuencia + self.k1 * norma)
            salida.append(score)
        return salida

    @staticmethod
    def _tf(doc: list[str]) -> dict[str, int]:
        conteo: dict[str, int] = {}
        for token in doc:
            conteo[token] = conteo.get(token, 0) + 1
        return conteo
