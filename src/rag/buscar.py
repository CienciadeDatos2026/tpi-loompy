"""Búsqueda híbrida: coseno exacto, BM25 y fusión por rango recíproco."""

from __future__ import annotations

import math
import re
import time

import numpy as np
import pandas as pd

from src.config import ARTIFACTS
from src.rag.constantes import RRF_K, TEMAS_NORMA, TOP_CONTEXTO, TOP_RECUPERAR, UMBRAL_DENSO, UMBRAL_LEXICO
from src.rag.indice import asegurar_indice, cargar_modelo, leer_puntero
from src.rag.texto import sin_acentos

_STOP = {
    "a", "al", "algo", "ante", "con", "como", "de", "del", "el", "ella", "en", "es",
    "esa", "ese", "eso", "esta", "este", "esto", "ha", "hay", "la", "las", "le", "lo",
    "los", "mas", "me", "mi", "muy", "o", "para", "por", "que", "se", "si", "su", "sus",
    "te", "un", "una", "y", "ya", "no", "cual", "cuando", "donde",
}


_MATERIAL: dict | None = None
_LEXICO: dict[tuple, tuple[_BM25, list[str]]] = {}


def precalentar() -> None:
    """Deja el hash del corpus, la matriz y el modelo de embeddings listos antes de la primera pregunta."""
    asegurar_indice()
    if (ARTIFACTS / "rag" / "vectores.npy").exists():
        _material()
    try:
        cargar_modelo()
    except Exception:
        return


def _material() -> dict:
    global _MATERIAL
    carpeta = ARTIFACTS / "rag"
    npy = carpeta / "vectores.npy"
    parquet = carpeta / "fragmentos.parquet"
    firma = (npy.stat().st_mtime_ns, npy.stat().st_size, parquet.stat().st_mtime_ns)
    if _MATERIAL is not None and _MATERIAL["firma"] == firma:
        return _MATERIAL
    fragmentos = pd.read_parquet(parquet)
    matriz = np.asarray(np.load(npy), dtype=np.float32)
    normas = np.linalg.norm(matriz, axis=1, keepdims=True)
    np.maximum(normas, 1e-9, out=normas)
    _MATERIAL = {"firma": firma, "fragmentos": fragmentos, "matriz": matriz / normas}
    return _MATERIAL


def recuperar(
    pregunta: str,
    k: int = TOP_CONTEXTO,
    tema: str | None = None,
    solo_vigentes: bool = True,
) -> dict:
    """Devuelve los fragmentos fusionados, sin llamar al modelo generativo."""
    temas = temas_de_pregunta(pregunta) if tema is None else []
    if len(temas) >= 2:
        return _recuperar_compuesta(pregunta, k, temas[:2], solo_vigentes)
    asegurar_indice()
    cargado = _material()
    fragmentos = cargado["fragmentos"]
    matriz = cargado["matriz"]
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
    densos, motor_denso = _densos(consulta, matriz, corpus, n)
    lexicos = _lexicos(pregunta, corpus, n, tema)
    fusion = _fusionar(densos, lexicos, corpus)
    enviados = fusion[: max(k, 1)]
    ms_recuperacion = int((time.perf_counter() - inicio) * 1000)
    base = "hibrido" if motor_denso == "chroma" else "hibrido_matriz"
    return {
        "citas": enviados,
        "modo": f"{base}:{ambito}",
        "version_manual": puntero.get("version_manual"),
        "coleccion": puntero.get("coleccion"),
        "sin_evidencia_suficiente": _sin_evidencia(pregunta, enviados),
        "tiempos_ms": {"embedding": ms_embedding, "recuperacion": ms_recuperacion},
        "temas": [tema] if tema else [],
        "conflicto_potencial": _conflicto(enviados),
    }


_PISTAS_NORMA = (
    "25326", "25.326", "1558", "habeas", "datos personales",
    "codigo civil", "codigo urbanistico", "codigo de edificacion",
    "ley 6100", "ley 6764", "ley 26994", "edificacion", "urbanistico",
    "decreto",
)
# La primera pista que aparece no define el orden: se juntan los temas distintos.
# Las pistas son literales, sin acentos. "comparable" no matchea "comparar".
_TEMAS_PREGUNTA = (
    ("proteccion_datos", ("25326", "25.326", "1558", "habeas", "datos personales", "proteccion de datos", "la ley")),
    ("codigo_civil", ("codigo civil", "26994")),
    ("urbanismo", ("urbanistic", "codigo urban")),
    ("edificacion", ("codigo de edificacion", "edificacion", "pasamanos")),
    ("datos_prohibidos", ("visita", "favorito", "precio pedido", "datos prohib", "no se pueden usar", "no se puede usar")),
    ("datos_permitidos", ("datos si", "datos del aviso", "si se usan")),
    ("alerta", ("alerta", "15%", "quince porciento")),
    ("comparables", ("comparable", "seis meses")),
    ("rango", ("sobreprecio", "subprecio", "techo del rango", "piso del rango", "el rango")),
)
_TOPE_COMPUESTO = 6
_REGLAS_PERMISO = (
    "no se puede", "no entran", "no se usa", "no mueven", "prohib",
    "hacer trampa", "puede mirar", "si se usan", "se pueden usar", "no entra",
)
_VOCABULARIOS: dict[str, set[str]] = {}


def temas_de_pregunta(pregunta: str) -> list[str]:
    """Temas que la pregunta nombra. Dos o más disparan una búsqueda por tema."""
    texto = sin_acentos(pregunta.lower())
    return [tema for tema, pistas in _TEMAS_PREGUNTA if any(pista in texto for pista in pistas)]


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


def _densos(consulta, matriz, corpus, n):
    if corpus.empty:
        return [], "matriz"
    norma = float(np.linalg.norm(consulta))
    if norma <= 1e-9:
        return [], "matriz"
    puntajes = matriz[corpus["_pos"].to_numpy(dtype=np.int64)] @ (consulta / norma)
    n = min(n, len(puntajes))
    mejores = np.argpartition(-puntajes, n - 1)[:n]
    mejores = mejores[np.argsort(-puntajes[mejores])]
    identificadores = corpus["id_fragmento"].astype(str).to_numpy()
    ordenados = [(identificadores[int(pos)], float(puntajes[int(pos)])) for pos in mejores]
    puntero = leer_puntero()
    motor = "chroma" if puntero.get("motor") == "chroma" and puntero.get("coleccion") else "matriz"
    return ordenados, motor


def _clave_lexica(corpus: pd.DataFrame, tema: str | None) -> tuple:
    version = str(corpus["version_manual"].iloc[0]) if "version_manual" in corpus.columns and len(corpus) else ""
    primero = str(corpus["id_fragmento"].iloc[0]) if len(corpus) else ""
    ultimo = str(corpus["id_fragmento"].iloc[-1]) if len(corpus) else ""
    return (version, tema or "", len(corpus), primero, ultimo)


def _lexicos(pregunta: str, corpus: pd.DataFrame, n: int, tema: str | None = None) -> list[tuple[str, float]]:
    if corpus.empty:
        return []
    clave = _clave_lexica(corpus, tema)
    guardado = _LEXICO.get(clave)
    if guardado is None:
        documentos = [tokenizar(texto) for texto in corpus["texto"].astype(str)]
        guardado = (_BM25(documentos), corpus["id_fragmento"].astype(str).tolist())
        _LEXICO[clave] = guardado
    motor, identificadores = guardado
    puntajes = motor.puntajes(tokenizar(pregunta))
    orden = np.argsort(-np.asarray(puntajes))
    salida = []
    for pos in orden[:n]:
        if puntajes[pos] <= 0:
            break
        salida.append((identificadores[int(pos)], float(puntajes[pos])))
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


def _recuperar_compuesta(pregunta: str, k: int, temas: list[str], solo_vigentes: bool) -> dict:
    """Dos búsquedas acotadas por tema, unidas y sin ids repetidos."""
    tope = min(_TOPE_COMPUESTO, max(k, 1) + 2)
    parciales = [recuperar(pregunta, k=k, tema=tema, solo_vigentes=solo_vigentes) for tema in temas]
    por_id: dict[str, dict] = {}
    for parcial in parciales:
        for cita in parcial["citas"]:
            previo = por_id.get(cita["id"])
            if previo is None or cita["score_rrf"] > previo["score_rrf"]:
                por_id[cita["id"]] = cita
    citas = sorted(por_id.values(), key=lambda cita: (-cita["score_rrf"], -cita["score_denso"]))[:tope]
    primero = parciales[0]
    return {
        "citas": citas,
        "modo": "hibrido_compuesto:" + "+".join(temas),
        "version_manual": primero.get("version_manual"),
        "coleccion": primero.get("coleccion"),
        "sin_evidencia_suficiente": _sin_evidencia(pregunta, citas),
        "tiempos_ms": {
            "embedding": sum(parcial["tiempos_ms"]["embedding"] for parcial in parciales),
            "recuperacion": sum(parcial["tiempos_ms"]["recuperacion"] for parcial in parciales),
        },
        "temas": list(temas),
        "conflicto_potencial": _conflicto(citas),
    }


def _sin_evidencia(pregunta: str, citas: list[dict]) -> bool:
    if _fuera_de_alcance(pregunta):
        return True
    return not _hay_evidencia(citas) or not _cubre_pregunta(pregunta, citas)


def _fuera_de_alcance(pregunta: str) -> bool:
    """Preguntas que el manual no responde, aunque un fragmento cercano supere el umbral."""
    texto = sin_acentos(pregunta.lower())
    if "comision" in texto:
        return True
    if re.search(r"\bcuanto (vale|sale|cuesta)\b", texto):
        return True
    if "calcula el precio" in texto:
        return True
    if "country" in texto:
        return True
    if "publicar un aviso" in texto and "urbanistic" in texto:
        return True
    return False


def _cubre_pregunta(pregunta: str, citas: list[dict]) -> bool:
    """El umbral de similitud ya corrió. Acá se exige el dato que la pregunta nombra."""
    if not citas:
        return False
    if not _cantidades_cubiertas(pregunta, citas):
        return False
    if _pide_permiso(pregunta) and not _hay_regla_de_permiso(citas):
        return False
    return True


def _cantidades_cubiertas(pregunta: str, citas: list[dict]) -> bool:
    exigidas = _cantidades(pregunta)
    if not exigidas:
        return True
    presentes: set[str] = set()
    for cita in citas:
        presentes.update(_cantidades(str(cita.get("texto") or "")))
    if exigidas <= presentes:
        return True
    return _exceso_sobre_umbral(pregunta, exigidas, presentes)


def _exceso_sobre_umbral(pregunta: str, exigidas: set[str], presentes: set[str]) -> bool:
    """Un pedido del 20% se responde con la regla del 15%, que es el umbral."""
    texto = sin_acentos(pregunta.lower())
    if not any(pista in texto for pista in ("pide", "pedido", "dueno", "techo", "alerta", "desvio")):
        return False
    otras = {numero for numero in exigidas if not numero.endswith("%")}
    if not otras <= presentes:
        return False
    pedidas = {numero for numero in exigidas if numero.endswith("%") and numero not in presentes}
    umbrales = {numero for numero in presentes if numero.endswith("%")}
    if not pedidas or not umbrales:
        return False
    return all(
        any(float(pedida[:-1]) > float(umbral[:-1]) for umbral in umbrales)
        for pedida in pedidas
    )


def _cantidades(texto: str) -> set[str]:
    """Porcentajes y números largos. Un 6 suelto no cuenta: el manual escribe «seis»."""
    plano = sin_acentos(str(texto).lower())
    exigidas = {_canon_numero(numero + "%") for numero in re.findall(r"(\d+(?:[.,]\d+)?)\s*%", plano)}
    exigidas.update(
        _canon_numero(numero)
        for numero in re.findall(r"\d{1,3}(?:\.\d{3})+|\d{4,}", plano)
    )
    return {numero for numero in exigidas if numero}


def _canon_numero(token: str) -> str:
    porcentaje = token.endswith("%")
    cuerpo = token[:-1] if porcentaje else token
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", cuerpo):
        cuerpo = cuerpo.replace(".", "")
    elif "," in cuerpo and "." not in cuerpo:
        cuerpo = cuerpo.replace(",", ".")
    return cuerpo + ("%" if porcentaje else "")


def _pide_permiso(pregunta: str) -> bool:
    texto = sin_acentos(pregunta.lower())
    if re.search(r"\bno se puede", texto):
        return False
    return bool(re.search(r"\bpuedo\b|\bse puede\b", texto))


def _hay_regla_de_permiso(citas: list[dict]) -> bool:
    texto = sin_acentos(" ".join(str(cita.get("texto") or "") for cita in citas).lower())
    return any(regla in texto for regla in _REGLAS_PERMISO)


def _conflicto(citas: list[dict]) -> bool:
    manual = any(cita.get("tema") not in TEMAS_NORMA for cita in citas)
    norma = any(cita.get("tema") in TEMAS_NORMA for cita in citas)
    return manual and norma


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
        "temas": [],
        "conflicto_potencial": False,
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
