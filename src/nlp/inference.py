"""Empaquetado, persistencia e inferencia de modelos NLP sobre el target relativo."""

from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd

from src.config import ARTIFACTS, ROOT
from src.feature_engineering.evaluation import comparable, cuantiles_barrio, escalar
from src.feature_engineering.models import SERVICIO
from src.feature_engineering.preprocessing import OBJETIVO, matriz
from src.feature_engineering.text import indicadores_texto, limpiar_html
from src.nlp.embeddings import embedder, recortar
from src.nlp.representations import crudo

MODELO_TEXTO = ARTIFACTS / "modelo_texto"


def base_tabular(tabular: dict, frame: pd.DataFrame) -> np.ndarray:
    """Construye la matriz tabular escalada usando el estado de la Entrega 2."""
    tabla = matriz(frame, tabular, imputar=tabular["imputar"]).to_numpy(dtype=float)
    return escalar(tabla, tabular, ajustar=False)


def objetivo_modelo(estado: dict, frame: pd.DataFrame, y_usd: np.ndarray) -> np.ndarray:
    """Convierte USD/m² al espacio de entrenamiento (relativo log(y/comparable) si corresponde)."""
    if estado.get("target_relativo"):
        comp = comparable(frame, float(estado.get("comparable_mediana", 2600.0)))
        return np.log(np.clip(y_usd, 1.0, None) / comp)
    return y_usd


def desde_objetivo(estado: dict, frame: pd.DataFrame, pred_raw: np.ndarray) -> np.ndarray:
    """Revierte las predicciones del modelo a USD/m²."""
    if estado.get("target_relativo"):
        comp = comparable(frame, float(estado.get("comparable_mediana", 2600.0)))
        return np.exp(pred_raw) * comp
    return pred_raw


def construir_paquete(
    *,
    modo: str,
    familia: str,
    tabular: dict,
    modelo_texto,
    train_df: pd.DataFrame,
    x_train_completo: np.ndarray,
    tfidf=None,
    svd=None,
    svd_cols: int | None = None,
    tfidf_stack=None,
    ridge_texto=None,
    ridge_embed=None,
    svd_embed=None,
    usar_embeddings: bool = False,
) -> dict:
    """Empaqueta el modelo ganador recalculando sus propios residuales por barrio."""
    pred_train_raw = modelo_texto.predict(x_train_completo)
    pred_train_usd = desde_objetivo(tabular, train_df, pred_train_raw)
    residuos = train_df[OBJETIVO].to_numpy(dtype=float) - pred_train_usd
    return {
        "modo": modo,
        "familia": familia,
        "usa_texto": True,
        "usar_embeddings": usar_embeddings,
        "tabular": tabular,
        "modelo_texto": modelo_texto,
        "tfidf": tfidf,
        "svd": svd,
        "svd_cols": svd_cols,
        "tfidf_stack": tfidf_stack,
        "ridge_texto": ridge_texto,
        "ridge_embed": ridge_embed,
        "svd_embed": svd_embed,
        "target_relativo": bool(tabular.get("target_relativo", False)),
        "comparable_mediana": float(tabular.get("comparable_mediana", 2600.0)),
        "residuales_barrio": cuantiles_barrio(train_df["barrio"].to_numpy(), residuos),
        "residual_global": [
            float(np.nanquantile(residuos, 0.1)),
            float(np.nanquantile(residuos, 0.9)),
        ],
    }


def guardar_paquete(paquete: dict) -> None:
    """Persiste el paquete NLP y actualiza ``artifacts/modelo_servido.json``."""
    MODELO_TEXTO.mkdir(parents=True, exist_ok=True)
    ruta = MODELO_TEXTO / "modelo.joblib"
    joblib.dump(paquete, ruta)
    SERVICIO.write_text(json.dumps({
        "ruta": ruta.relative_to(ROOT).as_posix(),
        "familia": paquete["familia"],
        "usa_texto": True,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


def predecir_texto(paquete: dict, frame: pd.DataFrame) -> np.ndarray:
    """Genera predicciones en USD/m² para un paquete NLP guardado."""
    tabular = paquete["tabular"]
    base = base_tabular(tabular, frame)
    texto = crudo(frame)
    limpio = limpiar_html(texto)
    flags = indicadores_texto(limpio, ya_limpio=True).to_numpy(dtype=float)

    modo = paquete.get("modo")
    if modo == "stacking_tfidf":
        score_tfidf = paquete["ridge_texto"].predict(paquete["tfidf_stack"].transform(limpio))
        svd_cols = int(paquete.get("svd_cols") or 20)
        svd_feat = paquete["svd"].transform(paquete["tfidf"].transform(limpio))[:, :svd_cols]
        partes = [base, score_tfidf[:, None], flags, svd_feat]
    elif modo == "tfidf_lsi":
        svd_feat = paquete["svd"].transform(paquete["tfidf"].transform(limpio))
        partes = [base, svd_feat, flags]
    elif modo == "handcrafted":
        partes = [base, flags]
    elif modo == "embeddings":
        emb = embedder().encode(recortar(limpio).tolist(), show_progress_bar=False)
        score_emb = paquete["ridge_embed"].predict(emb)
        emb_red = paquete["svd_embed"].transform(emb)
        partes = [base, score_emb[:, None], emb_red, flags]
    else:
        partes = [
            base,
            paquete["svd"].transform(paquete["tfidf"].transform(limpio)),
            flags,
        ]
        if paquete.get("usar_embeddings"):
            partes.append(embedder().encode(recortar(limpio).tolist(), show_progress_bar=False))

    pred_raw = paquete["modelo_texto"].predict(np.hstack(partes))
    return desde_objetivo(paquete, frame, pred_raw)
