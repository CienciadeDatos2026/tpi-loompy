"""Paquete de Feature Engineering y modelado tabular (Entrega 2).

Organización modular en cuatro responsabilidades:
    1. ``preprocessing`` — features de dominio, recetas de Galli (raros, faltantes,
                           winsorización, imputación) y matriz numérica/one-hot.
    2. ``text``          — limpieza HTML e indicadores léxicos desde la descripción.
    3. ``evaluation``    — métricas (MAE/MAPE), split temporal, importancia y cortes por grupo.
    4. ``models``        — entrenamiento, experimentos (baseline, Ridge, HGB, controles) y bitácora.
"""

from src.feature_engineering.evaluation import (
    comparable,
    cuantiles_barrio,
    error_por_grupo,
    escalar,
    importancia_features,
    metricas,
    registrar_experimento,
    split_temporal,
)
from src.feature_engineering.models import (
    BITACORA,
    MODELO_DIR,
    SERVICIO,
    _estimador,
    _predecir,
    cargar_bitacora,
    entrenar,
    main,
)
from src.feature_engineering.preprocessing import (
    CATEGORICAS,
    NUMERICAS,
    OBJETIVO,
    ajustar_tabular,
    fijar_columnas,
    matriz,
)
from src.feature_engineering.text import (
    STOPWORDS_ES,
    indicadores_texto,
    limpiar_html,
    normalizar_unicode,
)

__all__ = [
    "BITACORA",
    "CATEGORICAS",
    "MODELO_DIR",
    "NUMERICAS",
    "OBJETIVO",
    "SERVICIO",
    "STOPWORDS_ES",
    "ajustar_tabular",
    "cargar_bitacora",
    "comparable",
    "cuantiles_barrio",
    "entrenar",
    "error_por_grupo",
    "escalar",
    "fijar_columnas",
    "importancia_features",
    "indicadores_texto",
    "limpiar_html",
    "main",
    "matriz",
    "metricas",
    "normalizar_unicode",
    "registrar_experimento",
    "split_temporal",
]
