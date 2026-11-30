import html
import re
import sys
import time
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.estilo import cargar_css, iniciar_base

if not st.session_state.get("_en_router"):
    iniciar_base("LoomPy · Chat")

cargar_css(Path(__file__).with_suffix(".css"))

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
        "Precio del dueño y ley 25.326",
        "¿Puedo usar el precio pedido por el dueño para tasar y qué dice la ley 25326 sobre sus datos personales?",
    ),
    (
        "Pasamanos y datos del aviso",
        "¿Qué exige el código de edificación sobre un pasamanos en una escalera y qué datos del aviso sí puedo usar para tasar?",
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
