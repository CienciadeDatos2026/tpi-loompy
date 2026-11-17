"""Features tabulares compartidas por el entrenamiento, el NLP y el tasador."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup
from feature_engine.encoding import RareLabelEncoder
from feature_engine.imputation import AddMissingIndicator, MeanMedianImputer
from feature_engine.outliers import Winsorizer

NUMERICAS = [
    "ambientes",
    "dormitorios",
    "banos",
    "m2_totales",
    "m2_cubiertos",
    "superficie_usable",
    "ratio_cubierta",
    "dist_subte_m",
    "dist_verde_m",
    "indice_delito",
    "comparable_usd_m2",
    "comparable_n",
]
CATEGORICAS = ["barrio", "tipologia"]
OBJETIVO = "usd_m2_tasacion"

_PATRONES_TEXTO = {
    "txt_a_estrenar": r"a estrenar|estrenar",
    "txt_luminoso": r"luminos",
    "txt_apto_credito": r"apto credito|apta credito|credito hipotecario",
    "txt_refaccion": r"recicl|refacc|a nuevo",
    "txt_amenities": r"pileta|piscina|\bsum\b|parrilla|gimnasio|laundry|solarium",
    "txt_cochera": r"cochera",
    "txt_balcon": r"balcon",
}


def metricas(y_real, y_pred) -> dict:
    y = np.asarray(y_real, dtype=float)
    p = np.asarray(y_pred, dtype=float)
    mascara = np.isfinite(y) & np.isfinite(p)
    y, p = y[mascara], p[mascara]
    if len(y) == 0:
        return {"mae": None, "mape": None, "mediana_error_pct": None, "n": 0}
    error = np.abs(y - p)
    pct = error / np.clip(np.abs(y), 1e-6, None)
    return {
        "mae": float(np.mean(error)),
        "mape": float(np.mean(pct)),
        "mediana_error_pct": float(np.median(pct)),
        "n": int(len(y)),
    }


def split_temporal(frame: pd.DataFrame, fraccion_test: float = 0.2):
    datos = frame.sort_values("fecha_captacion").reset_index(drop=True)
    corte = datos["fecha_captacion"].quantile(1 - fraccion_test)
    train = datos[datos["fecha_captacion"] < corte].copy()
    test = datos[datos["fecha_captacion"] >= corte].copy()
    if train.empty or test.empty:
        n_test = max(1, int(len(datos) * fraccion_test))
        train, test = datos.iloc[:-n_test].copy(), datos.iloc[-n_test:].copy()
        corte = test["fecha_captacion"].min()
    return train, test, pd.Timestamp(corte)


def _base(frame: pd.DataFrame, columnas_extra: list[str] | None = None) -> pd.DataFrame:
    columnas = NUMERICAS + CATEGORICAS + (columnas_extra or [])
    datos = frame.copy()
    for columna in columnas:
        if columna not in datos.columns:
            datos[columna] = np.nan
    datos = datos[columnas].copy()
    datos["barrio"] = datos["barrio"].fillna("SIN_BARRIO").astype(str)
    datos["tipologia"] = datos["tipologia"].fillna("SIN_TIPO").astype(str)
    for columna in NUMERICAS + (columnas_extra or []):
        datos[columna] = pd.to_numeric(datos[columna], errors="coerce")
    return datos


def ajustar_tabular(train: pd.DataFrame, columnas_extra: list[str] | None = None) -> dict:
    """Recetas de Galli vía feature-engine: raros, indicador de faltantes y winsorización."""
    extra = columnas_extra or []
    base = _base(train, extra)
    raro = RareLabelEncoder(
        tol=0.01,
        n_categories=1,
        variables=["barrio"],
        replace_with="Otros",
        missing_values="ignore",
    )
    base = raro.fit_transform(base)
    indicador = AddMissingIndicator(variables=NUMERICAS + extra, missing_only=True)
    base = indicador.fit_transform(base)
    winsor = Winsorizer(
        capping_method="quantiles",
        tail="both",
        fold=0.01,
        variables=NUMERICAS + extra,
        missing_values="ignore",
    )
    base = winsor.fit_transform(base)
    imputer = MeanMedianImputer(imputation_method="median", variables=NUMERICAS + extra)
    imputado = imputer.fit_transform(base)
    return {
        "raro": raro,
        "indicador": indicador,
        "winsor": winsor,
        "imputer": imputer,
        "extra": extra,
        "columnas_modelo": None,
        "_train_sin_imputar": base,
        "_train_imputado": imputado,
    }


def matriz(frame: pd.DataFrame, estado: dict, imputar: bool) -> pd.DataFrame:
    base = _base(frame, estado.get("extra"))
    base = estado["raro"].transform(base)
    base = estado["indicador"].transform(base)
    base = estado["winsor"].transform(base)
    if imputar:
        base = estado["imputer"].transform(base)
    categoricas = pd.get_dummies(base[["tipologia", "barrio"]], dtype=float)
    numericas = [c for c in base.columns if c not in CATEGORICAS]
    tabla = pd.concat(
        [base[numericas].reset_index(drop=True), categoricas.reset_index(drop=True)],
        axis=1,
    )
    tabla.columns = [str(c) for c in tabla.columns]
    if estado.get("columnas_modelo"):
        for columna in estado["columnas_modelo"]:
            if columna not in tabla.columns:
                tabla[columna] = 0.0
        tabla = tabla[estado["columnas_modelo"]]
    return tabla


def fijar_columnas(estado: dict, tabla: pd.DataFrame) -> dict:
    estado["columnas_modelo"] = [str(c) for c in tabla.columns]
    estado.pop("_train_sin_imputar", None)
    estado.pop("_train_imputado", None)
    return estado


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
