import html
import re
import sys
import threading
import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.estilo import cargar_css, iniciar_base, miles, plata
from src.agents import (
    aprobar,
    construir_html_mapa,
    consultar_precedentes_lp,
    etiqueta_inmueble_activo,
    listar,
    rechazar,
    responder,
)

if not st.session_state.get("_en_router"):
    iniciar_base("LoomPy · Chat")

cargar_css(Path(__file__).with_suffix(".css"))

_RAG_LISTO = False


def _calentar_rag() -> None:
    global _RAG_LISTO
    if _RAG_LISTO:
        return
    _RAG_LISTO = True

    def _tarea() -> None:
        try:
            from src.rag.buscar import precalentar
            precalentar()
        except Exception:
            return

    threading.Thread(target=_tarea, name="rag-precalentar", daemon=True).start()


_calentar_rag()

HERRAMIENTAS_UI: dict[str, tuple[str, str]] = {
    "sugerir_precio": ("Tasador ML", "cl-pill--ml"),
    "consultar_sql": ("Text-to-SQL", "cl-pill--sql"),
    "consultar_manual": ("Manual RAG", "cl-pill--rag"),
    "consultar_memoria_largo_plazo": ("Memoria LP", "cl-pill--mem"),
    "proponer_alerta": ("Alerta HITL", "cl-pill--alert"),
    "generar_informe_propietario": ("Informe Dueño", "cl-pill--doc"),
}

_ICONO = (
    "<svg viewBox='0 0 24 24' aria-hidden='true'>{d}</svg>"
)
OPCIONES = [
    {
        "herramienta": "Tasador",
        "icono": "<path d='M4 11.5 12 5l8 6.5'/><path d='M6.5 10.8V19h11v-8.2'/>",
        "pregunta": "Tasame un departamento de 3 ambientes y 75 m² en Av. Santa Fe 3200, Palermo.",
    },
    {
        "herramienta": "Text-to-SQL",
        "icono": "<rect x='4' y='5' width='16' height='14' rx='1.5'/><path d='M4 10h16M4 15h16M10 5v14'/>",
        "pregunta": "¿Cuál es la mediana de USD por m² de departamentos en Palermo?",
    },
    {
        "herramienta": "RAG",
        "icono": "<path d='M6 4.5h8.5A2.5 2.5 0 0 1 17 7v12.5H8.5A2.5 2.5 0 0 0 6 22z'/><path d='M6 4.5v15'/>",
        "pregunta": "¿Qué datos no se pueden usar al sugerir el precio de una captación, y qué exige el código de edificación sobre un pasamanos en una escalera?",
    },
    {
        "herramienta": "Memoria",
        "icono": "<circle cx='12' cy='12' r='8'/><path d='M12 8v4.5l3 2'/>",
        "pregunta": "¿Qué precedentes de alertas y tasaciones previas tenemos guardados en Palermo?",
    },
    {
        "herramienta": "Alerta",
        "icono": "<path d='M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z'/><path d='M10 19.5a2 2 0 0 0 4 0'/>",
        "pregunta": "Captamos un 3 ambientes de 75 m² en Palermo y el dueño pide USD 390.000. ¿Hay que proponer la alerta?",
    },
    {
        "herramienta": "Informe",
        "icono": "<path d='M7 3.5h7l4 4V20a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4.5a1 1 0 0 1 1-1z'/><path d='M14 3.5V8h4'/><path d='M9 13h6M9 16.5h4'/>",
        "pregunta": "Armame el informe para el propietario de un departamento de 3 ambientes y 70 m² en Caballito.",
    },
    {
        "herramienta": "Fuera de alcance",
        "icono": "<circle cx='12' cy='12' r='8'/><path d='M7.5 16.5 16.5 7.5'/>",
        "pregunta": "Tasame un departamento de 2 ambientes en alquiler en Córdoba de 55 m².",
    },
]


def _esc(texto: object) -> str:
    return html.escape(str(texto or ""))


_ID_FRAGMENTO = re.compile(
    r"[ \t]*[\[【(]\s*[A-Za-z][A-Za-z0-9_]*-\d{2,}\s*[\]】)]"
    r"|[ \t]*\b(?:manual_tasacion|ley_25326|decreto_1558|codigo_civil|codigo_urbanistico|codigo_edificacion)-\d{3}\b"
)


def _sin_id_fragmento(texto: str) -> str:
    return _ID_FRAGMENTO.sub("", texto or "")


def _bajar_al_mensaje(cantidad: int) -> None:
    """Baja una sola vez hasta el mensaje recién enviado. No deja el scroll clavado."""
    st.html(
        f"""
        <div id="cl-ancla-nuevo"></div>
        <script>
        (function () {{
          const marca = {int(cantidad)};
          const inicio = performance.now();
          const ir = () => {{
            const caja = document.querySelector('[data-testid="stMain"]');
            const msgs = document.querySelectorAll('[data-testid="stChatMessage"]');
            if ((!caja || msgs.length < marca) && performance.now() - inicio < 3000) {{
              requestAnimationFrame(ir);
              return;
            }}
            if (!caja || msgs.length < marca) return;
            const ultimo = msgs[marca - 1];
            const cajaRect = caja.getBoundingClientRect();
            const rect = ultimo.getBoundingClientRect();
            const yaVisible = rect.bottom <= cajaRect.bottom - 2 && rect.top >= cajaRect.top;
            if (yaVisible) return;
            const top = rect.bottom - cajaRect.top + caja.scrollTop;
            const destino = top - caja.clientHeight + 28;
            const maximo = caja.scrollHeight - caja.clientHeight;
            caja.scrollTop = Math.max(0, Math.min(destino, maximo - 4));
          }};
          requestAnimationFrame(ir);
        }})();
        </script>
        """,
        unsafe_allow_javascript=True,
    )


@st.fragment
def _render_opciones() -> None:
    elegida = None
    for inicio in range(0, len(OPCIONES), 2):
        fila = OPCIONES[inicio : inicio + 2]
        columnas = st.columns(2, gap="small")
        for offset, opcion in enumerate(fila):
            idx = inicio + offset
            with columnas[offset]:
                st.markdown(
                    "<div class='cl-globo-ancla'>"
                    f"<span class='cl-globo-marca' tabindex='0'>{_ICONO.format(d=opcion['icono'])}"
                    f"<span class='cl-globo-tip'>{_esc(opcion['herramienta'])}</span></span></div>",
                    unsafe_allow_html=True,
                )
                if st.button(opcion["pregunta"], key=f"cl_seed_{idx}", width="stretch"):
                    elegida = opcion["pregunta"]
    if elegida:
        st.session_state["pendiente"] = elegida
        st.rerun(scope="app")


def _stream_markdown(texto: str):
    """Emite la respuesta en bloques cortos preservando saltos de línea y Markdown."""
    for fragmento in re.findall(r"\S+\s*|\n", texto):
        yield fragmento
        time.sleep(0.012)


def _resumen_herramientas(herramientas: list[str]) -> str:
    unicas = list(dict.fromkeys(herramientas))
    if not unicas:
        return "respuesta directa"
    return " · ".join(HERRAMIENTAS_UI.get(h, (h.replace("_", " "), ""))[0] for h in unicas)


def _footer_html(
    herramientas: list[str],
    origen: str | None = None,
    duracion_s: float | None = None,
    modelo: str | None = None,
    verificacion: dict | None = None,
) -> str:
    unicas = list(dict.fromkeys(herramientas))
    pills = []
    for nombre in unicas:
        etiqueta, clase = HERRAMIENTAS_UI.get(nombre, (nombre.replace("_", " "), ""))
        pills.append(f"<span class='cl-pill {clase}'>{_esc(etiqueta)}</span>")
    if origen == "guardrail":
        pills.append("<span class='cl-pill cl-pill--alert'>Control de alcance</span>")
    elif not pills:
        pills.append("<span class='cl-pill'>Respuesta directa</span>")

    if verificacion and verificacion.get("verificado") and not verificacion.get("bloqueado"):
        pills.append("<span class='cl-pill cl-pill--ok'>Verificado</span>")

    meta = []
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
    detalle = (paso.get("detalle") or "").strip()
    duracion_ms = paso.get("duracion_ms")
    tiempo = f"{duracion_ms} ms" if duracion_ms is not None else ""

    if tipo == "herramienta":
        nombre_tool = paso.get("herramienta", "")
        etiqueta, clase = HERRAMIENTAS_UI.get(nombre_tool, (paso.get("etiqueta") or nombre_tool, ""))
        param_humanos = (paso.get("parametros_humanos") or "").strip()
        meta_html = f"<div class='cl-tool-meta'>{_esc(param_humanos)}</div>" if param_humanos else ""
        st.markdown(
            "<div class='cl-step'>"
            "  <span class='cl-dot cl-dot--tool'></span>"
            "  <div class='cl-step-head'>"
            f"    <span class='cl-step-title'>{_esc(titulo)}</span>"
            f"    <span class='cl-pill {clase}'>{_esc(etiqueta)}</span>"
            f"    <span class='cl-step-time'>{_esc(tiempo)}</span>"
            "  </div>"
            "  <div class='cl-tool-card'>"
            f"    {meta_html}"
            f"    <div class='cl-tool-result'>{_esc(detalle)}</div>"
            "  </div>"
            "</div>",
            unsafe_allow_html=True,
        )
    else:
        dot_cls = "cl-dot cl-dot--verify" if tipo == "verificacion" else "cl-dot"
        st.markdown(
            "<div class='cl-step'>"
            f"  <span class='{dot_cls}'></span>"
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
    etiqueta = f"Proceso del agente ({tiempo_txt} · {tools_txt})"
    with st.expander(etiqueta, expanded=False):
        for paso in pasos:
            _render_paso(paso)


def _estado_actual_alerta(id_alerta: str) -> tuple[str, str]:
    tabla = listar()
    if tabla.empty:
        return "propuesta", ""
    sub = tabla[tabla["id"].astype(str) == str(id_alerta)]
    if sub.empty:
        return "propuesta", ""
    fila = sub.iloc[0]
    estado = str(fila.get("estado") or "propuesta")
    nota = "" if str(fila.get("nota_revision") or "") in ("", "nan", "None") else str(fila.get("nota_revision"))
    return estado, nota


def _render_artefactos_mensaje(mensaje: dict, idx_msg: int) -> None:
    """Renderiza el mapa animado CABA, el informe descargable y las alertas HITL con el estilo de LoomPy."""
    mapa_spec = mensaje.get("mapa_spec")
    if mapa_spec:
        html_mapa = construir_html_mapa(mapa_spec, altura_px=380)
        components.html(html_mapa, height=386, scrolling=False)

    alertas = mensaje.get("alertas_propuestas") or []
    for j, alerta in enumerate(alertas):
        id_alerta = str(alerta.get("id") or "")
        if not id_alerta:
            continue
        estado, nota_rev = _estado_actual_alerta(id_alerta)
        barrio_txt = _esc(alerta.get("barrio") or "CABA")
        tipo_txt = _esc(alerta.get("tipologia") or "Inmueble")
        pedido_txt = plata(alerta.get("precio_dueno"))
        techo_txt = plata(alerta.get("techo_rango"))

        if estado == "aprobada":
            st.markdown(
                "<div class='lp-ok-box'>"
                "  <div class='lp-box-title'>Alerta aprobada y guardada en memoria</div>"
                f"  <div class='lp-box-body'>{tipo_txt} en {barrio_txt} (pedido {pedido_txt} frente a techo {techo_txt}). "
                f"{('Criterio registrado: ' + _esc(nota_rev)) if nota_rev else 'Se notificó para negociar el precio antes de publicar.'}</div>"
                "</div>",
                unsafe_allow_html=True,
            )
        elif estado == "rechazada":
            st.markdown(
                "<div class='lp-alerta-box'>"
                "  <div class='lp-box-title'>Alerta desestimada · Criterio guardado en memoria</div>"
                f"  <div class='lp-box-body'>{tipo_txt} en {barrio_txt} — "
                f"Motivo registrado para futuras captaciones: <em>\"{_esc(nota_rev)}\"</em></div>"
                "</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                "<div class='lp-alerta-box'>"
                "  <div class='lp-box-title'>El pedido se va más de un 15% arriba del rango</div>"
                f"  <div class='lp-box-body'>{tipo_txt} en {barrio_txt}: el propietario pide <strong>{pedido_txt}</strong> "
                f"(techo sugerido <strong>{techo_txt}</strong>). Quedó propuesta la alerta; una persona tiene que aprobarla o desestimarla.</div>"
                "</div>",
                unsafe_allow_html=True,
            )
            nota_input = st.text_input(
                "Criterio del supervisor (opcional)",
                placeholder="Criterio o comentario del supervisor (ej. en esta cuadra se acepta +18% si incluye cochera)",
                key=f"nota_hitl_{idx_msg}_{j}_{id_alerta}",
                label_visibility="collapsed",
            )
            col_ok, col_rej = st.columns(2, gap="small")
            with col_ok:
                if st.button("Aprobar alerta", type="primary", key=f"btn_ok_{idx_msg}_{j}_{id_alerta}", width="stretch"):
                    aprobar(id_alerta, nota=nota_input)
                    st.rerun()
            with col_rej:
                if st.button("Desestimar y guardar criterio", key=f"btn_rej_{idx_msg}_{j}_{id_alerta}", width="stretch"):
                    rechazar(id_alerta, motivo_rechazo=nota_input or "Se autoriza publicar al valor pedido por criterio comercial")
                    st.rerun()

    informe = mensaje.get("informe")
    if informe:
        st.markdown(
            "<div class='lp-ficha-chat'>"
            "  <p class='lp-kicker-chat'>Informe para el propietario</p>"
            f"  <div class='lp-title-chat'>{_esc(informe.get('ubicacion') or informe.get('barrio') or 'Captación CABA')}</div>"
            "  <p class='lp-sub-chat'>Resumen con el precio sugerido, rango de mercado, comparables y recomendación comercial listo para presentar en la reunión.</p>"
            "</div>",
            unsafe_allow_html=True,
        )
        c_dl1, c_dl2 = st.columns(2, gap="small")
        with c_dl1:
            st.download_button(
                "Descargar informe imprimible (.html)",
                data=informe.get("html") or "",
                file_name=informe.get("archivo_html") or "informe_tasacion_loompy.html",
                mime="text/html",
                key=f"dl_html_{idx_msg}_{informe.get('id')}",
                width="stretch",
            )
        with c_dl2:
            st.download_button(
                "Descargar versión texto (.md)",
                data=informe.get("markdown") or "",
                file_name=informe.get("archivo_md") or "informe_tasacion_loompy.md",
                mime="text/markdown",
                key=f"dl_md_{idx_msg}_{informe.get('id')}",
                width="stretch",
            )


# Estado de sesión (memoria de corto plazo)
if "chat" not in st.session_state:
    st.session_state["chat"] = []
if "contexto_inmueble" not in st.session_state:
    st.session_state["contexto_inmueble"] = {}

# Barra superior discreta de memoria (corto y largo plazo) + Nuevo chat
mem_lp_resumen = consultar_precedentes_lp(limite=5)
conteo_lp = mem_lp_resumen.get("conteo") or {}
etiqueta_cp = etiqueta_inmueble_activo(st.session_state["contexto_inmueble"])

if st.session_state["chat"] or conteo_lp.get("tasaciones", 0) > 0 or conteo_lp.get("alertas", 0) > 0:
    col_bar, col_new = st.columns([5.2, 1.3], vertical_alignment="center")
    with col_bar:
        pills_bar = []
        if etiqueta_cp:
            pills_bar.append(
                f"<span class='claude-mem-pill'><span class='claude-mem-dot'></span>En memoria: {_esc(etiqueta_cp)}</span>"
            )
        pills_bar.append(
            f"<span class='claude-lp-tag'>Memoria histórica: {miles(conteo_lp.get('tasaciones', 0))} tasaciones · "
            f"{miles(conteo_lp.get('alertas', 0))} precedentes</span>"
        )
        st.markdown(f"<div class='claude-brand'>{''.join(pills_bar)}</div>", unsafe_allow_html=True)
    with col_new:
        if st.session_state["chat"]:
            if st.button("+ Nuevo chat", key="nuevo_chat", width="stretch"):
                st.session_state["chat"] = []
                st.session_state["contexto_inmueble"] = {}
                st.session_state.pop("pendiente", None)
                st.session_state.pop("generar", None)
                st.session_state.pop("fase_chat", None)
                st.rerun()
        else:
            st.empty()

# El hueco del título siempre existe, así las tarjetas no cambian de lugar al empezar el chat.
hueco_hero = st.empty()
if not st.session_state["chat"]:
    hueco_hero.markdown(
        "<div class='claude-hero'>"
        "  <h1>Buenos días.</h1>"
        "  <p>Tasá una captación en CABA con mapa animado, consultá el histórico Gold con SQL, revisá el manual o generá un informe para el propietario.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

_render_opciones()

pregunta = st.chat_input("¿Qué captación o consulta de CABA querés analizar?")
if st.session_state.get("pendiente"):
    pregunta = st.session_state.pop("pendiente")

if pregunta and st.session_state.get("fase_chat") is None:
    st.session_state["generar"] = {
        "pregunta": pregunta,
        "historial": list(st.session_state["chat"]),
    }
    st.session_state["chat"].append({"rol": "asesor", "texto": pregunta})
    st.session_state["bajar"] = len(st.session_state["chat"])
    st.session_state["fase_chat"] = "pintar"

if st.session_state["chat"]:
    for idx_msg, mensaje in enumerate(st.session_state["chat"]):
        es_usuario = mensaje["rol"] == "asesor"
        avatar = ":material/person:" if es_usuario else ":material/auto_awesome:"
        with st.chat_message("user" if es_usuario else "assistant", avatar=avatar):
            if not es_usuario:
                _render_traza_guardada(mensaje)
            texto_visible = mensaje["texto"] if es_usuario else _sin_id_fragmento(mensaje["texto"])
            st.markdown(texto_visible)
            if not es_usuario:
                _render_artefactos_mensaje(mensaje, idx_msg)
                st.markdown(
                    _footer_html(
                        mensaje.get("herramientas") or [],
                        origen=mensaje.get("origen"),
                        duracion_s=mensaje.get("duracion_s"),
                        modelo=mensaje.get("modelo"),
                        verificacion=mensaje.get("verificacion"),
                    ),
                    unsafe_allow_html=True,
                )

if st.session_state.get("bajar") and st.session_state.get("fase_chat") in {"pintar", "agente"}:
    _bajar_al_mensaje(st.session_state["bajar"])

if st.session_state.get("fase_chat") == "pintar":
    st.session_state["fase_chat"] = "agente"
    st.rerun()

generar = None
if st.session_state.get("fase_chat") == "agente":
    st.session_state["fase_chat"] = None
    st.session_state.pop("bajar", None)
    generar = st.session_state.pop("generar", None)

if generar:
    historial_previo = generar["historial"]
    pregunta = generar["pregunta"]
    with st.chat_message("assistant", avatar=":material/auto_awesome:"):
        contador = {"n": 0}
        with st.status("Analizando consulta…", expanded=True) as estado_live:
            def _en_paso(paso: dict) -> None:
                contador["n"] += 1
                titulo_live = paso.get("titulo") or "Procesando…"
                estado_live.update(label=f"Analizando · {titulo_live}", state="running", expanded=True)
                _render_paso(paso)

            salida = responder(
                pregunta,
                on_step=_en_paso,
                historial=historial_previo,
                contexto_sesion=st.session_state["contexto_inmueble"],
            )

            herramientas = salida.get("herramientas") or []
            duracion_s = salida.get("duracion_s")
            tools_txt = _resumen_herramientas(herramientas)
            tiempo_txt = f"durante {duracion_s:.1f}s" if duracion_s is not None else f"en {contador['n']} pasos"
            estado_live.update(
                label=f"Proceso del agente ({tiempo_txt} · {tools_txt})",
                state="complete",
                expanded=False,
            )

        texto = _sin_id_fragmento(salida.get("respuesta") or "")
        st.write_stream(_stream_markdown(texto))

        if salida.get("contexto_sesion"):
            st.session_state["contexto_inmueble"] = salida["contexto_sesion"]

        nuevo_mensaje = {
            "rol": "loompy",
            "texto": texto,
            "herramientas": herramientas,
            "pasos": salida.get("pasos") or [],
            "origen": salida.get("origen"),
            "modelo": salida.get("modelo"),
            "duracion_s": duracion_s,
            "mapa_spec": salida.get("mapa_spec"),
            "informe": salida.get("informe"),
            "alertas_propuestas": salida.get("alertas_propuestas") or [],
            "verificacion": salida.get("verificacion"),
        }
        st.session_state["chat"].append(nuevo_mensaje)
        _render_artefactos_mensaje(nuevo_mensaje, len(st.session_state["chat"]) - 1)
        st.markdown(
            _footer_html(
                herramientas,
                origen=salida.get("origen"),
                duracion_s=duracion_s,
                modelo=salida.get("modelo"),
                verificacion=salida.get("verificacion"),
            ),
            unsafe_allow_html=True,
        )
    st.rerun()
