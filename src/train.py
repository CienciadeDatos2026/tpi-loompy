"""Entrega 2: línea base, dos familias y un experimento que se descarta."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.preprocessing import StandardScaler

from src.config import ARTIFACTS, PUBLISHED, ROOT
from src.features import OBJETIVO, fijar_columnas, matriz, metricas, split_temporal, ajustar_tabular

BITACORA = ARTIFACTS / "bitacora.json"
MODELO_DIR = ARTIFACTS / "modelo_tabular"
SERVICIO = ARTIFACTS / "modelo_servido.json"


def entrenar() -> dict:
    oro = PUBLISHED / "gold_captaciones.parquet"
    if not oro.exists():
        raise FileNotFoundError("No hay Gold publicado. Corré python -m src.pipeline")
    datos = pd.read_parquet(oro)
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

    estado_ridge, pred_ridge = _familia(train, test, y_train, "ridge")
    experimentos.append(_exp(
        "ridge_tabular",
        "Una recta regularizada con superficie, barrio, comparables y entorno mejora a la mediana.",
        y_test,
        pred_ridge,
        "candidata",
    ))
    estado_hgb, pred_hgb = _familia(train, test, y_train, "hgb")
    experimentos.append(_exp(
        "hgb_tabular",
        "Un árbol de gradiente captura relaciones no lineales (barrio, metros, subte) que la recta no ve.",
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


def _familia(train, test, y_train, familia: str):
    estado = ajustar_tabular(train)
    imputar = familia == "ridge"
    tabla_train = matriz(train, estado, imputar=imputar)
    fijar_columnas(estado, tabla_train)
    tabla_train = matriz(train, estado, imputar=imputar)
    tabla_test = matriz(test, estado, imputar=imputar)
    modelo = _estimador(familia)
    x_train = tabla_train.to_numpy(dtype=float)
    x_test = tabla_test.to_numpy(dtype=float)
    if familia == "ridge":
        scaler = StandardScaler()
        x_train = scaler.fit_transform(x_train)
        x_test = scaler.transform(x_test)
        estado["scaler"] = scaler
    else:
        estado["scaler"] = None
    modelo.fit(x_train, y_train)
    estado["modelo"] = modelo
    estado["imputar"] = imputar
    return estado, modelo.predict(x_test)


def _negativo(train, test, y_train, familia: str) -> np.ndarray:
    estado = ajustar_tabular(train, columnas_extra=["pedido_usd_m2"])
    imputar = familia == "ridge"
    tabla_train = matriz(train, estado, imputar=imputar)
    fijar_columnas(estado, tabla_train)
    tabla_train = matriz(train, estado, imputar=imputar)
    tabla_test = matriz(test, estado, imputar=imputar)
    modelo = _estimador(familia)
    x_train = tabla_train.to_numpy(dtype=float)
    x_test = tabla_test.to_numpy(dtype=float)
    if familia == "ridge":
        scaler = StandardScaler()
        x_train = scaler.fit_transform(x_train)
        x_test = scaler.transform(x_test)
    modelo.fit(x_train, y_train)
    return modelo.predict(x_test)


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
    if estado.get("scaler") is not None:
        x = estado["scaler"].transform(x)
    return estado["modelo"].predict(x)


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
