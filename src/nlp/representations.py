"""Representaciones clásicas de texto: TF-IDF, LSI (TruncatedSVD), stacking Ridge e interpretabilidad."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.model_selection import KFold

from src.feature_engineering.text import STOPWORDS_ES


def crudo(frame: pd.DataFrame) -> pd.Series:
    """Concatena título y descripción en una sola serie de texto crudo."""
    titulo = frame["titulo"] if "titulo" in frame.columns else ""
    descripcion = frame["descripcion"] if "descripcion" in frame.columns else ""
    return (
        pd.Series(titulo).fillna("").astype(str) + " " + pd.Series(descripcion).fillna("").astype(str)
    ).reset_index(drop=True)


def ajustar_svd(
    train_texto,
    test_texto,
    *,
    max_features: int = 8000,
    n_comp: int = 40,
    usar_stopwords: bool = True,
    sublinear_tf: bool = True,
    devolver: bool = False,
):
    """Vectoriza con TF-IDF (1–2 gramas) y reduce dimensionalidad con TruncatedSVD (LSI)."""
    vectorizer = TfidfVectorizer(
        max_features=max_features,
        ngram_range=(1, 2),
        min_df=5,
        sublinear_tf=sublinear_tf,
        stop_words=STOPWORDS_ES if usar_stopwords else None,
        token_pattern=r"(?u)\b[a-z][a-z0-9]{1,}\b",
    )
    matriz_train = vectorizer.fit_transform(train_texto)
    matriz_test = vectorizer.transform(test_texto)
    comp = min(n_comp, max(2, matriz_train.shape[1] - 1))
    svd = TruncatedSVD(n_components=comp, random_state=42)
    train_red = svd.fit_transform(matriz_train)
    test_red = svd.transform(matriz_test)
    if devolver:
        return train_red, test_red, vectorizer, svd
    return train_red, test_red


def stacking_tfidf_ridge(
    limpio_train: pd.Series,
    limpio_test: pd.Series,
    y_obj: np.ndarray,
    *,
    n_splits: int = 5,
    alpha: float = 5.0,
):
    """Nivel 1 del stacking: Ridge out-of-fold sobre TF-IDF (1–2 gramas) para evitar leakage."""
    vectorizer = TfidfVectorizer(
        max_features=15000,
        ngram_range=(1, 2),
        min_df=5,
        sublinear_tf=True,
        stop_words=STOPWORDS_ES,
        token_pattern=r"(?u)\b[a-z][a-z0-9]{1,}\b",
    )
    x_tr = vectorizer.fit_transform(limpio_train)
    x_te = vectorizer.transform(limpio_test)

    oof = np.zeros(len(y_obj), dtype=float)
    kf = KFold(n_splits=n_splits, shuffle=True, random_state=42)
    for idx_tr, idx_val in kf.split(x_tr):
        fold_model = Ridge(alpha=alpha, random_state=42)
        fold_model.fit(x_tr[idx_tr], y_obj[idx_tr])
        oof[idx_val] = fold_model.predict(x_tr[idx_val])

    ridge_full = Ridge(alpha=alpha, random_state=42)
    ridge_full.fit(x_tr, y_obj)
    test_pred = ridge_full.predict(x_te)
    return oof, test_pred, vectorizer, ridge_full


def extraer_terminos_influyentes(vectorizer: TfidfVectorizer, ridge: Ridge, top: int = 15) -> dict:
    """Devuelve los n-gramas que más empujan el USD/m² hacia arriba y hacia abajo."""
    nombres = vectorizer.get_feature_names_out()
    pesos = np.asarray(ridge.coef_, dtype=float).ravel()
    if len(nombres) == 0 or len(pesos) == 0:
        return {"positivos": [], "negativos": []}
    idx_pos = np.argsort(-pesos)[:top]
    idx_neg = np.argsort(pesos)[:top]
    return {
        "positivos": [
            {
                "termino": str(nombres[int(i)]),
                "peso": round(float(pesos[int(i)]), 4),
                "efecto_pct": round(float(np.expm1(pesos[int(i)]) * 100), 2),
            }
            for i in idx_pos
        ],
        "negativos": [
            {
                "termino": str(nombres[int(i)]),
                "peso": round(float(pesos[int(i)]), 4),
                "efecto_pct": round(float(np.expm1(pesos[int(i)]) * 100), 2),
            }
            for i in idx_neg
        ],
    }
