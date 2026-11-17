"""Estilo LoomPy: diseño claro con bordes definidos (1px Primary) y sombra desplazada (0 2px 0 0 Primary)."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

ROJO = "#a3241c"
NEGRO = "#2b2b2b"
CREMA = "#fafafa"
LOGO = Path(__file__).resolve().parent / "static" / "logo.png"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

:root {
  --color-primary: #2b2b2b;
  --color-accent: #a3241c;
  --color-bg: #fafafa;
  --color-surface: #ffffff;
  --color-input: #eeeeee;
  --color-muted: #5a5a5a;
  --color-placeholder: #8e8e8e;
}

html, body, [class*="css"] {
  font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, sans-serif;
  color: var(--color-primary);
}

.stApp {
  background: var(--color-bg);
  color: var(--color-primary);
}

h1, h2, h3, h4 {
  font-family: "Plus Jakarta Sans", sans-serif !important;
  letter-spacing: -0.02em;
  color: var(--color-primary) !important;
  font-weight: 700 !important;
  margin-bottom: 0.5rem !important; /* 8px gap */
}

.block-container {
  padding-top: 1.5rem;
  max-width: 1120px;
}

/* Sidebar siempre claro con borde 1px Primary */
[data-testid="stSidebar"] {
  background: var(--color-surface) !important;
  border-right: 1px solid var(--color-primary) !important;
}
[data-testid="stSidebar"] [data-testid="stLogo"] { margin: 0.5rem 0 0.25rem; }
[data-testid="stSidebar"] [data-testid="stLogo"] img { width: 168px; height: auto; }

/* Botones de colapsar y expandir el sidebar en tema claro con estilo del sistema */
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebarCollapsedControl"] button,
[data-testid="stExpandSidebarButton"],
[data-testid="collapsedControl"] button {
  color: var(--color-primary) !important;
  background: var(--color-surface) !important;
  border: 1px solid var(--color-primary) !important;
  border-radius: 12px !important;
  box-shadow: 0 2px 0 0 var(--color-primary) !important;
}
[data-testid="stSidebarCollapseButton"] button *,
[data-testid="stSidebarCollapsedControl"] button *,
[data-testid="stExpandSidebarButton"] *,
[data-testid="collapsedControl"] button * {
  fill: var(--color-primary) !important;
  color: var(--color-primary) !important;
}

/* Navegación del sidebar */
[data-testid="stSidebarNav"] a {
  border-radius: 12px !important;
  color: var(--color-primary) !important;
  border: 1px solid transparent !important;
  padding: 0.45rem 0.75rem !important;
  margin-bottom: 4px !important;
  text-decoration: none !important;
  font-weight: 500 !important;
}
[data-testid="stSidebarNav"] a span {
  color: var(--color-primary) !important;
}
[data-testid="stSidebarNav"] a:hover {
  background: var(--color-input) !important;
  border: 1px solid var(--color-primary) !important;
}
[data-testid="stSidebarNav"] a[aria-current="page"] {
  background: var(--color-accent) !important;
  color: #ffffff !important;
  border: 1px solid var(--color-primary) !important;
  box-shadow: 0 2px 0 0 var(--color-primary) !important;
  font-weight: 600 !important;
}
[data-testid="stSidebarNav"] a[aria-current="page"] span {
  color: #ffffff !important;
}
[data-testid="stSidebar"] hr {
  border-color: #e0e0e0 !important;
}

header[data-testid="stHeader"] { background: transparent; }
#MainMenu,
footer,
[data-testid="stToolbarActions"],
[data-testid="stAppDeployButton"],
[data-testid="stMainMenu"],
[data-testid="stDecoration"] { display: none !important; }

/* Botones primarios y secundarios: Border 1px Primary + Shadow 0 2px 0 0 Primary */
div.stButton > button,
div.stFormSubmitButton > button {
  border: 1px solid var(--color-primary) !important;
  border-radius: 12px !important;
  box-shadow: 0 2px 0 0 var(--color-primary) !important;
  padding: 0.5rem 1.15rem !important;
  font-weight: 600 !important;
  transition: transform 0.08s ease, box-shadow 0.08s ease !important;
}
div.stButton > button[kind="primary"],
div.stFormSubmitButton > button {
  background: var(--color-accent) !important;
  color: #ffffff !important;
}
div.stButton > button[kind="primary"] *,
div.stFormSubmitButton > button * {
  color: #ffffff !important;
}
div.stButton > button[kind="secondary"] {
  background: var(--color-surface) !important;
  color: var(--color-primary) !important;
}
div.stButton > button[kind="secondary"] * {
  color: var(--color-primary) !important;
}
div.stButton > button:active,
div.stFormSubmitButton > button:active {
  transform: translateY(1px) !important;
  box-shadow: 0 1px 0 0 var(--color-primary) !important;
}

/* Inputs con fondo gris claro (#eeeeee), radio redondeado y jerarquía de gaps (4px / 8px / 16px) */
[data-testid="stWidgetLabel"] {
  margin-bottom: 4px !important;
}
[data-testid="stWidgetLabel"] p {
  color: var(--color-primary) !important;
  font-weight: 600 !important;
  font-size: 0.95rem !important;
}
[data-baseweb="input"],
[data-baseweb="select"] > div,
[data-baseweb="textarea"] {
  background-color: var(--color-input) !important;
  border: 1px solid transparent !important;
  border-radius: 12px !important;
  color: var(--color-primary) !important;
}
[data-baseweb="input"] input,
[data-baseweb="textarea"] textarea,
[data-baseweb="select"] span {
  color: var(--color-primary) !important;
}
[data-baseweb="input"] input::placeholder,
[data-baseweb="textarea"] textarea::placeholder {
  color: var(--color-placeholder) !important;
}
[data-baseweb="input"]:focus-within,
[data-baseweb="select"] > div:focus-within,
[data-baseweb="textarea"]:focus-within {
  border-color: var(--color-primary) !important;
  background-color: #ffffff !important;
}
[data-testid="stNumberInput"] button {
  color: var(--color-primary) !important;
}

/* Links: Underline */
.main a,
[data-testid="stPageLink-NavLink"] {
  color: var(--color-primary) !important;
  text-decoration: underline !important;
  text-underline-offset: 3px !important;
  font-weight: 600 !important;
}
[data-testid="stPageLink-NavLink"] p,
[data-testid="stPageLink-NavLink"] span {
  color: var(--color-primary) !important;
  text-decoration: underline !important;
  text-underline-offset: 3px !important;
  font-weight: 600 !important;
}

/* Métricas */
[data-testid="stMetricValue"] {
  color: var(--color-accent) !important;
  font-weight: 700 !important;
}
[data-testid="stMetricLabel"] {
  color: var(--color-muted) !important;
  font-weight: 600 !important;
}

/* Tarjetas, contenedores y formularios: Border 1px Primary, Radius 16px, Shadow 0 2px 0 0 Primary */
.banda {
  background: var(--color-surface);
  border: 1px solid var(--color-primary);
  border-radius: 16px;
  box-shadow: 0 2px 0 0 var(--color-primary);
  padding: 1.5rem;
  margin-bottom: 1.5rem; /* 24px gap */
}
.banda img { width: min(380px, 100%); }
.frase {
  color: var(--color-primary);
  font-size: 1.05rem;
  margin: 0.5rem 0 0; /* 8px gap */
}

.ficha {
  background: var(--color-surface);
  border: 1px solid var(--color-primary);
  border-radius: 16px;
  padding: 1.25rem;
  box-shadow: 0 2px 0 0 var(--color-primary);
}
.precio {
  font-size: 2.6rem;
  font-weight: 700;
  line-height: 1.05;
  color: var(--color-accent);
  margin: 0.25rem 0 0.5rem;
  letter-spacing: -0.03em;
}
.sub {
  color: var(--color-muted);
  font-size: 0.98rem;
  margin: 0 0 1rem; /* 16px gap */
}
.kicker {
  color: var(--color-accent);
  font-size: 0.78rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  margin: 0 0 0.25rem; /* 4px gap */
}
.alerta {
  background: #fdeceb;
  border: 1px solid var(--color-primary);
  border-left: 4px solid var(--color-accent);
  box-shadow: 0 2px 0 0 var(--color-primary);
  padding: 0.75rem 1rem;
  border-radius: 12px;
  color: var(--color-primary);
  margin: 0.5rem 0;
}
.ok {
  background: #eef6ef;
  border: 1px solid var(--color-primary);
  border-left: 4px solid #2f6b45;
  box-shadow: 0 2px 0 0 var(--color-primary);
  padding: 0.75rem 1rem;
  border-radius: 12px;
  color: var(--color-primary);
  margin: 0.5rem 0;
}
.vacio {
  background: var(--color-surface);
  border: 1px dashed var(--color-primary);
  border-radius: 16px;
  padding: 1.5rem 1.25rem;
  color: var(--color-muted);
}
.tarjeta {
  margin-bottom: 0.5rem; /* 8px gap */
  min-height: 6.8rem;
}
.tarjeta h3 {
  margin: 0 0 0.5rem !important; /* 8px gap */
  font-size: 1.2rem;
  color: var(--color-primary) !important;
}
.tarjeta p {
  margin: 0;
  color: var(--color-muted);
}

[data-testid="stForm"],
div[data-testid="stVerticalBlockBorderWrapper"],
[data-testid="stExpander"] {
  background: var(--color-surface) !important;
  border: 1px solid var(--color-primary) !important;
  border-radius: 16px !important;
  box-shadow: 0 2px 0 0 var(--color-primary) !important;
}
[data-testid="stForm"] {
  padding: 1.25rem !important;
}
</style>
"""


def aplicar(titulo: str, bajada: str) -> None:
    st.set_page_config(
        page_title=f"LoomPy · {titulo}",
        page_icon=str(LOGO) if LOGO.exists() else "⌂",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    if LOGO.exists():
        st.logo(str(LOGO), size="large")
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(f"<p class='kicker'>LoomPy</p>", unsafe_allow_html=True)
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
