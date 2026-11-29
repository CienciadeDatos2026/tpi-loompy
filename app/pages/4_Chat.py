import html
import re
import sys
import time
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.estilo import iniciar_base

if not st.session_state.get("_en_router"):
    iniciar_base("LoomPy · Chat")

CLAUDE_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,500;1,6..72,400&family=Manrope:wght@400;500;600;700&display=swap');

:root {
  --claude-bg: #ffffff;
  --claude-surface: #ffffff;
  --claude-subtle: #f3f1ea;
  --claude-user: #eeece4;
  --claude-border: #e5e1d8;
  --claude-border-strong: #d5cfc2;
  --claude-ink: #1f1e1d;
  --claude-muted: #6b675f;
  --claude-accent: #a72424;
  --claude-accent-soft: #f9ecea;
}

/* Lienzo cálido y columna centrada tipo Claude */
.stApp {
  background: var(--claude-bg) !important;
  color: var(--claude-ink) !important;
}
.block-container {
  max-width: 780px !important;
  padding-top: 1.4rem !important;
  padding-bottom: 5rem !important;
}

/* Barra superior discreta */
.claude-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding-bottom: 0.75rem;
  margin-bottom: 0.75rem;
  border-bottom: 1px solid var(--claude-border);
}
.claude-brand {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  font-size: 0.9rem;
  font-weight: 600;
  color: var(--claude-ink);
}
.claude-spark {
  width: 22px;
  height: 22px;
  border-radius: 7px;
  background: var(--claude-accent);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 0.85rem;
  line-height: 1;
}
.claude-model-tag {
  font-size: 0.76rem;
  font-weight: 500;
  color: var(--claude-muted);
  background: var(--claude-subtle);
  border: 1px solid var(--claude-border);
  border-radius: 999px;
  padding: 0.18rem 0.6rem;
}

/* Pantalla vacía centrada estilo Claude */
.claude-hero {
  text-align: center;
  padding: 3.2rem 1rem 1.8rem;
}
.claude-hero-mark {
  width: 44px;
  height: 44px;
  margin: 0 auto 1rem;
  border-radius: 14px;
  background: var(--claude-accent-soft);
  color: var(--claude-accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 1.45rem;
}
.claude-hero h1 {
  font-family: 'Newsreader', Georgia, serif !important;
  font-weight: 400 !important;
  font-size: 2.25rem !important;
  line-height: 1.18 !important;
  letter-spacing: -0.02em !important;
  color: var(--claude-ink) !important;
  margin: 0 0 0.65rem 0 !important;
}
.claude-hero p {
  font-size: 0.95rem;
  color: var(--claude-muted);
  max-width: 520px;
  margin: 0 auto 1.25rem;
  line-height: 1.5;
}
.claude-cap-row {
  display: inline-flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 0.4rem;
}

/* Botones de sugerencia suaves (sin borde grueso ni sombra dura) */
.stApp div.stButton > button {
  background: var(--claude-surface) !important;
  color: var(--claude-ink) !important;
  border: 1px solid var(--claude-border) !important;
  border-radius: 14px !important;
  box-shadow: 0 1px 2px rgba(31, 30, 29, 0.04) !important;
  padding: 0.65rem 0.85rem !important;
  font-weight: 500 !important;
  font-size: 0.86rem !important;
  text-align: left !important;
  transition: background-color 0.15s ease, border-color 0.15s ease, transform 0.12s ease !important;
}
.stApp div.stButton > button:hover {
  background: var(--claude-subtle) !important;
  border-color: var(--claude-border-strong) !important;
}
.stApp div.stButton > button:active {
  transform: translateY(0.5px) !important;
  box-shadow: none !important;
}
.stApp div.stButton > button * {
  color: var(--claude-ink) !important;
}

/* Mensajes: usuario en burbuja cálida, asistente limpio sobre el lienzo */
[data-testid='stChatMessage'] {
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
  border-radius: 0 !important;
  padding: 0.55rem 0 !important;
  margin-bottom: 0.4rem !important;
  gap: 0.85rem !important;
}
[data-testid='stChatMessage']:has([data-testid='chatAvatarIcon-user']) {
  background: var(--claude-user) !important;
  border: 1px solid var(--claude-border) !important;
  border-radius: 18px !important;
  padding: 0.85rem 1.15rem !important;
  margin: 0.65rem 0 0.9rem !important;
}
[data-testid='stChatMessage'] p,
[data-testid='stChatMessage'] li {
  font-size: 0.97rem !important;
  line-height: 1.65 !important;
  color: var(--claude-ink) !important;
}

/* Bloque de pensamiento / herramientas tipo Claude */
[data-testid='stChatMessage'] [data-testid='stExpander'],
[data-testid='stChatMessage'] [data-testid='stStatusWidget'] {
  background: var(--claude-subtle) !important;
  border: 1px solid var(--claude-border) !important;
  border-radius: 14px !important;
  box-shadow: none !important;
  margin-bottom: 0.85rem !important;
}
[data-testid='stChatMessage'] [data-testid='stExpander'] summary,
[data-testid='stChatMessage'] [data-testid='stStatusWidget'] summary {
  font-size: 0.84rem !important;
  font-weight: 500 !important;
  color: var(--claude-muted) !important;
}

/* Línea de tiempo minimalista dentro del bloque de pensamiento */
.cl-step {
  position: relative;
  padding: 0.4rem 0 0.55rem 1rem;
  margin: 0.25rem 0 0.25rem 0.35rem;
  border-left: 1.5px solid var(--claude-border-strong);
}
.cl-step:last-child {
  padding-bottom: 0.2rem;
}
.cl-step-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.45rem;
  margin-bottom: 0.2rem;
}
.cl-dot {
  position: absolute;
  left: -5px;
  top: 0.62rem;
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: var(--claude-border-strong);
}
.cl-dot--tool {
  background: var(--claude-accent);
}
.cl-step-title {
  font-size: 0.84rem;
  font-weight: 600;
  color: var(--claude-ink);
}
.cl-step-time {
  margin-left: auto;
  font-size: 0.74rem;
  color: var(--claude-muted);
  font-variant-numeric: tabular-nums;
}
.cl-step-thought {
  font-size: 0.84rem;
  color: var(--claude-muted);
  line-height: 1.5;
  white-space: pre-wrap;
}
.cl-tool-card {
  margin-top: 0.35rem;
  background: var(--claude-surface);
  border: 1px solid var(--claude-border);
  border-radius: 10px;
  padding: 0.55rem 0.75rem;
}
.cl-tool-args {
  font-size: 0.76rem;
  color: var(--claude-muted);
  margin-bottom: 0.25rem;
  word-break: break-word;
}
.cl-tool-args code {
  background: var(--claude-subtle);
  color: var(--claude-ink);
  padding: 0.1rem 0.4rem;
  border-radius: 5px;
}
.cl-tool-result {
  font-size: 0.83rem;
  color: var(--claude-ink);
  line-height: 1.45;
}
.cl-cite-list {
  margin-top: 0.4rem;
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
}
.cl-cite {
  background: var(--claude-bg);
  border: 1px solid var(--claude-border);
  border-radius: 8px;
  padding: 0.4rem 0.6rem;
  font-size: 0.79rem;
  color: var(--claude-ink);
}
.cl-cite span {
  display: block;
  color: var(--claude-muted);
  margin-top: 0.1rem;
}

/* Badges discretos */
.cl-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  font-size: 0.73rem;
  font-weight: 600;
  padding: 0.16rem 0.55rem;
  border-radius: 999px;
  border: 1px solid var(--claude-border);
  background: var(--claude-surface);
  color: var(--claude-muted);
}
.cl-pill--ml {
  color: var(--claude-accent);
  background: var(--claude-accent-soft);
  border-color: #ebc9c5;
}
.cl-pill--sql {
  color: #294c7a;
  background: #eff4fb;
  border-color: #d2e0f3;
}
.cl-pill--rag {
  color: #27583b;
  background: #eff7f1;
  border-color: #cfe5d5;
}
.cl-pill--alert {
  color: #8a4b08;
  background: #fdf4e7;
  border-color: #efd8b5;
}

/* Pie sutil de respuesta */
.cl-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  margin-top: 0.7rem;
  padding-top: 0.55rem;
  border-top: 1px solid var(--claude-border);
}
.cl-footer-left,
.cl-footer-right {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.74rem;
  color: var(--claude-muted);
}

/* Composer flotante estilo Claude */
[data-testid='stBottom'],
[data-testid='stBottom'] > div {
  background: transparent !important;
}
[data-testid='stBottomBlockContainer'] {
  background: linear-gradient(to top, var(--claude-bg) 78%, rgba(255, 255, 255, 0)) !important;
  padding-top: 0.75rem !important;
}
[data-testid='stChatInput'] {
  max-width: 780px !important;
  margin: 0 auto !important;
}
[data-testid='stChatInput'] > div {
  background: var(--claude-surface) !important;
  border: 1px solid var(--claude-border-strong) !important;
  border-radius: 20px !important;
  box-shadow: 0 4px 18px rgba(31, 30, 29, 0.06) !important;
  padding: 0.2rem 0.35rem !important;
}
[data-testid='stChatInput'] > div:focus-within {
  border-color: var(--claude-accent) !important;
  box-shadow: 0 4px 20px rgba(167, 36, 36, 0.1) !important;
}
[data-testid='stChatInput'] textarea {
  color: var(--claude-ink) !important;
  font-size: 0.95rem !important;
}
[data-testid='stChatInputSubmitButton'] {
  background: var(--claude-accent) !important;
  color: #ffffff !important;
  border-radius: 99px !important;
}
</style>
"""

st.markdown(CLAUDE_CSS, unsafe_allow_html=True)

HERRAMIENTAS_UI: dict[str, tuple[str, str]] = {
    "sugerir_precio": ("Tasador ML", "cl-pill--ml"),
    "consultar_sql": ("Text-to-SQL", "cl-pill--sql"),
    "consultar_manual": ("Manual RAG", "cl-pill--rag"),
    "proponer_alerta": ("Alerta HITL", "cl-pill--alert"),
}

SEMILLAS = [
    (
        "Tasar un 3 ambientes en Palermo (75 m²)",
        "Si mañana captamos un 3 ambientes en Palermo de 75 m², ¿qué precio de publicación deberíamos sugerir?",
    ),
    (
        "Barrios donde el dueño pide +20% sobre tasación",
        "¿En qué barrios el precio pedido por el dueño supera a la tasación en más de un 20%?",
    ),
    (
        "Desvío entre precio pedido y cierre en CABA",
        "¿Cuánto se desvía el precio pedido respecto del precio de cierre, por barrio y tipología?",
    ),
    (
        "¿Qué datos están prohibidos al tasar?",
        "¿Qué datos no se pueden usar al sugerir el precio de una captación?",
    ),
    (
        "¿Cómo funciona la alerta del 15%?",
        "Si el pedido del dueño se va muy arriba del rango, ¿qué hay que hacer y quién lo aprueba?",
    ),
    (
        "Simular sobreprecio: Palermo 75 m² a USD 400k",
        "Captamos un departamento de 75 m² y 3 ambientes en Palermo donde el dueño pide USD 400.000. ¿Qué precio sugerimos y qué alerta corresponde?",
    ),
]


def _esc(texto: object) -> str:
    return html.escape(str(texto or ""))


def _stream_markdown(texto: str):
    """Emite la respuesta en bloques cortos preservando saltos de línea y Markdown."""
    for fragmento in re.findall(r"\S+\s*|\n", texto):
        yield fragmento
        time.sleep(0.018)


def _resumen_herramientas(herramientas: list[str]) -> str:
    unicas = list(dict.fromkeys(herramientas))
    if not unicas:
        return "respuesta directa"
    return " · ".join(HERRAMIENTAS_UI.get(h, (h.replace("_", " "), ""))[0] for h in unicas)


def _footer_html(herramientas: list[str], origen: str | None = None, duracion_s: float | None = None, modelo: str | None = None) -> str:
    unicas = list(dict.fromkeys(herramientas))
    pills = []
    for nombre in unicas:
        etiqueta, clase = HERRAMIENTAS_UI.get(nombre, (nombre.replace("_", " "), ""))
        pills.append(f"<span class='cl-pill {clase}'>{_esc(etiqueta)}</span>")
    if not pills:
        pills.append("<span class='cl-pill'>Respuesta directa</span>")

    meta = []
    if origen == "agente":
        meta.append(_esc(modelo or "Agente LLM"))
    elif origen:
        meta.append("Respaldo local")
    if duracion_s is not None:
        meta.append(f"{duracion_s:.1f}s")

    return (
        "<div class='cl-footer'>"
        f"  <div class='cl-footer-left'>{''.join(pills)}</div>"
        f"  <div class='cl-footer-right'>{_esc(' · '.join(meta))}</div>"
        "</div>"
    )


def _render_paso(paso: dict) -> None:
    tipo = paso.get("tipo", "pensamiento")
    titulo = paso.get("titulo", "Paso")
    detalle = paso.get("detalle") or ""
    duracion_ms = paso.get("duracion_ms")
    tiempo = f"{duracion_ms} ms" if duracion_ms is not None else ""

    if tipo == "herramienta":
        nombre_tool = paso.get("herramienta", "")
        etiqueta, clase = HERRAMIENTAS_UI.get(nombre_tool, (paso.get("etiqueta") or nombre_tool, ""))
        args = paso.get("args") or {}
        pares = ", ".join(f"{k}={v!r}" for k, v in args.items() if v not in (None, "", 0))
        args_html = f"<div class='cl-tool-args'>Parámetros: <code>{_esc(pares)}</code></div>" if pares else ""
        st.markdown(
            "<div class='cl-step'>"
            "  <span class='cl-dot cl-dot--tool'></span>"
            "  <div class='cl-step-head'>"
            f"    <span class='cl-step-title'>{_esc(titulo)}</span>"
            f"    <span class='cl-pill {clase}'>{_esc(etiqueta)}</span>"
            f"    <span class='cl-step-time'>{_esc(tiempo)}</span>"
            "  </div>"
            "  <div class='cl-tool-card'>"
            f"    {args_html}"
            f"    <div class='cl-tool-result'>{_esc(detalle)}</div>"
            "  </div>"
            "</div>",
            unsafe_allow_html=True,
        )
        datos = paso.get("datos") or {}
        if datos.get("sql"):
            st.code(datos["sql"], language="sql")
        if datos.get("citas"):
            citas_html = "".join(
                f"<div class='cl-cite'><strong>[{_esc(c.get('id'))}] {_esc(c.get('titulo') or '')}</strong>"
                f"<span>{_esc(c.get('texto') or '')}…</span></div>"
                for c in datos["citas"]
            )
            st.markdown(f"<div class='cl-cite-list'>{citas_html}</div>", unsafe_allow_html=True)
    else:
        st.markdown(
            "<div class='cl-step'>"
            "  <span class='cl-dot'></span>"
            "  <div class='cl-step-head'>"
            f"    <span class='cl-step-title'>{_esc(titulo)}</span>"
            f"    <span class='cl-step-time'>{_esc(tiempo)}</span>"
            "  </div>"
            f"  <div class='cl-step-thought'>{_esc(detalle)}</div>"
            "</div>",
            unsafe_allow_html=True,
        )


def _render_traza_guardada(mensaje: dict) -> None:
    pasos = mensaje.get("pasos") or []
    if not pasos:
        return
    tools_txt = _resumen_herramientas(mensaje.get("herramientas") or [])
    duracion = mensaje.get("duracion_s")
    tiempo_txt = f"durante {duracion:.1f}s" if duracion is not None else f"en {len(pasos)} pasos"
    etiqueta = f"Pensó {tiempo_txt} · {tools_txt}"
    with st.expander(etiqueta, expanded=False):
        for paso in pasos:
            _render_paso(paso)


if "chat" not in st.session_state:
    st.session_state["chat"] = []

# Botón discreto de nuevo chat solo cuando ya hay conversación
if st.session_state["chat"]:
    _, col_new = st.columns([5.2, 1.3], vertical_alignment="center")
    with col_new:
        if st.button("+ Nuevo chat", width="stretch"):
            st.session_state["chat"] = []
            st.session_state.pop("pendiente", None)
            st.rerun()

# Estado vacío minimalista estilo Claude
if not st.session_state["chat"]:
    st.markdown(
        "<div class='claude-hero'>"
        "  <h1>Buenos días.</h1>"
        "  <p>Consultá un precio de captación en CABA, explorá el histórico Gold con SQL o revisá el manual de tasación.</p>"
        "</div>",
        unsafe_allow_html=True,
    )
    cols = st.columns(2)
    for idx, (titulo, semilla) in enumerate(SEMILLAS):
        with cols[idx % 2]:
            if st.button(titulo, key=f"cl_seed_{idx}", help=semilla, width="stretch"):
                st.session_state["pendiente"] = semilla
                st.rerun()

# Historial de mensajes
for mensaje in st.session_state["chat"]:
    es_usuario = mensaje["rol"] == "asesor"
    avatar = ":material/person:" if es_usuario else ":material/auto_awesome:"
    with st.chat_message("user" if es_usuario else "assistant", avatar=avatar):
        if not es_usuario:
            _render_traza_guardada(mensaje)
        st.markdown(mensaje["texto"])
        if not es_usuario:
            st.markdown(
                _footer_html(
                    mensaje.get("herramientas") or [],
                    origen=mensaje.get("origen"),
                    duracion_s=mensaje.get("duracion_s"),
                    modelo=mensaje.get("modelo"),
                ),
                unsafe_allow_html=True,
            )

# Entrada flotante estilo Claude
pregunta = st.chat_input("¿Cómo puedo ayudarte hoy?")
if st.session_state.get("pendiente"):
    pregunta = st.session_state.pop("pendiente")

if pregunta:
    st.session_state["chat"].append({"rol": "asesor", "texto": pregunta})
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(pregunta)

    with st.chat_message("assistant", avatar=":material/auto_awesome:"):
        contador = {"n": 0}
        with st.status("Pensando…", expanded=True) as estado_live:
            def _en_paso(paso: dict) -> None:
                contador["n"] += 1
                titulo_live = paso.get("titulo") or "Procesando…"
                estado_live.update(label=f"Pensando · {titulo_live}")
                _render_paso(paso)

            from src.agent import responder

            salida = responder(pregunta, on_step=_en_paso)

            herramientas = salida.get("herramientas") or []
            duracion_s = salida.get("duracion_s")
            tools_txt = _resumen_herramientas(herramientas)
            tiempo_txt = f"durante {duracion_s:.1f}s" if duracion_s is not None else f"en {contador['n']} pasos"
            estado_live.update(
                label=f"Pensó {tiempo_txt} · {tools_txt}",
                state="complete",
                expanded=False,
            )

        texto = salida.get("respuesta") or ""
        if salida.get("error_agente"):
            texto += "\n\n_Respondí con el respaldo local porque la llamada al modelo no cerró._"

        st.write_stream(_stream_markdown(texto))
        st.markdown(
            _footer_html(
                herramientas,
                origen=salida.get("origen"),
                duracion_s=duracion_s,
                modelo=salida.get("modelo"),
            ),
            unsafe_allow_html=True,
        )

    st.session_state["chat"].append({
        "rol": "loompy",
        "texto": texto,
        "herramientas": herramientas,
        "pasos": salida.get("pasos") or [],
        "origen": salida.get("origen"),
        "modelo": salida.get("modelo"),
        "duracion_s": duracion_s,
    })
