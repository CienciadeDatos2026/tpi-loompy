"""Normalización corta de texto, compartida por el corte y la búsqueda."""

from __future__ import annotations

import unicodedata


def sin_acentos(texto: str) -> str:
    return "".join(
        caracter
        for caracter in unicodedata.normalize("NFD", texto)
        if unicodedata.category(caracter) != "Mn"
    )
