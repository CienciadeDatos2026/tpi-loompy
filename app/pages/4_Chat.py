import sys
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.estilo import aplicar

aplicar(
    "Chat",
    "Preguntá por un inmueble o por el mercado. La respuesta dice de dónde salió.",
)

SEMILLAS = [
    ("Precio en Palermo", "Si mañana captamos un 3 ambientes en Palermo de 75 m², ¿qué precio de publicación deberíamos sugerir?"),
    ("Dónde negociar", "¿En qué barrios el precio pedido por el dueño supera a la tasación en más de un 20%?"),
    ("Pedido contra cierre", "¿Cuánto se desvía el precio pedido respecto del precio de cierre, por barrio y tipología?"),
    ("Qué no usar", "¿Qué datos no se pueden usar al sugerir el precio de una captación?"),
    ("Cómo se aprueba", "Si el pedido del dueño se va muy arriba del rango, ¿qué hay que hacer y quién lo aprueba?"),
]

if "chat" not in st.session_state:
    st.session_state["chat"] = []

st.caption("Preguntas frecuentes")
for titulo, semilla in SEMILLAS:
    if st.button(titulo, help=semilla, width="stretch"):
        st.session_state["pendiente"] = semilla

pregunta = st.chat_input("Escribí una pregunta")
if st.session_state.get("pendiente"):
    pregunta = st.session_state.pop("pendiente")

if pregunta:
    st.session_state["chat"].append({"rol": "asesor", "texto": pregunta})
    with st.spinner("Buscando…"):
        from src.agent import responder

        salida = responder(pregunta)
    herramientas = ", ".join(salida.get("herramientas") or []) or "ninguna"
    texto = salida.get("respuesta") or ""
    if salida.get("error_agente"):
        texto += "\n\n_Respondí con el respaldo local porque la llamada al modelo no cerró._"
    st.session_state["chat"].append({"rol": "loompy", "texto": texto, "herramientas": herramientas})

for mensaje in st.session_state["chat"]:
    with st.chat_message("user" if mensaje["rol"] == "asesor" else "assistant"):
        st.write(mensaje["texto"])
        if mensaje.get("herramientas"):
            st.caption(f"Fuente: {mensaje['herramientas'].replace('_', ' ')}")
