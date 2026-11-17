"""Punto de entrada y router principal de la aplicación LoomPy."""

import sys
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.estilo import LOGO, iniciar_base
from app.iconos import render_bento_inicio


def pagina_inicio() -> None:
    """Vista principal con el Bento Grid de navegación."""
    st.markdown(render_bento_inicio(LOGO), unsafe_allow_html=True)


iniciar_base("LoomPy")

if hasattr(st, "navigation") and hasattr(st, "Page"):
    navegacion = st.navigation(
        [
            st.Page(pagina_inicio, title="Inicio", default=True),
            st.Page("pages/1_Tasador.py", title="Tasador", url_path="Tasador"),
            st.Page("pages/2_Mercado.py", title="Mercado", url_path="Mercado"),
            st.Page("pages/3_Pipeline.py", title="Pipeline", url_path="Pipeline"),
            st.Page("pages/4_Chat.py", title="Chat", url_path="Chat"),
            st.Page("pages/5_Bitacora.py", title="Bitácora", url_path="Bitacora"),
        ]
    )
    st.session_state["_en_router"] = True
    try:
        navegacion.run()
    finally:
        st.session_state["_en_router"] = False
else:
    pagina_inicio()
