import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.estilo import CREMA, ROJO, aplicar, miles
from src.config import PUBLISHED

aplicar(
    "Mercado",
    "Lo que se está publicando ahora, en dólares por metro. La barra más larga es el barrio más caro.",
)

ruta = PUBLISHED / "gold_mercado_barrio.parquet"
if not ruta.exists():
    st.warning("Todavía no hay mercado para mostrar.")
    st.stop()

datos = pd.read_parquet(ruta)
tipologia = st.selectbox("Tipo", ["Departamento", "PH", "Casa"])
vista = datos[datos["tipologia"] == tipologia].sort_values("usd_m2_mediana")
if vista.empty:
    st.info("No hay avisos de ese tipo en la ventana reciente.")
    st.stop()

fig, ax = plt.subplots(figsize=(8, max(4.2, 0.32 * len(vista))))
fig.patch.set_facecolor(CREMA)
ax.set_facecolor("#ffffff")
ax.barh(vista["barrio"], vista["usd_m2_mediana"], color=ROJO, height=0.72)
ax.set_xlim(0, vista["usd_m2_mediana"].max() * 1.08)
ax.set_xlabel("USD por m²")
ax.tick_params(colors="#1c1917")
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
ax.spines["left"].set_color("#e4ddd4")
ax.spines["bottom"].set_color("#e4ddd4")
fig.tight_layout()
st.pyplot(fig)

tabla = vista.sort_values("usd_m2_mediana", ascending=False).rename(columns={
    "barrio": "Barrio",
    "n_avisos": "Avisos",
    "usd_m2_p25": "Piso",
    "usd_m2_mediana": "Mediana",
    "usd_m2_p75": "Techo",
})
for columna in ("Piso", "Mediana", "Techo"):
    tabla[columna] = tabla[columna].map(lambda v: miles(v))
tabla["Avisos"] = tabla["Avisos"].map(lambda v: miles(v))
st.dataframe(tabla[["Barrio", "Avisos", "Piso", "Mediana", "Techo"]], hide_index=True, width="stretch")
