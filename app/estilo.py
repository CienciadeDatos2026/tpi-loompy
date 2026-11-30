"""Utilidades de estilo, configuración de página y formateo numérico de LoomPy."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from app.iconos import css_iconos_sidebar

ROJO = "#a72424"
NEGRO = "#333333"
CREMA = "#f0f0f0"

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
LOGO = STATIC_DIR / "logo.png"
GLOBALS_CSS = APP_DIR / "globals.css"


def leer_css(ruta: Path = GLOBALS_CSS) -> str:
    """Lee una hoja de estilos externa y la envuelve en <style>."""
    if ruta.exists():
        return f"<style>\n{ruta.read_text(encoding='utf-8')}\n</style>"
    return ""


def cargar_css(ruta: Path = GLOBALS_CSS) -> None:
    """Inyecta una hoja de estilos externa en la página actual."""
    css = leer_css(ruta)
    if css:
        st.markdown(css, unsafe_allow_html=True)


CSS = leer_css()


def iniciar_base(titulo_pagina: str = "LoomPy") -> None:
    """Configura el shell base de Streamlit (page_config y hoja de estilos)."""
    st.set_page_config(
        page_title=titulo_pagina,
        page_icon=str(LOGO) if LOGO.exists() else "⌂",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    cargar_css(GLOBALS_CSS)
    st.markdown(css_iconos_sidebar(), unsafe_allow_html=True)


def aplicar(titulo: str, bajada: str) -> None:
    """Renderiza el encabezado de una sección e inicializa el estilo si no corre bajo el router."""
    if not st.session_state.get("_en_router"):
        iniciar_base(f"LoomPy · {titulo}")
    st.markdown(f"<h1 class='page-title'>{titulo}</h1>", unsafe_allow_html=True)
    if bajada:
        st.markdown(f"<p class='sub'>{bajada}</p>", unsafe_allow_html=True)


def plata(valor) -> str:
    if valor is None:
        return "—"
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return "—"
    if numero != numero:
        return "—"
    texto = f"{int(round(numero)):,}".replace(",", ".")
    return f"USD {texto}"


def miles(valor, decimales: int = 0) -> str:
    if valor is None:
        return "—"
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return "—"
    if numero != numero:
        return "—"
    if decimales:
        texto = f"{numero:,.{decimales}f}"
        return texto.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{int(round(numero)):,}".replace(",", ".")
