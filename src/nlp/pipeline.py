"""Orquestación de experimentos NLP (Entrega 3): ablación progresiva y selección del modelo servido."""

from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd

from src.config import ARTIFACTS, ROOT
from src.feature_engineering.evaluation import error_por_grupo, metricas, split_temporal
from src.feature_engineering.models import (
    BITACORA,
    MODELO_DIR,
    SERVICIO,
    _cargar_gold,
    _estimador,
    _predecir,
    cargar_bitacora,
)
from src.feature_engineering.preprocessing import OBJETIVO
from src.feature_engineering.text import indicadores_texto, limpiar_html
from src.nlp.embeddings import calcular_embeddings, stacking_embeddings_ridge
from src.nlp.inference import (
    base_tabular,
    construir_paquete,
    desde_objetivo,
    guardar_paquete,
    objetivo_modelo,
)
from src.nlp.representations import (
    ajustar_svd,
    crudo,
    extraer_terminos_influyentes,
    stacking_tfidf_ridge,
)

UMBRAL_MEJORA = 0.99  # Exige bajar el MAE al menos un 1% frente al tabular para reemplazarlo.


def entrenar_texto() -> dict:
    oro = _cargar_gold()
    oro = oro.dropna(subset=[OBJETIVO, "fecha_captacion", "superficie_usable"]).copy()
    tabular = joblib.load(MODELO_DIR / "modelo.joblib")
    train, test, corte = split_temporal(oro)

    y_train = train[OBJETIVO].to_numpy(dtype=float)
    y_test = test[OBJETIVO].to_numpy(dtype=float)
    pred_tab = _predecir(tabular, test)
    base = metricas(y_test, pred_tab)

    experimentos: list[dict] = [{
        "id": "tabular_sin_texto",
        "hipotesis": "El modelo elegido en la entrega 2, sin leer título ni descripción.",
        "decision": "referencia",
        **base,
    }]

    x_tab_train = base_tabular(tabular, train)
    x_tab_test = base_tabular(tabular, test)

    print("texto: limpiando HTML y normalizando Unicode/abreviaturas", flush=True)
    crudo_train, crudo_test = crudo(train), crudo(test)
    limpio_train, limpio_test = limpiar_html(crudo_train), limpiar_html(crudo_test)

    # 1. Control negativo: TF-IDF sobre HTML crudo sin limpiar ni stop words
    print("texto: [1/5] TF-IDF sobre HTML crudo (control negativo)", flush=True)
    svd_crudo_tr, svd_crudo_te = ajustar_svd(
        crudo_train, crudo_test, max_features=4000, n_comp=40, usar_stopwords=False, sublinear_tf=False,
    )
    pred_html, _ = _entrenar_y_predecir(
        tabular, train, test, x_tab_train, x_tab_test, [svd_crudo_tr], [svd_crudo_te],
    )
    met_html = metricas(y_test, pred_html)
    experimentos.append({
        "id": "tfidf_sin_limpiar_html",
        "hipotesis": "El TF-IDF sobre el HTML crudo aporta aunque no se limpien etiquetas ni stop words.",
        "decision": "descartado",
        "comentario": (
            "No mejora al modelo tabular: las etiquetas HTML y el boilerplate meten ruido. Queda como resultado negativo."
            if met_html["mae"] >= base["mae"]
            else "Baja ligeramente el error, pero depende de etiquetas HTML y ruido de plantilla. Se descarta frente al texto normalizado."
        ),
        **met_html,
    })

    # 2. Baseline léxico: indicadores handcrafted de dominio + señales estructurales
    print("texto: [2/5] indicadores handcrafted de dominio", flush=True)
    flags_train = indicadores_texto(limpio_train, ya_limpio=True).to_numpy(dtype=float)
    flags_test = indicadores_texto(limpio_test, ya_limpio=True).to_numpy(dtype=float)
    pred_flags, modelo_flags = _entrenar_y_predecir(
        tabular, train, test, x_tab_train, x_tab_test, [flags_train], [flags_test],
    )
    met_flags = metricas(y_test, pred_flags)
    experimentos.append({
        "id": "indicadores_handcrafted",
        "hipotesis": "Indicadores léxicos de dominio (estado positivo/negativo, amenities, disposición) y longitud del aviso aportan señal sin vectorización.",
        "decision": "candidato",
        **met_flags,
    })

    # 3. Enfoque híbrido clásico: TF-IDF normalizado + LSI (TruncatedSVD) + handcrafted
    print("texto: [3/5] TF-IDF limpio + LSI (TruncatedSVD) + handcrafted", flush=True)
    svd_tr, svd_te, vec_lsi, svd_lsi = ajustar_svd(
        limpio_train, limpio_test, max_features=8000, n_comp=40, usar_stopwords=True, sublinear_tf=True, devolver=True,
    )
    pred_lsi, modelo_lsi = _entrenar_y_predecir(
        tabular, train, test, x_tab_train, x_tab_test, [svd_tr, flags_train], [svd_te, flags_test],
    )
    met_lsi = metricas(y_test, pred_lsi)
    experimentos.append({
        "id": "tfidf_limpio_e_indicadores",
        "hipotesis": "Limpiar HTML, normalizar Unicode/abreviaturas, quitar stop words y combinar TF-IDF + LSI con indicadores handcrafted mejora la tasación.",
        "decision": "candidato",
        **met_lsi,
    })

    # 4. Stacking de 2 niveles: Ridge OOF sobre TF-IDF (1,2) -> meta-modelo HGB
    print("texto: [4/5] stacking de 2 niveles (Ridge OOF sobre TF-IDF -> HGB)", flush=True)
    y_obj_train = objetivo_modelo(tabular, train, y_train)
    oof_tfidf, test_tfidf_score, vec_stack, ridge_stack = stacking_tfidf_ridge(
        limpio_train, limpio_test, y_obj_train,
    )
    terminos = extraer_terminos_influyentes(vec_stack, ridge_stack, top=15)
    svd_top_tr, svd_top_te = svd_tr[:, :20], svd_te[:, :20]
    pred_stack, modelo_stack = _entrenar_y_predecir(
        tabular,
        train,
        test,
        x_tab_train,
        x_tab_test,
        [oof_tfidf[:, None], flags_train, svd_top_tr],
        [test_tfidf_score[:, None], flags_test, svd_top_te],
    )
    met_stack = metricas(y_test, pred_stack)
    experimentos.append({
        "id": "stacking_tfidf_hgb",
        "hipotesis": "Stacking de 2 niveles (Ridge out-of-fold sobre TF-IDF 1–2 gramas + handcrafted + LSI compacto -> HGB) captura el vocabulario completo sin diluir las features tabulares.",
        "decision": "candidato",
        **met_stack,
    })

    # 5. Embeddings densos multilingües (MiniLM) en muestra reciente con stacking Ridge
    embedder_ok = False
    sirve_embed = False
    artefacto_embed = None
    n_muestra_train, n_muestra_test = 5000, 1500
    print(f"texto: [5/5] embeddings MiniLM en muestra reciente ({n_muestra_train}/{n_muestra_test})", flush=True)
    try:
        m_train = train.iloc[-n_muestra_train:].reset_index(drop=True)
        m_test = test.iloc[-n_muestra_test:].reset_index(drop=True)
        m_limpio_tr = limpio_train.iloc[-n_muestra_train:].reset_index(drop=True)
        m_limpio_te = limpio_test.iloc[-n_muestra_test:].reset_index(drop=True)

        emb_train, emb_test = calcular_embeddings(m_train, m_test, m_limpio_tr, m_limpio_te)
        y_obj_m = objetivo_modelo(tabular, m_train, m_train[OBJETIVO].to_numpy(dtype=float))
        oof_emb, test_emb_score, ridge_emb, svd_emb, emb_red_tr, emb_red_te = stacking_embeddings_ridge(
            emb_train, emb_test, y_obj_m,
        )
        pred_embed, modelo_embed = _entrenar_y_predecir(
            tabular,
            m_train,
            m_test,
            x_tab_train[-n_muestra_train:],
            x_tab_test[-n_muestra_test:],
            [oof_emb[:, None], emb_red_tr, flags_train[-n_muestra_train:]],
            [test_emb_score[:, None], emb_red_te, flags_test[-n_muestra_test:]],
        )
        embedder_ok = True
        y_m_test = m_test[OBJETIVO].to_numpy(dtype=float)
        met_embed = metricas(y_m_test, pred_embed)
        met_tab_muestra = metricas(y_m_test, pred_tab[-n_muestra_test:])
        met_stack_muestra = metricas(y_m_test, pred_stack[-n_muestra_test:])

        referencia_muestra = min(met_tab_muestra["mae"], met_stack_muestra["mae"])
        sirve_embed = bool(met_embed["mae"] < referencia_muestra * UMBRAL_MEJORA)
        artefacto_embed = {
            "modelo": modelo_embed,
            "ridge_embed": ridge_emb,
            "svd_embed": svd_emb,
            "train_df": m_train,
            "x_train": np.hstack([
                x_tab_train[-n_muestra_train:],
                oof_emb[:, None],
                emb_red_tr,
                flags_train[-n_muestra_train:],
            ]),
        }
        experimentos.append({
            "id": "embeddings_minilm",
            "hipotesis": "Embeddings multilingües (MiniLM) comprimidos vía stacking Ridge capturan semántica que TF-IDF no ve.",
            "decision": "candidato",
            "comentario": (
                f"Medido en las últimas {n_muestra_train} captaciones de train y {n_muestra_test} de test. "
                f"En esa misma muestra: tabular MAE {met_tab_muestra['mae']:.1f}, "
                f"stacking TF-IDF MAE {met_stack_muestra['mae']:.1f}, MiniLM MAE {met_embed['mae']:.1f}."
            ),
            "muestra_train": n_muestra_train,
            "muestra_test": n_muestra_test,
            **met_embed,
        })
    except Exception as exc:
        experimentos.append({
            "id": "embeddings_minilm",
            "hipotesis": "Embeddings multilingües (MiniLM) comprimidos vía stacking Ridge capturan semántica que TF-IDF no ve.",
            "decision": "no_corrido",
            "comentario": f"No se pudieron calcular embeddings: {exc}",
            "mae": None,
            "mape": None,
            "mediana_error_pct": None,
            "n": 0,
        })

    candidatos_full = [
        e for e in experimentos
        if e["decision"] == "candidato" and e["id"] != "embeddings_minilm" and e.get("mae") is not None
    ]
    mejor_full = min(candidatos_full, key=lambda e: e["mae"]) if candidatos_full else None
    sirve_full = bool(mejor_full and mejor_full["mae"] < base["mae"] * UMBRAL_MEJORA)

    familia = tabular.get("familia")
    error_barrios_ganador = None

    if sirve_embed and artefacto_embed is not None:
        paquete = construir_paquete(
            modo="embeddings",
            familia="hgb_embeddings",
            tabular=tabular,
            modelo_texto=artefacto_embed["modelo"],
            train_df=artefacto_embed["train_df"],
            x_train_completo=artefacto_embed["x_train"],
            ridge_embed=artefacto_embed["ridge_embed"],
            svd_embed=artefacto_embed["svd_embed"],
            usar_embeddings=True,
        )
        guardar_paquete(paquete)
        familia = paquete["familia"]
    elif sirve_full and mejor_full is not None:
        ganador_id = mejor_full["id"]
        if ganador_id == "stacking_tfidf_hgb":
            x_tr_win = np.hstack([x_tab_train, oof_tfidf[:, None], flags_train, svd_top_tr])
            paquete = construir_paquete(
                modo="stacking_tfidf",
                familia="hgb_stacking_tfidf",
                tabular=tabular,
                modelo_texto=modelo_stack,
                train_df=train,
                x_train_completo=x_tr_win,
                tfidf=vec_lsi,
                svd=svd_lsi,
                svd_cols=20,
                tfidf_stack=vec_stack,
                ridge_texto=ridge_stack,
            )
            error_barrios_ganador = error_por_grupo(test, pred_stack, "barrio")
        elif ganador_id == "tfidf_limpio_e_indicadores":
            x_tr_win = np.hstack([x_tab_train, svd_tr, flags_train])
            paquete = construir_paquete(
                modo="tfidf_lsi",
                familia="hgb_tfidf",
                tabular=tabular,
                modelo_texto=modelo_lsi,
                train_df=train,
                x_train_completo=x_tr_win,
                tfidf=vec_lsi,
                svd=svd_lsi,
            )
            error_barrios_ganador = error_por_grupo(test, pred_lsi, "barrio")
        else:
            x_tr_win = np.hstack([x_tab_train, flags_train])
            paquete = construir_paquete(
                modo="handcrafted",
                familia="hgb_handcrafted",
                tabular=tabular,
                modelo_texto=modelo_flags,
                train_df=train,
                x_train_completo=x_tr_win,
            )
            error_barrios_ganador = error_por_grupo(test, pred_flags, "barrio")
        guardar_paquete(paquete)
        familia = paquete["familia"]
    else:
        SERVICIO.write_text(json.dumps({
            "ruta": (MODELO_DIR / "modelo.joblib").relative_to(ROOT).as_posix(),
            "familia": familia,
            "usa_texto": False,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    for exp in experimentos:
        if sirve_embed and exp["id"] == "embeddings_minilm":
            exp["decision"] = "elegido"
            exp["comentario"] = (exp.get("comentario") or "") + " Se sirve este modelo."
        elif not sirve_embed and sirve_full and mejor_full is not None and exp["id"] == mejor_full["id"]:
            exp["decision"] = "elegido"
        elif exp["id"] == "embeddings_minilm" and exp["decision"] == "candidato":
            exp["decision"] = "medido_en_muestra"
            exp["comentario"] = (
                (exp.get("comentario") or "")
                + " No supera al enfoque clásico por >=1%: se evita su costo de RAM y latencia."
            )
        elif exp["decision"] == "candidato":
            exp["decision"] = "medido"

    bitacora = cargar_bitacora()
    bitacora["nlp"] = {
        "corte_temporal": str(pd.Timestamp(corte).date()),
        "modelo_servido": familia,
        "usa_texto": bool(sirve_embed or sirve_full),
        "embeddings": embedder_ok,
        "experimentos": experimentos,
        "terminos_influyentes": terminos,
        "error_por_barrio": error_barrios_ganador,
    }
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    BITACORA.write_text(json.dumps(bitacora, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps([{k: e.get(k) for k in ("id", "mae", "mape", "decision")} for e in experimentos], indent=2))
    return bitacora


def _entrenar_y_predecir(tabular, train, test, x_tab_train, x_tab_test, bloques_train, bloques_test):
    modelo = _estimador("hgb")
    x_train = np.hstack([x_tab_train, *bloques_train])
    x_test = np.hstack([x_tab_test, *bloques_test])
    y_train_usd = train[OBJETIVO].to_numpy(dtype=float)
    y_obj = objetivo_modelo(tabular, train, y_train_usd)
    modelo.fit(x_train, y_obj)
    pred_raw = modelo.predict(x_test)
    return desde_objetivo(tabular, test, pred_raw), modelo


def main() -> None:
    entrenar_texto()
