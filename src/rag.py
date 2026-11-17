"""RAG del manual de tasación. Fragmentos en Gold, embeddings en Chroma."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import ARTIFACTS, PUBLISHED

COLECCION = "manual_tasacion"
PREGUNTAS_EVAL = [
    "¿Qué datos no se pueden usar al sugerir el precio de una captación?",
    "¿Qué error conviene evitar primero, el sobreprecio o el subprecio?",
    "¿Cómo se lee el rango que devuelve la herramienta?",
    "¿Cuándo se dispara una alerta y quién la aprueba?",
    "¿De qué ventana salen los comparables?",
]
_MODELO = None


def indexar() -> dict:
    fragmentos = pd.read_parquet(PUBLISHED / "gold_fragmentos.parquet")
    if fragmentos.empty:
        raise RuntimeError("No hay fragmentos en Gold")
    modelo = _modelo()
    vectores = np.asarray(modelo.encode(fragmentos["texto"].tolist(), show_progress_bar=False), dtype=np.float32)
    carpeta = ARTIFACTS / "rag"
    carpeta.mkdir(parents=True, exist_ok=True)
    np.save(carpeta / "vectores.npy", vectores)
    fragmentos.to_parquet(carpeta / "fragmentos.parquet", index=False)
    ids = fragmentos["id_fragmento"].astype(str).tolist()
    try:
        import chromadb
        cliente = chromadb.PersistentClient(path=str(carpeta / "chroma"))
        coleccion = cliente.get_or_create_collection(COLECCION, metadata={"hnsw:space": "cosine"})
        coleccion.upsert(
            ids=ids,
            documents=fragmentos["texto"].tolist(),
            embeddings=vectores.tolist(),
            metadatas=[{"fuente": r.fuente, "titulo": r.titulo} for r in fragmentos.itertuples()],
        )
        motor = "chroma"
    except Exception as exc:
        (carpeta / "chroma_error.txt").write_text(str(exc), encoding="utf-8")
        motor = "numpy"
    return {"fragmentos": int(len(fragmentos)), "motor": motor}


def consultar(pregunta: str, k: int = 4) -> dict:
    if not (ARTIFACTS / "rag" / "vectores.npy").exists():
        indexar()
    modelo = _modelo()
    consulta = np.asarray(modelo.encode([pregunta], show_progress_bar=False)[0], dtype=np.float32)
    fragmentos = pd.read_parquet(ARTIFACTS / "rag" / "fragmentos.parquet")
    try:
        import chromadb
        cliente = chromadb.PersistentClient(path=str(ARTIFACTS / "rag" / "chroma"))
        coleccion = cliente.get_collection(COLECCION)
        encontrado = coleccion.query(query_embeddings=[consulta.tolist()], n_results=k)
        textos = encontrado["documents"][0]
        metas = encontrado["metadatas"][0]
        ids = encontrado["ids"][0]
        citas = [{"id": i, "fuente": m.get("fuente"), "titulo": m.get("titulo"), "texto": t} for i, m, t in zip(ids, metas, textos)]
    except Exception:
        matriz = np.load(ARTIFACTS / "rag" / "vectores.npy")
        normas = np.linalg.norm(matriz, axis=1) * np.linalg.norm(consulta)
        puntaje = matriz @ consulta / np.clip(normas, 1e-9, None)
        orden = np.argsort(-puntaje)[:k]
        citas = []
        for i in orden:
            fila = fragmentos.iloc[int(i)]
            citas.append({
                "id": fila["id_fragmento"],
                "fuente": fila["fuente"],
                "titulo": fila["titulo"],
                "texto": fila["texto"],
            })
    respuesta = _responder(pregunta, citas)
    return {"pregunta": pregunta, "respuesta": respuesta, "citas": citas}


def evaluar() -> list[dict]:
    if not (ARTIFACTS / "rag" / "vectores.npy").exists():
        indexar()
    salida = []
    for pregunta in PREGUNTAS_EVAL:
        resultado = consultar(pregunta)
        cita = bool(resultado["citas"])
        salida.append({
            "pregunta": pregunta,
            "responde": bool(resultado["respuesta"].strip()),
            "cita": cita,
            "fuente": resultado["citas"][0]["id"] if cita else None,
        })
    return salida


def _responder(pregunta: str, citas: list[dict]) -> str:
    contexto = "\n\n".join(f"[{c['id']}] {c['texto']}" for c in citas)
    try:
        from src.llm import completar
        sistema = (
            "Respondé en español, breve, solo con el manual de tasación que te paso. "
            "Citá el id del fragmento entre corchetes. Si el manual no alcanza, decilo."
        )
        return completar(sistema, f"Pregunta: {pregunta}\n\nFragmentos:\n{contexto}")
    except Exception:
        primero = citas[0]
        return f"{primero['texto']}\n\nFuente: {primero['id']}"


def _modelo():
    global _MODELO
    if _MODELO is None:
        from sentence_transformers import SentenceTransformer
        _MODELO = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
    return _MODELO


def main() -> None:
    print(indexar())


if __name__ == "__main__":
    main()
