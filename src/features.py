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
from src.feature_engineering.text import _PATRONES_TEXTO, indicadores_texto, limpiar_html

__all__ = [
    "CATEGORICAS",
    "NUMERICAS",
    "OBJETIVO",
    "_PATRONES_TEXTO",
    "_base",
    "_derivar_dominio",
    "ajustar_tabular",
    "fijar_columnas",
    "indicadores_texto",
    "limpiar_html",
    "matriz",
    "metricas",
    "split_temporal",
]
