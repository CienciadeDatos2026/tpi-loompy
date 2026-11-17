import base64
import sys
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.estilo import CSS, LOGO

st.set_page_config(
    page_title="LoomPy",
    page_icon=str(LOGO) if LOGO.exists() else "⌂",
    layout="wide",
    initial_sidebar_state="expanded",
)
if LOGO.exists():
    st.logo(str(LOGO), size="large")
st.markdown(CSS, unsafe_allow_html=True)

if LOGO.exists():
    logo = base64.b64encode(LOGO.read_bytes()).decode()
    st.markdown(
        f"<div class='banda'><img alt='LoomPy' src='data:image/png;base64,{logo}'/>"
        "<p class='frase'>El precio para publicar cuando una inmobiliaria capta un inmueble en CABA.</p></div>",
        unsafe_allow_html=True,
    )

c1, c2, c3 = st.columns(3)
with c1:
    st.markdown("<div class='ficha tarjeta'><h3>Tasador</h3><p>Un inmueble, un precio y un rango.</p></div>", unsafe_allow_html=True)
    st.page_link("pages/1_Tasador.py", label="Tasar una captación")
with c2:
    st.markdown("<div class='ficha tarjeta'><h3>Mercado</h3><p>Qué se está pidiendo, barrio por barrio.</p></div>", unsafe_allow_html=True)
    st.page_link("pages/2_Mercado.py", label="Ver el mercado")
with c3:
    st.markdown("<div class='ficha tarjeta'><h3>Chat</h3><p>Preguntas de una captación o de la gerencia.</p></div>", unsafe_allow_html=True)
    st.page_link("pages/4_Chat.py", label="Hacer una pregunta")

st.write("")
st.page_link("pages/3_Pipeline.py", label="Calidad de los datos")
st.page_link("pages/5_Bitacora.py", label="Qué se probó y qué se dejó afuera")
