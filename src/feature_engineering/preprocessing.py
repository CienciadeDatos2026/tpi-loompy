"""Preprocesamiento tabular y derivación de features de dominio inmobiliario."""

from __future__ import annotations

import numpy as np
import pandas as pd
from feature_engine.encoding import RareLabelEncoder
from feature_engine.imputation import AddMissingIndicator, MeanMedianImputer
from feature_engine.outliers import Winsorizer

NUMERICAS = [
    "ambientes",
    "banos",
    "superficie_usable",
    "ratio_cubierta",
    "m2_por_ambiente",
    "m2_descubiertos",
    "lat",
    "lon",
    "dist_subte_m",
    "dist_verde_m",
    "indice_delito",
    "comparable_usd_m2",
    "comparable_n",
]
CATEGORICAS = ["barrio", "tipologia"]
OBJETIVO = "usd_m2_tasacion"


def _derivar_dominio(datos: pd.DataFrame) -> pd.DataFrame:
    """Construye features de dominio a partir de columnas ya presentes en Gold."""
    if "m2_por_ambiente" not in datos.columns:
        amb = (
            pd.to_numeric(datos["ambientes"], errors="coerce")
            if "ambientes" in datos.columns
            else pd.Series(np.nan, index=datos.index)
        )
        sup = (
            pd.to_numeric(datos["superficie_usable"], errors="coerce")
            if "superficie_usable" in datos.columns
            else pd.Series(np.nan, index=datos.index)
        )
        datos["m2_por_ambiente"] = np.where(amb > 0, sup / amb, np.nan)
    if "m2_descubiertos" not in datos.columns:
        m2_tot = (
            pd.to_numeric(datos["m2_totales"], errors="coerce")
            if "m2_totales" in datos.columns
            else pd.Series(np.nan, index=datos.index)
        )
        m2_cub = (
            pd.to_numeric(datos["m2_cubiertos"], errors="coerce")
            if "m2_cubiertos" in datos.columns
            else pd.Series(np.nan, index=datos.index)
        )
        datos["m2_descubiertos"] = np.where(
            m2_tot.notna() & m2_cub.notna() & (m2_tot <= 1000),
            np.clip(m2_tot - m2_cub, 0.0, None),
            np.nan,
        )
    return datos


def _base(frame: pd.DataFrame, columnas_extra: list[str] | None = None) -> pd.DataFrame:
    columnas = NUMERICAS + CATEGORICAS + (columnas_extra or [])
    datos = _derivar_dominio(frame.copy())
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
        "columnas_continuas": list(NUMERICAS) + list(extra),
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
