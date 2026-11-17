"""Utilidades de estilo, configuración de página y formateo numérico de LoomPy."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

ROJO = "#a72424"
NEGRO = "#333333"
CREMA = "#f0f0f0"

STATIC_DIR = Path(__file__).resolve().parent / "static"
LOGO = STATIC_DIR / "logo.png"
ESTILO_CSS = STATIC_DIR / "estilo.css"


def leer_css() -> str:
    """Lee la hoja de estilos externa desde app/static/estilo.css."""
    if ESTILO_CSS.exists():
        return f"<style>\n{ESTILO_CSS.read_text(encoding='utf-8')}\n</style>"
    return ""


CSS = leer_css()


def iniciar_base(titulo_pagina: str = "LoomPy") -> None:
    """Configura el shell base de Streamlit (page_config, logo y hoja de estilos)."""
    st.set_page_config(
        page_title=titulo_pagina,
        page_icon=str(LOGO) if LOGO.exists() else "⌂",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    if LOGO.exists():
        st.logo(str(LOGO), size="large")
    st.markdown(leer_css(), unsafe_allow_html=True)


def aplicar(titulo: str, bajada: str) -> None:
    """Renderiza el encabezado de una sección e inicializa el estilo si no corre bajo el router."""
    if not st.session_state.get("_en_router"):
        iniciar_base(f"LoomPy · {titulo}")
    st.markdown("<p class='kicker'>LoomPy</p>", unsafe_allow_html=True)
    st.markdown(f"## {titulo}")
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
