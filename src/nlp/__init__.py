"""Paquete de procesamiento de lenguaje natural para tasación (Entrega 3).

Organización modular en cuatro responsabilidades:
    1. ``representations`` — TF-IDF, LSI (TruncatedSVD), stacking Ridge OOF e interpretabilidad.
    2. ``embeddings``      — embeddings densos multilingües (MiniLM) con cache y compresión.
    3. ``inference``       — empaquetado, calibración de residuales e inferencia en USD/m².
    4. ``pipeline``        — ablación progresiva, selección del modelo servido y bitácora.
"""

from src.nlp.embeddings import calcular_embeddings, embedder, recortar, stacking_embeddings_ridge
from src.nlp.inference import (
    MODELO_TEXTO,
    base_tabular,
    construir_paquete,
    desde_objetivo,
    guardar_paquete,
    objetivo_modelo,
    predecir_texto,
)
from src.nlp.pipeline import UMBRAL_MEJORA, entrenar_texto, main
from src.nlp.representations import (
    ajustar_svd,
    crudo,
    extraer_terminos_influyentes,
    stacking_tfidf_ridge,
)

__all__ = [
    "MODELO_TEXTO",
    "UMBRAL_MEJORA",
    "ajustar_svd",
    "base_tabular",
    "calcular_embeddings",
    "construir_paquete",
    "crudo",
    "desde_objetivo",
    "embedder",
    "entrenar_texto",
    "extraer_terminos_influyentes",
    "guardar_paquete",
    "main",
    "objetivo_modelo",
    "predecir_texto",
    "recortar",
    "stacking_embeddings_ridge",
    "stacking_tfidf_ridge",
]
