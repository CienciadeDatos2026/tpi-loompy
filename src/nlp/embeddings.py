"""Embeddings densos multilingües (MiniLM) con cache en disco y compresión vía Ridge + SVD."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.linear_model import Ridge
from sklearn.model_selection import KFold

from src.config import ARTIFACTS

_EMBEDDER = None


def embedder():
    """Carga perezosa del modelo SentenceTransformer multilingüe."""
    global _EMBEDDER
    if _EMBEDDER is None:
        from sentence_transformers import SentenceTransformer

        _EMBEDDER = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
    return _EMBEDDER


def recortar(serie) -> pd.Series:
    """Recorta textos a 500 caracteres (MiniLM procesa hasta 128 tokens)."""
    return pd.Series(serie).fillna("").astype(str).str.slice(0, 500)


def calcular_embeddings(train, test, limpio_train, limpio_test):
    """Calcula y cachea embeddings en ``artifacts/nlp/embeddings.parquet``."""
    cache = ARTIFACTS / "nlp" / "embeddings.parquet"
    cache.parent.mkdir(parents=True, exist_ok=True)
    modelo = embedder()
    ids = pd.concat([
        train["id_captacion"].reset_index(drop=True),
        test["id_captacion"].reset_index(drop=True),
    ], ignore_index=True)
    textos = pd.concat([
        pd.Series(limpio_train).reset_index(drop=True),
        pd.Series(limpio_test).reset_index(drop=True),
    ], ignore_index=True)
    guardado = pd.read_parquet(cache) if cache.exists() else pd.DataFrame(columns=["id_captacion"])
    faltan = ~ids.isin(set(guardado["id_captacion"])) if not guardado.empty else np.ones(len(ids), dtype=bool)
    if faltan.any():
        vectores = modelo.encode(
            recortar(textos.loc[faltan]).tolist(),
            batch_size=128,
            show_progress_bar=True,
        )
        extra = pd.DataFrame(vectores, columns=[f"e{i}" for i in range(vectores.shape[1])])
        extra.insert(0, "id_captacion", ids.loc[faltan].to_numpy())
        guardado = pd.concat([guardado, extra], ignore_index=True)
        guardado.to_parquet(cache, index=False)
    return (
        _alinear(guardado, train["id_captacion"]),
        _alinear(guardado, test["id_captacion"]),
    )


def stacking_embeddings_ridge(
    emb_train: np.ndarray,
    emb_test: np.ndarray,
    y_obj: np.ndarray,
    *,
    n_splits: int = 5,
    alpha: float = 10.0,
    n_comp: int = 16,
):
    """Comprime embeddings densos de 384 dims en un score OOF de Ridge + 16 componentes SVD."""
    oof = np.zeros(len(y_obj), dtype=float)
    kf = KFold(n_splits=n_splits, shuffle=True, random_state=42)
    for idx_tr, idx_val in kf.split(emb_train):
        fold_model = Ridge(alpha=alpha, random_state=42)
        fold_model.fit(emb_train[idx_tr], y_obj[idx_tr])
        oof[idx_val] = fold_model.predict(emb_train[idx_val])

    ridge_full = Ridge(alpha=alpha, random_state=42)
    ridge_full.fit(emb_train, y_obj)
    test_pred = ridge_full.predict(emb_test)

    comp = min(n_comp, max(2, emb_train.shape[1] - 1))
    svd = TruncatedSVD(n_components=comp, random_state=42)
    red_tr = svd.fit_transform(emb_train)
    red_te = svd.transform(emb_test)
    return oof, test_pred, ridge_full, svd, red_tr, red_te


def _alinear(guardado: pd.DataFrame, ids: pd.Series) -> np.ndarray:
    columnas = [c for c in guardado.columns if c != "id_captacion"]
    fusion = pd.DataFrame({"id_captacion": ids.to_numpy()}).merge(guardado, on="id_captacion", how="left")
    return fusion[columnas].to_numpy(dtype=float)
