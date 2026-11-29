"""Limpieza HTML e indicadores léxicos a partir de títulos y descripciones."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup

_PATRONES_TEXTO = {
    "txt_a_estrenar": r"a estrenar|estrenar",
    "txt_luminoso": r"luminos",
    "txt_apto_credito": r"apto credito|apta credito|credito hipotecario",
    "txt_refaccion": r"recicl|refacc|a nuevo",
    "txt_amenities": r"pileta|piscina|\bsum\b|parrilla|gimnasio|laundry|solarium",
    "txt_cochera": r"cochera",
    "txt_balcon": r"balcon",
}


def limpiar_html(serie: pd.Series) -> pd.Series:
    def _una(valor) -> str:
        if valor is None or (isinstance(valor, float) and np.isnan(valor)):
            return ""
        texto = BeautifulSoup(str(valor), "html.parser").get_text(" ")
        texto = texto.lower()
        texto = re.sub(r"https?://\S+", " ", texto)
        texto = re.sub(r"[^a-záéíóúüñ0-9\s]", " ", texto)
        return re.sub(r"\s+", " ", texto).strip()

    return serie.fillna("").map(_una)


def indicadores_texto(serie: pd.Series, ya_limpio: bool = False) -> pd.DataFrame:
    limpio = serie if ya_limpio else limpiar_html(serie)
    columnas = {}
    for nombre, patron in _PATRONES_TEXTO.items():
        columnas[nombre] = limpio.str.contains(patron, regex=True).astype(float)
    return pd.DataFrame(columnas)
