"""Estilo LoomPy: wordmark rojo sobre negro, trabajo en crema."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

ROJO = "#a72424"
NEGRO = "#111111"
CREMA = "#f6f3ef"
LOGO = Path(__file__).resolve().parent / "static" / "logo.png"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Sans+3:wght@400;600;700&display=swap');

html, body, [class*="css"] { font-family: "Source Sans 3", sans-serif; }
.stApp { background: #f6f3ef; }
h1, h2, h3, h4 { font-family: "Source Sans 3", sans-serif !important; letter-spacing: -0.03em; color: #1c1917; }
.block-container { padding-top: 1.2rem; max-width: 1120px; }

[data-testid="stSidebar"] { background: #111111; border-right: 0; }
[data-testid="stSidebar"] [data-testid="stLogo"] { margin: 0.4rem 0 0.2rem; }
[data-testid="stSidebar"] [data-testid="stLogo"] img { width: 168px; height: auto; }
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebarCollapsedControl"] button { color: #f6f3ef; background: #111111; }
[data-testid="stSidebarNav"] a {
  border-radius: 10px;
  color: #f6f3ef !important;
}
[data-testid="stSidebarNav"] a[aria-current="page"] {
  background: #a72424 !important;
  color: #fff !important;
}
[data-testid="stSidebar"] hr { border-color: #2a2a2a; }

header[data-testid="stHeader"] { background: transparent; }
#MainMenu, footer, [data-testid="stToolbar"] { display: none; }

div.stButton > button[kind="primary"], div.stFormSubmitButton > button {
  background: #a72424;
  border: 0;
  color: #fff;
  border-radius: 999px;
  padding: 0.45rem 1.1rem;
}
div.stButton > button[kind="secondary"] {
  border-radius: 999px;
  border-color: #e4ddd4;
  background: #fff;
}

[data-testid="stMetricValue"] { color: #a72424; }
[data-testid="stMetricLabel"] { color: #6b6560; }

.banda {
  background: #111111;
  border-radius: 22px;
  padding: 1.4rem 1.6rem 1.2rem;
  margin-bottom: 1.1rem;
}
.banda img { width: min(420px, 100%); }
.frase { color: #f3e7e7; font-size: 1.05rem; margin: 0.2rem 0 0; }

.ficha {
  background: #fff;
  border: 1px solid #eadfd6;
  border-radius: 18px;
  padding: 1.15rem 1.25rem 1rem;
  box-shadow: 0 12px 28px rgba(17, 17, 17, 0.05);
}
.precio {
  font-size: 2.7rem;
  font-weight: 700;
  line-height: 1;
  color: #a72424;
  margin: 0.15rem 0 0.35rem;
  letter-spacing: -0.03em;
}
.sub { color: #6b6560; font-size: 0.98rem; margin: 0; }
.kicker { color: #a72424; font-size: 0.78rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; margin: 0; }
.alerta {
  background: #fdeceb;
  border-left: 4px solid #a72424;
  padding: 0.75rem 0.95rem;
  border-radius: 10px;
  color: #3b1d1d;
}
.ok {
  background: #eef6ef;
  border-left: 4px solid #2f6b45;
  padding: 0.75rem 0.95rem;
  border-radius: 10px;
  color: #1d3324;
}
.vacio {
  background: #fff;
  border: 1px dashed #e0d5cb;
  border-radius: 18px;
  padding: 1.4rem 1.2rem;
  color: #6b6560;
}
.tarjeta { margin-bottom: 0.7rem; min-height: 6.6rem; }
.tarjeta h3 { margin: 0 0 0.25rem; font-size: 1.15rem; }
.tarjeta p { margin: 0; color: #6b6560; }
[data-testid="stForm"] {
  background: #fff;
  border: 1px solid #eadfd6;
  border-radius: 18px;
  padding: 0.4rem 0.85rem 0.9rem;
}
div[data-testid="stVerticalBlockBorderWrapper"] {
  background: #fff;
  border: 1px solid #eadfd6 !important;
  border-radius: 18px !important;
  box-shadow: 0 12px 28px rgba(17, 17, 17, 0.05);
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
