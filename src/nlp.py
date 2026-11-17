"""Entrega 3: cuánto aporta el texto frente al modelo tabular."""

from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer

from src.config import ARTIFACTS, PUBLISHED, ROOT
from src.features import indicadores_texto, limpiar_html, matriz, metricas, split_temporal
from src.train import BITACORA, MODELO_DIR, SERVICIO, _estimador, _predecir, cargar_bitacora

MODELO_TEXTO = ARTIFACTS / "modelo_texto"
_EMBEDDER = None


def entrenar_texto() -> dict:
    oro = pd.read_parquet(PUBLISHED / "gold_captaciones.parquet")
    oro = oro.dropna(subset=["usd_m2_tasacion", "fecha_captacion"]).copy()
    tabular = joblib.load(MODELO_DIR / "modelo.joblib")
    train, test, corte = split_temporal(oro)
    y_test = test["usd_m2_tasacion"].to_numpy(dtype=float)
    pred_tab = _predecir(tabular, test)
    base = metricas(y_test, pred_tab)

    experimentos = [{
        "id": "tabular_sin_texto",
        "hipotesis": "El modelo elegido en la entrega 2, sin leer título ni descripción.",
        "decision": "referencia",
        **base,
    }]

    print("texto: limpiando HTML", flush=True)
    crudo_train, crudo_test = _crudo(train), _crudo(test)
    limpio_train, limpio_test = limpiar_html(crudo_train), limpiar_html(crudo_test)

    print("texto: TF-IDF crudo", flush=True)
    svd_crudo_train, svd_crudo_test = _ajustar_svd(crudo_train, crudo_test)
    pred_html = _entrenar_y_predecir(tabular, train, test, [svd_crudo_train], [svd_crudo_test])
    met_html = metricas(y_test, pred_html)
    experimentos.append({
        "id": "tfidf_sin_limpiar_html",
        "hipotesis": "El TF-IDF sobre el HTML crudo aporta aunque no se limpien las etiquetas.",
        "decision": "descartado",
        "comentario": (
            "No mejora al modelo tabular: las etiquetas HTML son ruido. Queda como resultado negativo."
            if met_html["mae"] >= base["mae"]
            else "Baja el error, pero las etiquetas HTML no describen el inmueble. Se descarta a favor del texto limpio."
        ),
        **met_html,
    })

    print("texto: TF-IDF limpio", flush=True)
    flags_train, flags_test = indicadores_texto(limpio_train, ya_limpio=True), indicadores_texto(limpio_test, ya_limpio=True)
    svd_train, svd_test, vectorizer, svd = _ajustar_svd(limpio_train, limpio_test, devolver=True)
    pred_limpio = _entrenar_y_predecir(
        tabular, train, test,
        [svd_train, flags_train.to_numpy(dtype=float)],
        [svd_test, flags_test.to_numpy(dtype=float)],
    )
    met_limpio = metricas(y_test, pred_limpio)
    experimentos.append({
        "id": "tfidf_limpio_e_indicadores",
        "hipotesis": "Limpiar el HTML, marcar amenities y sumar TF-IDF reducido mejora la tasación.",
        "decision": "candidato",
        **met_limpio,
    })

    pred_embed = None
    embedder_ok = False
    sirve_embed = False
    x_embed = None
    y_embed = None
    n_muestra_train, n_muestra_test = 5000, 1500
    print(f"texto: embeddings en muestra {n_muestra_train}/{n_muestra_test}", flush=True)
    try:
        m_train = train.iloc[-n_muestra_train:]
        m_test = test.iloc[-n_muestra_test:]
        emb_train, emb_test = _embeddings(
            m_train,
            m_test,
            limpio_train.iloc[-n_muestra_train:],
            limpio_test.iloc[-n_muestra_test:],
        )
        pred_embed = _entrenar_y_predecir(
            tabular, m_train, m_test,
            [
                svd_train[-n_muestra_train:],
                flags_train.to_numpy(dtype=float)[-n_muestra_train:],
                emb_train,
            ],
            [
                svd_test[-n_muestra_test:],
                flags_test.to_numpy(dtype=float)[-n_muestra_test:],
                emb_test,
            ],
        )
        embedder_ok = True
        met_embed = metricas(m_test["usd_m2_tasacion"], pred_embed)
        met_tab_muestra = metricas(m_test["usd_m2_tasacion"], _predecir(tabular, m_test))
        met_tfidf_muestra = metricas(m_test["usd_m2_tasacion"], pred_limpio[-n_muestra_test:])
        sirve_embed = met_embed["mae"] < met_tab_muestra["mae"] * 0.99
        x_embed = np.hstack([
            _base(tabular, m_train),
            svd_train[-n_muestra_train:],
            flags_train.to_numpy(dtype=float)[-n_muestra_train:],
            emb_train,
        ])
        y_embed = m_train["usd_m2_tasacion"].to_numpy(dtype=float)
        experimentos.append({
            "id": "embeddings_minilm",
            "hipotesis": "Los embeddings multilingües capturan estado y amenities que el TF-IDF no ordena.",
            "decision": "candidato",
            "comentario": (
                f"Medido en las últimas {n_muestra_train} captaciones de train y {n_muestra_test} de test. "
                f"En esa muestra el tabular da MAE {met_tab_muestra['mae']:.1f} y el TF-IDF {met_tfidf_muestra['mae']:.1f}."
            ),
            "muestra_train": n_muestra_train,
            "muestra_test": n_muestra_test,
            **met_embed,
        })
    except Exception as exc:
        experimentos.append({
            "id": "embeddings_minilm",
            "hipotesis": "Los embeddings multilingües capturan estado y amenities que el TF-IDF no ordena.",
            "decision": "no_corrido",
            "comentario": f"No se pudieron calcular embeddings: {exc}",
            "mae": None, "mape": None, "mediana_error_pct": None, "n": 0,
        })

    candidatos = [e for e in experimentos if e["decision"] == "candidato" and e["id"] != "embeddings_minilm" and e.get("mae") is not None]
    mejor = min(candidatos, key=lambda e: e["mae"]) if candidatos else None
    sirve = bool(mejor and mejor["mae"] < base["mae"] * 0.99)
    familia = tabular.get("familia")
    if sirve_embed:
        _guardar(tabular, train, vectorizer, svd, usar_embeddings=True, x=x_embed, y=y_embed)
        familia = "hgb_embeddings"
    elif sirve:
        _guardar(tabular, train, vectorizer, svd, usar_embeddings=False)
        familia = "hgb_tfidf"
    else:
        SERVICIO.write_text(json.dumps({
            "ruta": (MODELO_DIR / "modelo.joblib").relative_to(ROOT).as_posix(),
            "familia": familia,
            "usa_texto": False,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    for exp in experimentos:
        if sirve_embed and exp["id"] == "embeddings_minilm":
            exp["decision"] = "elegido"
            exp["comentario"] = (exp.get("comentario") or "") + " Se sirve este ajuste, entrenado en la muestra reciente."
        elif sirve and exp["id"] == mejor["id"]:
            exp["decision"] = "elegido"
        elif exp["id"] == "embeddings_minilm" and exp["decision"] == "candidato":
            exp["decision"] = "medido_en_muestra"
        elif exp["decision"] == "candidato":
            exp["decision"] = "medido"

    bitacora = cargar_bitacora()
    bitacora["nlp"] = {
        "corte_temporal": str(pd.Timestamp(corte).date()),
        "modelo_servido": familia,
        "embeddings": embedder_ok,
        "experimentos": experimentos,
    }
    BITACORA.write_text(json.dumps(bitacora, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps([{k: e.get(k) for k in ("id", "mae", "decision")} for e in experimentos], indent=2))
    return bitacora


def predecir_texto(paquete: dict, frame: pd.DataFrame) -> np.ndarray:
    tabular = paquete["tabular"]
    base = _base(tabular, frame)
    texto = _crudo(frame)
    limpio = limpiar_html(texto)
    partes = [
        base,
        paquete["svd"].transform(paquete["tfidf"].transform(limpio)),
        indicadores_texto(texto).to_numpy(dtype=float),
    ]
    if paquete.get("usar_embeddings"):
        partes.append(_embedder().encode(_recortar(limpio).tolist(), show_progress_bar=False))
    return paquete["modelo_texto"].predict(np.hstack(partes))


def _entrenar_y_predecir(tabular, train, test, bloques_train, bloques_test) -> np.ndarray:
    modelo = _estimador("hgb")
    x_train = np.hstack([_base(tabular, train), *bloques_train])
    x_test = np.hstack([_base(tabular, test), *bloques_test])
    modelo.fit(x_train, train["usd_m2_tasacion"].to_numpy(dtype=float))
    return modelo.predict(x_test)


def _guardar(tabular, train, vectorizer, svd, usar_embeddings: bool, x=None, y=None) -> None:
    if x is None:
        texto = _crudo(train)
        limpio = limpiar_html(texto)
        bloques = [
            svd.transform(vectorizer.transform(limpio)),
            indicadores_texto(texto).to_numpy(dtype=float),
        ]
        if usar_embeddings:
            bloques.append(_embedder().encode(_recortar(limpio).tolist(), show_progress_bar=False))
        x = np.hstack([_base(tabular, train), *bloques])
        y = train["usd_m2_tasacion"].to_numpy(dtype=float)
    modelo = _estimador("hgb")
    modelo.fit(x, y)
    paquete = {
        "tabular": tabular,
        "modelo_texto": modelo,
        "tfidf": vectorizer,
        "svd": svd,
        "usar_embeddings": usar_embeddings,
        "usa_texto": True,
        "familia": "hgb_embeddings" if usar_embeddings else "hgb_tfidf",
        "residuales_barrio": tabular.get("residuales_barrio"),
        "residual_global": tabular.get("residual_global"),
    }
    MODELO_TEXTO.mkdir(parents=True, exist_ok=True)
    ruta = MODELO_TEXTO / "modelo.joblib"
    joblib.dump(paquete, ruta)
    SERVICIO.write_text(json.dumps({
        "ruta": ruta.relative_to(ROOT).as_posix(),
        "familia": paquete["familia"],
        "usa_texto": True,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


def _base(tabular, frame) -> np.ndarray:
    tabla = matriz(frame, tabular, imputar=tabular["imputar"]).to_numpy(dtype=float)
    if tabular.get("scaler") is not None:
        tabla = tabular["scaler"].transform(tabla)
    return tabla


def _ajustar_svd(train_texto, test_texto, devolver: bool = False):
    vectorizer = TfidfVectorizer(max_features=4000, ngram_range=(1, 2), min_df=5)
    matriz_train = vectorizer.fit_transform(train_texto)
    matriz_test = vectorizer.transform(test_texto)
    n_comp = min(40, max(2, matriz_train.shape[1] - 1))
    svd = TruncatedSVD(n_components=n_comp, random_state=42)
    train_red = svd.fit_transform(matriz_train)
    test_red = svd.transform(matriz_test)
    if devolver:
        return train_red, test_red, vectorizer, svd
    return train_red, test_red


def _embeddings(train, test, limpio_train, limpio_test):
    cache = ARTIFACTS / "nlp" / "embeddings.parquet"
    cache.parent.mkdir(parents=True, exist_ok=True)
    modelo = _embedder()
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
            _recortar(textos.loc[faltan]).tolist(),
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


def _alinear(guardado: pd.DataFrame, ids: pd.Series) -> np.ndarray:
    columnas = [c for c in guardado.columns if c != "id_captacion"]
    fusion = pd.DataFrame({"id_captacion": ids.to_numpy()}).merge(guardado, on="id_captacion", how="left")
    return fusion[columnas].to_numpy(dtype=float)


def _recortar(serie) -> pd.Series:
    # MiniLM mira 128 tokens. Recortar evita tokenizar descripciones de varios miles de caracteres.
    return pd.Series(serie).fillna("").astype(str).str.slice(0, 400)


def _embedder():
    global _EMBEDDER
    if _EMBEDDER is None:
        from sentence_transformers import SentenceTransformer
        _EMBEDDER = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
    return _EMBEDDER


def _crudo(frame: pd.DataFrame) -> pd.Series:
    titulo = frame["titulo"] if "titulo" in frame.columns else ""
    descripcion = frame["descripcion"] if "descripcion" in frame.columns else ""
    return (pd.Series(titulo).fillna("").astype(str) + " " + pd.Series(descripcion).fillna("").astype(str)).reset_index(drop=True)


def main() -> None:
    entrenar_texto()


if __name__ == "__main__":
    main()
