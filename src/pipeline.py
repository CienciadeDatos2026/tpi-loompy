"""Entrypoint del medallón.

Un comando: ``python -m src.pipeline``.
La lógica vive en ``src.medallion`` (bronze / silver / gold / awap).
"""

from __future__ import annotations

from src.medallion import _lookup_tasador, construir_bronze, construir_capas, main
from src.medallion.run import _cli

__all__ = [
    "main",
    "construir_bronze",
    "construir_capas",
    "_lookup_tasador",
]

if __name__ == "__main__":
    _cli()
