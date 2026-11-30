"""Fachada de compatibilidad: re-exporta desde ``src.feature_engineering``."""

from src.feature_engineering.evaluation import metricas, split_temporal
from src.feature_engineering.preprocessing import (
    CATEGORICAS,
    NUMERICAS,
    OBJETIVO,
    _base,
    _derivar_dominio,
    ajustar_tabular,
    fijar_columnas,
    matriz,
)
from src.feature_engineering.text import (
    _PATRONES_TEXTO,
    STOPWORDS_ES,
    indicadores_texto,
    limpiar_html,
    normalizar_unicode,
)

__all__ = [
    "CATEGORICAS",
    "NUMERICAS",
    "OBJETIVO",
    "STOPWORDS_ES",
    "_PATRONES_TEXTO",
    "_base",
    "_derivar_dominio",
    "ajustar_tabular",
    "fijar_columnas",
    "indicadores_texto",
    "limpiar_html",
    "matriz",
    "metricas",
    "normalizar_unicode",
    "split_temporal",
]
