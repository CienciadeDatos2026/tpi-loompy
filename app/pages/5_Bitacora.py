import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.estilo import aplicar, miles
from src.config import ARTIFACTS

aplicar(
    "Qué se probó",
    "Cada fila es una idea medida con captaciones posteriores al corte. El pedido del dueño se midió y se dejó afuera.",
)

NOMBRES = {
    "baseline_mediana_barrio": "Mediana del barrio",
    "ridge_tabular": "Recta",
    "hgb_tabular": "Árbol",
    "hgb_tabular_sin_relativizar": "Árbol sin relativizar",
    "negativo_precio_dueno": "Pedido del dueño",
    "comparacion_lab1_superficie": "Recta solo con metros",
    "tabular_sin_texto": "Sin leer el texto",
    "tfidf_sin_limpiar_html": "HTML sin limpiar",
    "indicadores_handcrafted": "Indicadores de dominio",
    "tfidf_limpio_e_indicadores": "TF-IDF + LSI + indicadores",
    "stacking_tfidf_hgb": "Stacking TF-IDF → Árbol",
    "embeddings_minilm": "Embeddings MiniLM",
}
DECISIONES = {
    "linea_base": "Referencia",
    "elegido": "Elegida",
    "candidata": "Medida",
    "candidato": "Medida",
    "descartado": "Descartada",
    "comparacion": "Comparación",
    "referencia": "Referencia",
    "medido": "Medida",
    "medido_en_muestra": "Medida en una muestra",
    "no_corrido": "No se corrió",
}


def _vista(frame: pd.DataFrame) -> pd.DataFrame:
    datos = frame.copy()
    datos["Prueba"] = datos["id"].map(lambda nombre: NOMBRES.get(nombre, nombre)) if "id" in datos else ""
    if "mae" in datos:
        datos["Error USD/m²"] = datos["mae"].map(lambda v: miles(v) if pd.notna(v) else "—")
    if "decision" in datos:
        datos["Decisión"] = datos["decision"].map(lambda nombre: DECISIONES.get(nombre, nombre))
    que = datos["comentario"].fillna("") if "comentario" in datos else pd.Series("", index=datos.index)
    if "hipotesis" in datos:
        que = que.where(que.astype(str).str.strip() != "", datos["hipotesis"].fillna(""))
    datos["Qué se probó"] = que
    columnas = [c for c in ("Prueba", "Error USD/m²", "Decisión", "Qué se probó") if c in datos.columns]
    return datos[columnas]


ruta = ARTIFACTS / "bitacora.json"
if not ruta.exists():
    st.warning("Todavía no hay pruebas para mostrar.")
    st.stop()

bitacora = json.loads(ruta.read_text(encoding="utf-8"))
nlp = bitacora.get("nlp") or {}
servido = nlp.get("modelo_servido")
usa_texto = bool(nlp.get("usa_texto")) or servido in {
    "hgb_embeddings", "hgb_stacking_tfidf", "hgb_tfidf", "hgb_handcrafted",
}
st.caption(
    f"Corte: {bitacora.get('corte_temporal')} · "
    f"{miles(bitacora.get('n_train'))} para ajustar · {miles(bitacora.get('n_test'))} para medir"
    + (f" · en uso: {servido} (usa texto)" if usa_texto else "")
)

experimentos = pd.DataFrame(bitacora.get("experimentos") or [])
if not experimentos.empty:
    st.dataframe(_vista(experimentos), hide_index=True, width="stretch")

texto = pd.DataFrame(nlp.get("experimentos") or [])
if not texto.empty:
    st.subheader("Leer el aviso (NLP)")
    st.dataframe(_vista(texto), hide_index=True, width="stretch")

terminos = nlp.get("terminos_influyentes") or {}
positivos = terminos.get("positivos") or []
negativos = terminos.get("negativos") or []
if positivos or negativos:
    st.subheader("Términos que más mueven el USD/m²")
    col_pos, col_neg = st.columns(2)
    with col_pos:
        st.caption("Empujan el precio hacia arriba")
        df_pos = pd.DataFrame(positivos)[["termino", "peso"]].rename(columns={"termino": "Término", "peso": "Peso"})
        st.dataframe(df_pos, hide_index=True, width="stretch")
    with col_neg:
        st.caption("Empujan el precio hacia abajo")
        df_neg = pd.DataFrame(negativos)[["termino", "peso"]].rename(columns={"termino": "Término", "peso": "Peso"})
        st.dataframe(df_neg, hide_index=True, width="stretch")

barrios = pd.DataFrame(bitacora.get("error_por_barrio") or [])
if not barrios.empty:
    st.subheader("Dónde el error es más grande")
    barrios = barrios.sort_values("mae", ascending=False)
    barrios = barrios.rename(columns={"barrio": "Barrio", "mae": "Error USD/m²", "n": "Captaciones"})
    if "Error USD/m²" in barrios:
        barrios["Error USD/m²"] = barrios["Error USD/m²"].map(lambda v: miles(v))
    if "Captaciones" in barrios:
        barrios["Captaciones"] = barrios["Captaciones"].map(lambda v: miles(v))
    visibles = [c for c in ("Barrio", "Error USD/m²", "Captaciones") if c in barrios.columns]
    st.dataframe(barrios[visibles], hide_index=True, width="stretch")
