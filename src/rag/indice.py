"""Embeddings, Chroma y el puntero a la colección vigente."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from src.config import ARTIFACTS
from src.rag.constantes import COLECCION, MODELO_EMBEDDING
from src.rag.corpus import refrescar_fragmentos_publicados, version_manual_actual

_MODELO = None


def indexar() -> dict:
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
    np.save(carpeta / "vectores.npy", vectores)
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
    puntero = {
        "coleccion": coleccion_activa,
        "version_manual": version,
        "fragmentos": int(len(fragmentos)),
        "motor": motor,
        "modelo_embedding": MODELO_EMBEDDING,
        "actualizado_en": datetime.now(timezone.utc).isoformat(),
    }
    (carpeta / "coleccion_activa.json").write_text(
        json.dumps(puntero, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {
        "fragmentos": int(len(fragmentos)),
        "motor": motor,
        "version_manual": version,
        "coleccion": coleccion_activa,
        "embedding_ms": ms_embedding,
    }


def asegurar_indice() -> None:
    puntero = leer_puntero()
    vectores = ARTIFACTS / "rag" / "vectores.npy"
    if not vectores.exists() or puntero.get("version_manual") != version_manual_actual():
        indexar()


def cargar_modelo():
    global _MODELO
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
