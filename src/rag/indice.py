"""Embeddings, Chroma y el puntero a la colección vigente."""

from __future__ import annotations

import hashlib
import json
import shutil
import threading
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from src.config import ARTIFACTS
from src.rag.constantes import COLECCION, GATE_COBERTURA, GATE_HIT, GATE_RECALL, MODELO_EMBEDDING
from src.rag.corpus import refrescar_fragmentos_publicados, version_manual_actual

_MODELO = None
_INDEXANDO = False
_MODELO_LOCK = threading.Lock()


def indexar() -> dict:
    """Reconstruye el índice y solo deja activa la versión si pasa el gate."""
    global _INDEXANDO
    if _INDEXANDO:
        return {"gate": False, "motivos": ["reentrada"]}
    _INDEXANDO = True
    try:
        return _indexar()
    finally:
        _INDEXANDO = False


def _indexar() -> dict:
    fragmentos = refrescar_fragmentos_publicados()
    version = str(fragmentos["version_manual"].iloc[0])
    modelo = cargar_modelo()
    inicio = time.perf_counter()
    vectores = np.asarray(
        modelo.encode(fragmentos["texto"].tolist(), show_progress_bar=False),
        dtype=np.float32,
    )
    ms_embedding = int((time.perf_counter() - inicio) * 1000)
    carpeta = ARTIFACTS / "rag"
    carpeta.mkdir(parents=True, exist_ok=True)
    respaldo = _respaldar(carpeta)
    np.save(carpeta / "vectores.npy", vectores)
    _guardar_diff(carpeta, fragmentos)
    fragmentos.to_parquet(carpeta / "fragmentos.parquet", index=False)
    nombre = f"{COLECCION}_{version}"
    try:
        import chromadb

        cliente = chromadb.PersistentClient(path=str(carpeta / "chroma"))
        coleccion = cliente.get_or_create_collection(
            nombre,
            metadata={"hnsw:space": "cosine", "version_manual": version},
        )
        _upsert(coleccion, fragmentos, vectores)
        motor = "chroma"
        coleccion_activa = nombre
    except Exception as exc:
        (carpeta / "chroma_error.txt").write_text(str(exc), encoding="utf-8")
        motor = "numpy"
        coleccion_activa = None
    _escribir_puntero(carpeta, {
        "coleccion": coleccion_activa,
        "version_manual": version,
        "fragmentos": int(len(fragmentos)),
        "motor": motor,
        "modelo_embedding": MODELO_EMBEDDING,
        "actualizado_en": datetime.now(timezone.utc).isoformat(),
    })
    try:
        from src.rag.evaluacion import evaluar, metricas

        numeros = metricas(evaluar(generar=False))
    except Exception:
        if respaldo:
            _restaurar(carpeta, respaldo)
        raise
    ok, motivos = _aprueba(numeros)
    (carpeta / "gate_ultima.json").write_text(
        json.dumps({"ok": ok or not respaldo, "motivos": motivos, "metricas": numeros, "version": version}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if ok or not respaldo:
        _limpiar_respaldo(respaldo)
        return _informe(fragmentos, motor, version, coleccion_activa, ms_embedding, ok, motivos, numeros)
    _restaurar(carpeta, respaldo)
    puntero = leer_puntero()
    puntero["version_rechazada"] = version
    puntero["gate_motivo"] = motivos
    _escribir_puntero(carpeta, puntero)
    return _informe(fragmentos, motor, puntero.get("version_manual"), puntero.get("coleccion"), ms_embedding, False, motivos, numeros)


def _informe(fragmentos, motor, version, coleccion, ms_embedding, ok, motivos, numeros) -> dict:
    return {
        "fragmentos": int(len(fragmentos)),
        "motor": motor,
        "version_manual": version,
        "coleccion": coleccion,
        "embedding_ms": ms_embedding,
        "gate": ok,
        "motivos": motivos,
        "metricas": numeros,
    }


def asegurar_indice() -> None:
    if _INDEXANDO:
        return
    puntero = leer_puntero()
    vectores = ARTIFACTS / "rag" / "vectores.npy"
    actual = version_manual_actual()
    if puntero.get("version_rechazada") == actual and vectores.exists():
        return
    if not vectores.exists() or puntero.get("version_manual") != actual:
        indexar()


def cargar_modelo():
    global _MODELO
    if _MODELO is not None:
        return _MODELO
    with _MODELO_LOCK:
        if _MODELO is None:
            from sentence_transformers import SentenceTransformer
            _MODELO = SentenceTransformer(MODELO_EMBEDDING)
    return _MODELO


def leer_puntero() -> dict:
    ruta = ARTIFACTS / "rag" / "coleccion_activa.json"
    if not ruta.exists():
        return {}
    return json.loads(ruta.read_text(encoding="utf-8"))


def chroma_responde(consulta, n: int, tema: str | None, solo_vigentes: bool) -> bool:
    try:
        import chromadb

        puntero = leer_puntero()
        nombre = puntero.get("coleccion")
        if not nombre or puntero.get("motor") != "chroma":
            return False
        cliente = chromadb.PersistentClient(path=str(ARTIFACTS / "rag" / "chroma"))
        coleccion = cliente.get_collection(nombre)
        donde = _where(tema, solo_vigentes)
        kwargs = {"query_embeddings": [consulta.tolist()], "n_results": n}
        if donde:
            kwargs["where"] = donde
        encontrado = coleccion.query(**kwargs)
        return bool(encontrado["ids"] and encontrado["ids"][0])
    except Exception:
        return False


def _escribir_puntero(carpeta, puntero: dict) -> None:
    (carpeta / "coleccion_activa.json").write_text(
        json.dumps(puntero, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _respaldar(carpeta) -> dict[str, object]:
    respaldo = {}
    for nombre in ("vectores.npy", "fragmentos.parquet", "coleccion_activa.json"):
        origen = carpeta / nombre
        if not origen.exists():
            continue
        destino = carpeta / f"{nombre}.bak"
        shutil.copy2(origen, destino)
        respaldo[nombre] = destino
    return respaldo


def _restaurar(carpeta, respaldo: dict) -> None:
    for nombre, origen in respaldo.items():
        shutil.copy2(origen, carpeta / nombre)


def _limpiar_respaldo(respaldo: dict) -> None:
    for origen in respaldo.values():
        origen.unlink(missing_ok=True)


def _aprueba(numeros: dict) -> tuple[bool, list[str]]:
    motivos = []
    for clave, piso in (
        ("hit_at_k", GATE_HIT),
        ("recall_at_k", GATE_RECALL),
        ("cobertura_frases", GATE_COBERTURA),
    ):
        valor = numeros.get(clave)
        if valor is None or valor < piso:
            motivos.append(f"{clave}={valor} (mínimo {piso})")
    if numeros.get("abstenciones_incorrectas"):
        motivos.append(f"abstenciones_incorrectas={numeros.get('abstenciones_incorrectas')}")
    return not motivos, motivos


def _guardar_diff(carpeta, fragmentos: pd.DataFrame) -> None:
    """Compara el parquet vigente con el que se está por publicar."""
    anterior = carpeta / "fragmentos.parquet"
    if not anterior.exists() or "id_fragmento" not in fragmentos.columns:
        return
    viejo = pd.read_parquet(anterior)
    if viejo.empty or "id_fragmento" not in viejo.columns or "texto" not in viejo.columns:
        return
    version_anterior = str(viejo["version_manual"].iloc[0]) if "version_manual" in viejo.columns else ""
    version_actual = str(fragmentos["version_manual"].iloc[0]) if "version_manual" in fragmentos.columns else ""
    if version_anterior == version_actual:
        return
    hashes_viejos = _hashes(viejo)
    hashes_nuevos = _hashes(fragmentos)
    ids_viejos = set(hashes_viejos)
    ids_nuevos = set(hashes_nuevos)
    reporte = {
        "version_anterior": version_anterior,
        "version_actual": version_actual,
        "agregados": sorted(ids_nuevos - ids_viejos),
        "eliminados": sorted(ids_viejos - ids_nuevos),
        "modificados": sorted(
            identificador
            for identificador in ids_viejos & ids_nuevos
            if hashes_viejos[identificador] != hashes_nuevos[identificador]
        ),
    }
    viejo.to_parquet(carpeta / "fragmentos_anterior.parquet", index=False)
    (carpeta / "diff_version.json").write_text(
        json.dumps(reporte, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _hashes(tabla: pd.DataFrame) -> dict[str, str]:
    return {
        str(identificador): hashlib.sha256(str(texto).encode("utf-8")).hexdigest()[:12]
        for identificador, texto in zip(tabla["id_fragmento"], tabla["texto"], strict=True)
    }


def _upsert(coleccion, fragmentos: pd.DataFrame, vectores: np.ndarray, tamano: int = 400) -> None:
    filas = fragmentos.to_dict(orient="records")
    textos = fragmentos["texto"].astype(str).tolist()
    ids = fragmentos["id_fragmento"].astype(str).tolist()
    for inicio in range(0, len(filas), tamano):
        fin = inicio + tamano
        coleccion.upsert(
            ids=ids[inicio:fin],
            documents=textos[inicio:fin],
            embeddings=vectores[inicio:fin].tolist(),
            metadatas=[_metadata(fila) for fila in filas[inicio:fin]],
        )


def _metadata(fila: dict) -> dict:
    return {
        "fuente": str(fila.get("fuente") or ""),
        "titulo": str(fila.get("titulo") or ""),
        "documento": str(fila.get("documento") or fila.get("fuente") or ""),
        "version_manual": str(fila.get("version_manual") or ""),
        "seccion": str(fila.get("seccion") or ""),
        "tema": str(fila.get("tema") or "general"),
        "vigente": bool(fila.get("vigente", True)),
        "orden": int(fila.get("orden") or 0),
        "n_fragmento": int(fila.get("n_fragmento") or 1),
        "pagina": int(fila.get("pagina") or 0),
    }


def _where(tema: str | None, solo_vigentes: bool) -> dict | None:
    clausulas = []
    if solo_vigentes:
        clausulas.append({"vigente": True})
    if tema:
        clausulas.append({"tema": tema})
    if not clausulas:
        return None
    if len(clausulas) == 1:
        return clausulas[0]
    return {"$and": clausulas}
