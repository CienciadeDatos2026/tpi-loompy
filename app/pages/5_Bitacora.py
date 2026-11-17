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
    "negativo_precio_dueno": "Pedido del dueño",
    "comparacion_lab1_superficie": "Recta solo con metros",
    "tabular_sin_texto": "Sin leer el texto",
    "tfidf_sin_limpiar_html": "HTML sin limpiar",
    "tfidf_limpio_e_indicadores": "Texto limpio",
    "embeddings_minilm": "Texto del aviso",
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
servido = (bitacora.get("nlp") or {}).get("modelo_servido")
st.caption(
    f"Corte: {bitacora.get('corte_temporal')} · "
    f"{miles(bitacora.get('n_train'))} para ajustar · {miles(bitacora.get('n_test'))} para medir"
    + (" · en uso: el texto del aviso" if servido == "hgb_embeddings" else "")
)

experimentos = pd.DataFrame(bitacora.get("experimentos") or [])
if not experimentos.empty:
    st.dataframe(_vista(experimentos), hide_index=True, width="stretch")

nlp = bitacora.get("nlp") or {}
texto = pd.DataFrame(nlp.get("experimentos") or [])
if not texto.empty:
    st.subheader("Leer el aviso")
    st.dataframe(_vista(texto), hide_index=True, width="stretch")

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
