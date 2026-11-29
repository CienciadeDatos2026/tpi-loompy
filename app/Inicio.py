"""Punto de entrada y router principal de la aplicación LoomPy."""

import importlib
import sys
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import app.estilo as estilo_mod
import app.iconos as iconos_mod

estilo_mod = importlib.reload(estilo_mod)
iconos_mod = importlib.reload(iconos_mod)

LOGO = estilo_mod.LOGO
iniciar_base = estilo_mod.iniciar_base
TARJETAS_BENTO = iconos_mod.TARJETAS_BENTO
render_bento_inicio = iconos_mod.render_bento_inicio
render_hero_inicio = iconos_mod.render_hero_inicio
render_tarjeta_bento = iconos_mod.render_tarjeta_bento


OCULTAR_SIDEBAR_INICIO_CSS = """
<style>
section[data-testid='stSidebar'],
[data-testid='stSidebar'],
[data-testid='stSidebarCollapsedControl'],
[data-testid='collapsedControl'],
[data-testid='stExpandSidebarButton'] {
  display: none !important;
  width: 0 !important;
  min-width: 0 !important;
}
</style>
"""

PAGINAS_POR_RUTA: dict[str, object] = {}


def pagina_inicio() -> None:
    """Vista principal con el Bento Grid de navegación SPA sin sidebar."""
    st.markdown(render_hero_inicio(LOGO), unsafe_allow_html=True)

    if hasattr(st, "page_link") and PAGINAS_POR_RUTA:
        fila_1 = TARJETAS_BENTO[:2]
        fila_2 = TARJETAS_BENTO[2:]

        with st.container():
            for orden, (col, tarjeta) in enumerate(zip(st.columns(2, gap="small"), fila_1)):
                with col:
                    st.markdown(render_tarjeta_bento(tarjeta, orden), unsafe_allow_html=True)
                    st.page_link(
                        PAGINAS_POR_RUTA[tarjeta.href],
                        label=tarjeta.titulo,
                        use_container_width=True,
                    )

            for orden, (col, tarjeta) in enumerate(zip(st.columns(3, gap="small"), fila_2), start=2):
                with col:
                    st.markdown(render_tarjeta_bento(tarjeta, orden), unsafe_allow_html=True)
                    st.page_link(
                        PAGINAS_POR_RUTA[tarjeta.href],
                        label=tarjeta.titulo,
                        use_container_width=True,
                    )
    else:
        st.markdown(render_bento_inicio(LOGO), unsafe_allow_html=True)


iniciar_base("LoomPy")

if hasattr(st, "navigation") and hasattr(st, "Page"):
    pagina_home = st.Page(pagina_inicio, title="Inicio", default=True)
    pagina_tasador = st.Page("pages/1_Tasador.py", title="Tasador", url_path="Tasador")
    pagina_mercado = st.Page("pages/2_Mercado.py", title="Mercado", url_path="Mercado")
    pagina_pipeline = st.Page("pages/3_Pipeline.py", title="Pipeline", url_path="Pipeline")
    pagina_chat = st.Page("pages/4_Chat.py", title="Chat", url_path="Chat")
    pagina_bitacora = st.Page("pages/5_Bitacora.py", title="Bitácora", url_path="Bitacora")

    PAGINAS_POR_RUTA.update(
        {
            "Tasador": pagina_tasador,
            "Mercado": pagina_mercado,
            "Pipeline": pagina_pipeline,
            "Chat": pagina_chat,
            "Bitacora": pagina_bitacora,
        }
    )

    navegacion = st.navigation(
        [
            pagina_home,
            pagina_tasador,
            pagina_mercado,
            pagina_pipeline,
            pagina_chat,
            pagina_bitacora,
        ]
    )
    if navegacion.title == "Inicio":
        st.markdown(OCULTAR_SIDEBAR_INICIO_CSS, unsafe_allow_html=True)

    st.session_state["_en_router"] = True
    try:
        navegacion.run()
    finally:
        st.session_state["_en_router"] = False
else:
    st.markdown(OCULTAR_SIDEBAR_INICIO_CSS, unsafe_allow_html=True)
    pagina_inicio()
