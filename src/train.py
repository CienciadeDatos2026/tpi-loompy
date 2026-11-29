"""Fachada de compatibilidad: re-exporta desde ``src.feature_engineering.models``."""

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

__all__ = [
    "BITACORA",
    "MODELO_DIR",
    "SERVICIO",
    "_estimador",
    "_predecir",
    "cargar_bitacora",
    "entrenar",
    "main",
]

if __name__ == "__main__":
    main()
