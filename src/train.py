"""Entrega 2: línea base, dos familias y un experimento que se descarta."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.preprocessing import StandardScaler

from src.config import ARTIFACTS, PUBLISHED, ROOT
from src.features import OBJETIVO, fijar_columnas, matriz, metricas, split_temporal, ajustar_tabular

BITACORA = ARTIFACTS / "bitacora.json"
MODELO_DIR = ARTIFACTS / "modelo_tabular"
SERVICIO = ARTIFACTS / "modelo_servido.json"


def _cargar_gold() -> pd.DataFrame:
    oro = PUBLISHED / "gold_captaciones.parquet"
    if oro.exists():
        return pd.read_parquet(oro)
    db = PUBLISHED / "gold.duckdb"
    if db.exists():
        con = duckdb.connect(str(db), read_only=True)
        datos = con.execute("SELECT * FROM gold_captaciones").df()
        con.close()
        return datos
    raise FileNotFoundError("No hay Gold publicado. Corré python -m src.pipeline")


def entrenar() -> dict:
    datos = _cargar_gold()
    datos = datos.dropna(subset=[OBJETIVO, "fecha_captacion", "superficie_usable"]).copy()
    datos["pedido_usd_m2"] = datos["precio_pedido_usd"] / datos["superficie_usable"]
    train, test, corte = split_temporal(datos)
    y_train = train[OBJETIVO].to_numpy(dtype=float)
    y_test = test[OBJETIVO].to_numpy(dtype=float)

    experimentos = []
    pred_base = _baseline(train, test)
    experimentos.append(_exp(
        "baseline_mediana_barrio",
        "La mediana de USD/m² del barrio y la tipología, con avisos anteriores al mes, ya es un ancla usable.",
        y_test,
        pred_base,
        "linea_base",
    ))

    estado_ridge, pred_ridge = _familia(train, test, y_train, "ridge", target_relativo=True)
    experimentos.append(_exp(
        "ridge_tabular",
        "Una recta regularizada con features curadas (escalando solo continuas) y target relativo log(y/comparable) mejora a la mediana.",
        y_test,
        pred_ridge,
        "candidata",
    ))
    estado_hgb, pred_hgb = _familia(train, test, y_train, "hgb", target_relativo=True)
    experimentos.append(_exp(
        "hgb_tabular",
        "Un árbol de gradiente con features de dominio y target relativo log(y/comparable) captura no linealidades sin sufrir drift temporal.",
        y_test,
        pred_hgb,
        "candidata",
    ))

    if experimentos[1]["mae"] <= experimentos[2]["mae"]:
        elegido, pred_elegido, estado = "ridge_tabular", pred_ridge, estado_ridge
    else:
        elegido, pred_elegido, estado = "hgb_tabular", pred_hgb, estado_hgb
    for exp in experimentos:
        if exp["id"] == elegido:
            exp["decision"] = "elegido"

    _, pred_hgb_raw = _familia(train, test, y_train, "hgb", target_relativo=False)
    experimentos.append({
        "id": "hgb_tabular_sin_relativizar",
        "hipotesis": "Predecir USD/m² directo con HGB alcanza sin relativizar al comparable del barrio.",
        **metricas(y_test, pred_hgb_raw),
        "decision": "descartado",
        "comentario": (
            "Los árboles no extrapolan ante drift temporal de precios en USD (en Jun-Jul 2026 confunden "
            "barrios que suben con hojas de barrios más caros). Relativizar al comparable resuelve el problema."
        ),
    })

    pred_neg = _negativo(train, test, y_train, "ridge" if elegido == "ridge_tabular" else "hgb")
    met_neg = metricas(y_test, pred_neg)
    met_elegido = metricas(y_test, pred_elegido)
    if met_neg["mae"] < met_elegido["mae"]:
        comentario = (
            "El error baja porque el modelo persigue el precio que pide el dueño. "
            "Deja de ser un ancla independiente y se descarta, aunque el número sea mejor."
        )
    else:
        comentario = (
            "Sumar el pedido del dueño no mejoró el error en el tramo de test. "
            "Se descarta igual: no es un dato independiente de la sugerencia."
        )
    experimentos.append({
        "id": "negativo_precio_dueno",
        "hipotesis": "Si el modelo ve el USD/m² que pide el dueño, el error contra la tasación baja.",
        **met_neg,
        "decision": "descartado",
        "comentario": comentario,
    })

    pred_lab1 = _lab1(train, test)
    met_lab1 = metricas(y_test, pred_lab1)
    experimentos.append({
        "id": "comparacion_lab1_superficie",
        "hipotesis": "La recta del lab 1 (precio total ~ superficie), pasada a USD/m², alcanza para tasar.",
        **met_lab1,
        "decision": "comparacion",
        "comentario": (
            "En el lab 1 la superficie explicaba el precio total. Acá el objetivo ya está en USD/m², "
            "así que la recta queda como comparación y no como línea base."
        ),
    })

    residuos = y_train - _predecir(estado, train)
    estado["residuales_barrio"] = _cuantiles_barrio(train["barrio"].to_numpy(), residuos)
    estado["residual_global"] = [
        float(np.nanquantile(residuos, 0.1)),
        float(np.nanquantile(residuos, 0.9)),
    ]
    estado["familia"] = "ridge" if elegido == "ridge_tabular" else "hgb"
    estado["usa_texto"] = False

    MODELO_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(estado, MODELO_DIR / "modelo.joblib")
    SERVICIO.write_text(json.dumps({
        "ruta": (MODELO_DIR / "modelo.joblib").relative_to(ROOT).as_posix(),
        "familia": estado["familia"],
        "usa_texto": False,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    bitacora = {
        "corte_temporal": str(pd.Timestamp(corte).date()),
        "n_train": int(len(train)),
        "n_test": int(len(test)),
        "objetivo": "USD por m² de la tasación de la inmobiliaria",
        "modelo_elegido": elegido,
        "experimentos": experimentos,
        "importancia_features": _importancia(estado, test, y_test),
        "error_por_barrio": _por_grupo(test, pred_elegido, "barrio"),
        "error_por_tipologia": _por_grupo(test, pred_elegido, "tipologia"),
    }
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    BITACORA.write_text(json.dumps(bitacora, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps([{k: e[k] for k in ("id", "mae", "mape", "decision")} for e in experimentos], indent=2))
    return bitacora


def _baseline(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    tabla = (
        train.groupby(["barrio", "tipologia"])[OBJETIVO]
        .median()
        .rename("mediana")
        .reset_index()
    )
    global_mediana = float(train[OBJETIVO].median())
    fusion = test[["barrio", "tipologia"]].merge(tabla, on=["barrio", "tipologia"], how="left")
    pred = fusion["mediana"].fillna(test["comparable_usd_m2"]).fillna(global_mediana)
    return pred.to_numpy(dtype=float)


def _comparable(frame: pd.DataFrame, mediana: float) -> np.ndarray:
    if "comparable_usd_m2" not in frame.columns:
        return np.full(len(frame), mediana, dtype=float)
    serie = pd.to_numeric(frame["comparable_usd_m2"], errors="coerce").fillna(mediana)
    return np.clip(serie.to_numpy(dtype=float), 1.0, None)


def _escalar(x: np.ndarray, estado: dict, ajustar: bool = False) -> np.ndarray:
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


def _familia(train, test, y_train, familia: str, target_relativo: bool = True):
    estado = ajustar_tabular(train)
    imputar = familia == "ridge"
    tabla_train = matriz(train, estado, imputar=imputar)
    fijar_columnas(estado, tabla_train)
    tabla_train = matriz(train, estado, imputar=imputar)
    tabla_test = matriz(test, estado, imputar=imputar)
    continuas = set(estado.get("columnas_continuas") or [])
    estado["idx_continuas"] = [i for i, c in enumerate(estado["columnas_modelo"]) if c in continuas]
    modelo = _estimador(familia)
    x_train = tabla_train.to_numpy(dtype=float)
    x_test = tabla_test.to_numpy(dtype=float)
    if familia == "ridge":
        estado["scaler"] = StandardScaler()
        x_train = _escalar(x_train, estado, ajustar=True)
        x_test = _escalar(x_test, estado, ajustar=False)
    else:
        estado["scaler"] = None
    comp_med = float(pd.to_numeric(train["comparable_usd_m2"], errors="coerce").median())
    estado["target_relativo"] = bool(target_relativo)
    estado["comparable_mediana"] = comp_med
    if target_relativo:
        comp_tr = _comparable(train, comp_med)
        comp_te = _comparable(test, comp_med)
        modelo.fit(x_train, np.log(np.clip(y_train, 1.0, None) / comp_tr))
        pred = np.exp(modelo.predict(x_test)) * comp_te
    else:
        modelo.fit(x_train, y_train)
        pred = modelo.predict(x_test)
    estado["modelo"] = modelo
    estado["imputar"] = imputar
    return estado, pred


def _negativo(train, test, y_train, familia: str) -> np.ndarray:
    estado = ajustar_tabular(train, columnas_extra=["pedido_usd_m2"])
    imputar = familia == "ridge"
    tabla_train = matriz(train, estado, imputar=imputar)
    fijar_columnas(estado, tabla_train)
    tabla_train = matriz(train, estado, imputar=imputar)
    tabla_test = matriz(test, estado, imputar=imputar)
    continuas = set(estado.get("columnas_continuas") or [])
    estado["idx_continuas"] = [i for i, c in enumerate(estado["columnas_modelo"]) if c in continuas]
    modelo = _estimador(familia)
    x_train = tabla_train.to_numpy(dtype=float)
    x_test = tabla_test.to_numpy(dtype=float)
    if familia == "ridge":
        estado["scaler"] = StandardScaler()
        x_train = _escalar(x_train, estado, ajustar=True)
        x_test = _escalar(x_test, estado, ajustar=False)
    comp_med = float(pd.to_numeric(train["comparable_usd_m2"], errors="coerce").median())
    comp_tr = _comparable(train, comp_med)
    comp_te = _comparable(test, comp_med)
    modelo.fit(x_train, np.log(np.clip(y_train, 1.0, None) / comp_tr))
    return np.exp(modelo.predict(x_test)) * comp_te


def _lab1(train, test) -> np.ndarray:
    reg = LinearRegression()
    reg.fit(train[["superficie_usable"]].to_numpy(dtype=float), train["tasacion_usd"].to_numpy(dtype=float))
    total = reg.predict(test[["superficie_usable"]].to_numpy(dtype=float))
    return total / test["superficie_usable"].to_numpy(dtype=float)


def _estimador(familia: str):
    if familia == "ridge":
        return Ridge(alpha=1.0, random_state=42)
    return HistGradientBoostingRegressor(
        max_depth=6,
        learning_rate=0.08,
        max_iter=250,
        l2_regularization=0.1,
        random_state=42,
    )


def _predecir(estado: dict, frame: pd.DataFrame) -> np.ndarray:
    tabla = matriz(frame, estado, imputar=estado["imputar"])
    x = tabla.to_numpy(dtype=float)
    x = _escalar(x, estado, ajustar=False)
    pred = estado["modelo"].predict(x)
    if estado.get("target_relativo"):
        comp = _comparable(frame, float(estado.get("comparable_mediana", 2600.0)))
        return np.exp(pred) * comp
    return pred


def _importancia(estado: dict, test: pd.DataFrame, y_test: np.ndarray, top: int = 15) -> list[dict]:
    tabla = matriz(test, estado, imputar=estado["imputar"])
    x = _escalar(tabla.to_numpy(dtype=float), estado, ajustar=False)
    if estado.get("target_relativo"):
        comp = _comparable(test, float(estado.get("comparable_mediana", 2600.0)))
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


def _cuantiles_barrio(barrios, residuos) -> dict:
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


def _por_grupo(test: pd.DataFrame, pred, columna: str) -> list[dict]:
    frame = test[[columna, OBJETIVO]].copy()
    frame["pred"] = pred
    filas = []
    for clave, grupo in frame.groupby(columna):
        met = metricas(grupo[OBJETIVO], grupo["pred"])
        filas.append({columna: str(clave), **met})
    filas.sort(key=lambda r: -(r["n"] or 0))
    return filas[:15]


def _exp(identificador, hipotesis, y, pred, decision) -> dict:
    return {"id": identificador, "hipotesis": hipotesis, "decision": decision, **metricas(y, pred)}


def cargar_bitacora() -> dict:
    if not BITACORA.exists():
        return {}
    return json.loads(BITACORA.read_text(encoding="utf-8"))


def main() -> None:
    entrenar()


if __name__ == "__main__":
    main()
