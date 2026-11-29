"""Métricas, split temporal, análisis por grupo e importancia de features."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance

from src.feature_engineering.preprocessing import OBJETIVO, matriz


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


def comparable(frame: pd.DataFrame, mediana: float) -> np.ndarray:
    if "comparable_usd_m2" not in frame.columns:
        return np.full(len(frame), mediana, dtype=float)
    serie = pd.to_numeric(frame["comparable_usd_m2"], errors="coerce").fillna(mediana)
    return np.clip(serie.to_numpy(dtype=float), 1.0, None)


def escalar(x: np.ndarray, estado: dict, ajustar: bool = False) -> np.ndarray:
    scaler = estado.get("scaler")
    if scaler is None:
        return x
    idx = estado.get("idx_continuas")
    x_out = x.copy()
    if idx:
        if ajustar:
            x_out[:, idx] = scaler.fit_transform(x_out[:, idx])
        else:
            x_out[:, idx] = scaler.transform(x_out[:, idx])
        return x_out
    return scaler.fit_transform(x_out) if ajustar else scaler.transform(x_out)


def importancia_features(estado: dict, test: pd.DataFrame, y_test: np.ndarray, top: int = 15) -> list[dict]:
    tabla = matriz(test, estado, imputar=estado["imputar"])
    x = escalar(tabla.to_numpy(dtype=float), estado, ajustar=False)
    if estado.get("target_relativo"):
        comp = comparable(test, float(estado.get("comparable_mediana", 2600.0)))
        y_eval = np.log(np.clip(y_test, 1.0, None) / comp)
    else:
        y_eval = y_test
    rng = np.random.default_rng(42)
    n = min(5000, len(x))
    sub = rng.choice(len(x), size=n, replace=False)
    res = permutation_importance(
        estado["modelo"],
        x[sub],
        y_eval[sub],
        n_repeats=5,
        random_state=42,
        scoring="neg_mean_absolute_error",
    )
    cols = list(tabla.columns)
    orden = np.argsort(-res.importances_mean)[:top]
    return [
        {"feature": cols[int(i)], "importancia": round(float(res.importances_mean[int(i)]), 6)}
        for i in orden
    ]


def cuantiles_barrio(barrios, residuos) -> dict:
    frame = pd.DataFrame({"barrio": barrios, "residuo": residuos})
    salida = {}
    for barrio, grupo in frame.groupby("barrio"):
        if len(grupo) < 30:
            continue
        salida[str(barrio)] = [
            float(np.nanquantile(grupo["residuo"], 0.1)),
            float(np.nanquantile(grupo["residuo"], 0.9)),
        ]
    return salida


def error_por_grupo(test: pd.DataFrame, pred, columna: str) -> list[dict]:
    frame = test[[columna, OBJETIVO]].copy()
    frame["pred"] = pred
    filas = []
    for clave, grupo in frame.groupby(columna):
        met = metricas(grupo[OBJETIVO], grupo["pred"])
        filas.append({columna: str(clave), **met})
    filas.sort(key=lambda r: -(r["n"] or 0))
    return filas[:15]


def registrar_experimento(identificador, hipotesis, y, pred, decision) -> dict:
    return {"id": identificador, "hipotesis": hipotesis, "decision": decision, **metricas(y, pred)}
