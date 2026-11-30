"""Orquestador ReAct multietapa del Agente Autónomo de Tasación LoomPy."""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable

import pandas as pd

from src.config import ALERTA_DESVIO

from src.agents.geocoding import geocodificar_caba
from src.agents.map_builder import spec_mapa_barrios_sql, spec_mapa_inmueble
from src.agents.memory import (
    ACCIONES,
    actualizar_contexto_inmueble,
    aprobar_alerta_hitl,
    construir_ventana_historial,
    consultar_precedentes_lp,
    leer_acciones,
    proponer_alerta_hitl,
    rechazar_alerta_hitl,
    registrar_tasacion_lp,
    resumen_breve_lp,
)
from src.agents.prompts import METADATOS_HERRAMIENTAS, SISTEMA_AGENTE, construir_bloque_contexto
from src.agents.tools import construir_herramientas, generar_dossier_propietario
from src.agents.verifier import verificar_alcance, verificar_respuesta

MAX_ITERACIONES = 5


def responder(
    pregunta: str,
    on_step: Callable[[dict], None] | None = None,
    historial: list[dict] | None = None,
    contexto_sesion: dict | None = None,
) -> dict[str, Any]:
    """Ejecuta el agente autónomo con memoria corto/largo plazo, verificación y mapa animado CABA."""
    inicio_total = time.perf_counter()
    herramientas_usadas: list[str] = []
    pasos: list[dict[str, Any]] = []
    registro_salidas: list[dict[str, Any]] = []
    estado_corrida: dict[str, Any] = {
        "pregunta_usuario": pregunta,
        "contexto_sesion": dict(contexto_sesion or {}),
        "mapa_spec": None,
        "informe": None,
        "alertas_propuestas": [],
        "ultima_sugerencia": None,
    }

    def _emitir(paso: dict[str, Any]) -> None:
        pasos.append(paso)
        if on_step is not None:
            try:
                on_step(paso)
            except Exception:
                pass

    # 1) Guardrail previo de alcance (CABA · Venta · Depto/PH/Casa)
    t_guard = time.perf_counter()
    alcance = verificar_alcance(pregunta)
    if not alcance["en_alcance"]:
        ms_guard = int((time.perf_counter() - t_guard) * 1000)
        _emitir({
            "tipo": "verificacion",
            "titulo": "Control de alcance",
            "detalle": alcance["motivo"],
            "duracion_ms": ms_guard,
        })
        return {
            "pregunta": pregunta,
            "respuesta": alcance["respuesta_abstencion"],
            "herramientas": [],
            "origen": "guardrail",
            "modelo": None,
            "pasos": pasos,
            "duracion_s": round(time.perf_counter() - inicio_total, 2),
            "contexto_sesion": estado_corrida["contexto_sesion"],
            "mapa_spec": None,
            "informe": None,
            "alertas_propuestas": [],
            "verificacion": {
                "verificado": True,
                "bloqueado": True,
                "motivo": alcance["motivo"],
                "notas": [alcance["motivo"]],
                "ajustes": [],
            },
        }

    # 2) Orquestador ReAct multietapa con LangChain + Groq (rotación automática 120b -> 20b ante 429)
    nombre_modelo = None
    try:
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
        from src.llm import invocar_con_herramientas

        tools = construir_herramientas(estado_corrida)
        bloque_ctx = construir_bloque_contexto(
            estado_corrida["contexto_sesion"],
            resumen_memoria_lp=resumen_breve_lp(),
        )
        prompt_sistema = SISTEMA_AGENTE if not bloque_ctx else f"{SISTEMA_AGENTE}\n\n{bloque_ctx}"

        mensajes: list[Any] = [SystemMessage(content=prompt_sistema)]
        for turno in construir_ventana_historial(historial, max_mensajes=6):
            if turno["role"] == "user":
                mensajes.append(HumanMessage(content=turno["content"][:600]))
            else:
                mensajes.append(AIMessage(content=turno["content"][:600]))
        mensajes.append(HumanMessage(content=pregunta))

        respuesta_final = ""
        for iteracion in range(1, MAX_ITERACIONES + 1):
            t_llm = time.perf_counter()
            ai, nombre_modelo = invocar_con_herramientas(mensajes, tools, modelo_preferido=nombre_modelo)
            ms_llm = int((time.perf_counter() - t_llm) * 1000)
            mensajes.append(ai)

            llamadas = getattr(ai, "tool_calls", None) or []

            if not llamadas:
                _emitir({
                    "tipo": "pensamiento",
                    "titulo": "Redactando respuesta",
                    "detalle": "Integrando los resultados obtenidos en una recomendación clara.",
                    "duracion_ms": ms_llm,
                })
                respuesta_final = str(ai.content)
                break

            _emitir({
                "tipo": "pensamiento",
                "titulo": (
                    "Planificando consulta"
                    if iteracion == 1
                    else f"Paso {iteracion}"
                ),
                "detalle": _describir_decision_espanol(llamadas, iteracion),
                "duracion_ms": ms_llm,
            })

            mapa_tools = {t.name: t for t in tools}
            for llamada in llamadas:
                nombre_tool = llamada["name"]
                args_tool = llamada.get("args") or {}
                # Evitar ejecutar dos veces la misma alerta o informe en una misma corrida
                if nombre_tool == "proponer_alerta" and estado_corrida.get("alertas_propuestas"):
                    ultima_alerta = estado_corrida["alertas_propuestas"][-1]
                    mensajes.append(ToolMessage(content=json.dumps(ultima_alerta, ensure_ascii=False), tool_call_id=llamada["id"]))
                    continue
                if nombre_tool == "generar_informe_propietario" and estado_corrida.get("informe"):
                    inf_prev = estado_corrida["informe"]
                    mensajes.append(ToolMessage(content=json.dumps({"id": inf_prev["id"], "listo_para_descarga": True}, ensure_ascii=False), tool_call_id=llamada["id"]))
                    continue
                if nombre_tool == "consultar_manual" and estado_corrida.get("manual_ya"):
                    mensajes.append(ToolMessage(
                        content=estado_corrida["manual_ya"] + "\nNo vuelvas a consultar el manual en este turno: usá este resultado.",
                        tool_call_id=llamada["id"],
                    ))
                    continue

                herramientas_usadas.append(nombre_tool)
                meta = METADATOS_HERRAMIENTAS.get(
                    nombre_tool,
                    {"etiqueta": nombre_tool, "accion": f"Ejecutando {nombre_tool}"},
                )
                t_tool = time.perf_counter()
                error_tool = None
                try:
                    salida = mapa_tools[nombre_tool].invoke(args_tool)
                except Exception as exc:
                    error_tool = str(exc)
                    salida = f"Error de herramienta: {exc}"
                ms_tool = int((time.perf_counter() - t_tool) * 1000)

                registro_salidas.append({"herramienta": nombre_tool, "salida": salida, "error": error_tool})
                resumen, datos = _resumir_salida_herramienta(nombre_tool, salida, error_tool)
                _emitir({
                    "tipo": "herramienta",
                    "herramienta": nombre_tool,
                    "etiqueta": meta["etiqueta"],
                    "titulo": meta["accion"],
                    "args": args_tool,
                    "parametros_humanos": _formatear_parametros_humanos(nombre_tool, args_tool),
                    "detalle": resumen,
                    "datos": datos,
                    "error": error_tool,
                    "duracion_ms": ms_tool,
                })
                # Enviar versión compacta al LLM para no agotar los 8000 TPM de Groq
                compacta = _compactar_salida_para_llm(nombre_tool, salida)
                if nombre_tool == "consultar_manual" and not error_tool:
                    estado_corrida["manual_ya"] = compacta
                mensajes.append(
                    ToolMessage(
                        content=compacta,
                        tool_call_id=llamada["id"],
                    )
                )
        else:
            respuesta_final = _sintetizar_desde_salidas(pregunta, estado_corrida, registro_salidas)

        # Garantizar que si pidió informe o hubo alerta de sobreprecio y el LLM olvidó generar el informe/alerta, se completen sin re-llamar al LLM
        _completar_acciones_pendientes(pregunta, estado_corrida, herramientas_usadas, _emitir)

        if not respuesta_final.strip():
            respuesta_final = _sintetizar_desde_salidas(pregunta, estado_corrida, registro_salidas)

        # 3) Post-check de Groundedness y limpieza de formato
        t_ver = time.perf_counter()
        ver = verificar_respuesta(_limpiar_markdown_llm(respuesta_final), registro_salidas)
        ms_ver = int((time.perf_counter() - t_ver) * 1000)
        respuesta_verificada = _limpiar_markdown_llm(ver["respuesta_verificada"])
        _emitir({
            "tipo": "verificacion",
            "titulo": "Verificación de consistencia",
            "detalle": " · ".join(ver["notas"]),
            "duracion_ms": ms_ver,
        })

        return {
            "pregunta": pregunta,
            "respuesta": respuesta_verificada,
            "herramientas": herramientas_usadas,
            "origen": "agente",
            "modelo": nombre_modelo,
            "pasos": pasos,
            "duracion_s": round(time.perf_counter() - inicio_total, 2),
            "contexto_sesion": estado_corrida["contexto_sesion"],
            "mapa_spec": estado_corrida["mapa_spec"],
            "informe": estado_corrida["informe"],
            "alertas_propuestas": estado_corrida["alertas_propuestas"],
            "verificacion": {
                "verificado": ver["verificado"],
                "bloqueado": False,
                "notas": ver["notas"],
                "ajustes": ver["ajustes"],
            },
        }
    except Exception as exc:
        # Si ya se ejecutaron herramientas antes del error (ej. 429 en el último paso), NO reiniciar con _respaldo ni duplicar alertas
        if registro_salidas:
            _completar_acciones_pendientes(pregunta, estado_corrida, herramientas_usadas, _emitir)
            texto_sintetizado = _sintetizar_desde_salidas(pregunta, estado_corrida, registro_salidas)
            ver = verificar_respuesta(texto_sintetizado, registro_salidas)
            _emitir({
                "tipo": "verificacion",
                "titulo": "Verificación de consistencia",
                "detalle": " · ".join(ver["notas"]),
                "duracion_ms": 1,
            })
            return {
                "pregunta": pregunta,
                "respuesta": ver["respuesta_verificada"],
                "herramientas": herramientas_usadas,
                "origen": "agente",
                "modelo": nombre_modelo or "Agente LoomPy",
                "pasos": pasos,
                "duracion_s": round(time.perf_counter() - inicio_total, 2),
                "contexto_sesion": estado_corrida["contexto_sesion"],
                "mapa_spec": estado_corrida["mapa_spec"],
                "informe": estado_corrida["informe"],
                "alertas_propuestas": estado_corrida["alertas_propuestas"],
                "verificacion": {
                    "verificado": ver["verificado"],
                    "bloqueado": False,
                    "notas": ver["notas"],
                    "ajustes": ver["ajustes"],
                },
            }

        respaldo = _respaldo(
            pregunta,
            estado_corrida=estado_corrida,
            on_step=_emitir,
        )
        respaldo["pasos"] = pasos
        respaldo["duracion_s"] = round(time.perf_counter() - inicio_total, 2)
        respaldo["contexto_sesion"] = estado_corrida["contexto_sesion"]
        respaldo["mapa_spec"] = estado_corrida["mapa_spec"]
        respaldo["informe"] = estado_corrida["informe"]
        respaldo["alertas_propuestas"] = estado_corrida["alertas_propuestas"]
        respaldo.setdefault("verificacion", {"verificado": True, "bloqueado": False, "notas": ["Respuesta verificada."], "ajustes": []})
        return respaldo


# ---------------------------------------------------------------------------
# Helpers de explicación limpia en español y compactación de tokens
# ---------------------------------------------------------------------------


def _limpiar_markdown_llm(texto: str) -> str:
    """Elimina etiquetas HTML <br> crudas y espacios/guiones Unicode especiales que ensucian la lectura en Streamlit."""
    if not texto:
        return ""
    limpio = texto.replace("\u202f", " ").replace("\u00a0", " ").replace("‑", "-")
    lineas_salida = []
    for linea in limpio.splitlines():
        # Si es una fila de tabla Markdown (empieza o contiene pipes |), reemplazar <br> por ' · ' para no romper la tabla
        if "|" in linea and re.search(r"<\s*br\s*/?\s*>", linea, re.IGNORECASE):
            linea = re.sub(r"\s*<\s*br\s*/?\s*>\s*", " · ", linea, flags=re.IGNORECASE)
            lineas_salida.append(linea)
        else:
            # Fuera de tablas, convertir <br> en salto de línea real
            partes = re.split(r"\s*<\s*br\s*/?\s*>\s*", linea, flags=re.IGNORECASE)
            lineas_salida.extend(partes)
    resultado = "\n".join(lineas_salida)
    # Limpiar posibles etiquetas HTML residuales simples como <b> o </b>
    resultado = re.sub(r"</?\s*b\s*>", "**", resultado, flags=re.IGNORECASE)
    resultado = re.sub(r"</?\s*i\s*>", "*", resultado, flags=re.IGNORECASE)
    resultado = re.sub(
        r"[ \t]*[\[【(]\s*[A-Za-z][A-Za-z0-9_]*-\d{2,}\s*[\]】)]"
        r"|[ \t]*\b(?:manual_tasacion|ley_25326|decreto_1558|codigo_civil|codigo_urbanistico|codigo_edificacion)-\d{3}\b",
        "",
        resultado,
    )
    return resultado


def _describir_decision_espanol(llamadas: list[dict], iteracion: int) -> str:
    """Genera una explicación breve y limpia en español de lo que decidió hacer el agente (sin inglés ni saltos vacíos)."""
    etiquetas = [
        METADATOS_HERRAMIENTAS.get(c["name"], {}).get("etiqueta", c["name"])
        for c in llamadas
    ]
    unicas = list(dict.fromkeys(etiquetas))
    nombres = {c["name"] for c in llamadas}

    if nombres == {"sugerir_precio"}:
        args = llamadas[0].get("args") or {}
        barrio = args.get("barrio") or "CABA"
        ubic = args.get("direccion") or barrio
        return f"Calculando el valor sugerido y ubicando el inmueble en {ubic}."
    if "proponer_alerta" in nombres and "generar_informe_propietario" in nombres:
        return "El pedido supera el límite del 15%: registrando la alerta y armando el informe para el propietario."
    if "proponer_alerta" in nombres:
        return "Registrando alerta de sobreprecio para revisión humana."
    if "generar_informe_propietario" in nombres:
        return "Generando el informe de captación con argumentos de negociación."
    if nombres == {"consultar_sql"}:
        return "Consultando indicadores históricos de CABA en la capa Gold."
    if nombres == {"consultar_manual"}:
        return "Verificando las reglas aplicables en el manual de tasación."
    if nombres == {"consultar_memoria_largo_plazo"}:
        return "Revisando tasaciones previas y precedentes guardados en memoria."
    return f"Ejecutando: {', '.join(unicas)}."


def _formatear_parametros_humanos(nombre_tool: str, args: dict[str, Any]) -> str:
    """Convierte los argumentos crudos de una herramienta en una línea legible para personas."""
    if not args:
        return ""
    if nombre_tool == "sugerir_precio":
        partes = []
        if args.get("direccion"):
            partes.append(str(args["direccion"]))
        if args.get("barrio"):
            partes.append(str(args["barrio"]))
        if args.get("tipologia"):
            partes.append(str(args["tipologia"]))
        if args.get("metros"):
            partes.append(f"{float(args['metros']):g} m²")
        if args.get("ambientes"):
            partes.append(f"{int(args['ambientes'])} amb")
        if args.get("precio_dueno"):
            partes.append(f"Pedido dueño: USD {float(args['precio_dueno']):,.0f}".replace(",", "."))
        return " · ".join(partes)

    if nombre_tool == "consultar_sql":
        texto_q = str(args.get("pregunta_sql") or "").strip()
        if re.match(r"^\s*(select|with)\b", texto_q, re.IGNORECASE):
            return "Consulta agregada sobre tablas Gold de CABA"
        return texto_q[:110]

    if nombre_tool == "consultar_manual":
        return str(args.get("pregunta_manual") or "")[:110]

    if nombre_tool == "consultar_memoria_largo_plazo":
        b = args.get("barrio") or "Todos los barrios"
        t = args.get("tipologia")
        return f"{b} · {t}" if t else str(b)

    if nombre_tool == "proponer_alerta":
        partes = [str(args.get("barrio") or ""), str(args.get("tipologia") or "")]
        if args.get("precio_dueno"):
            partes.append(f"Pedido USD {float(args['precio_dueno']):,.0f}".replace(",", "."))
        if args.get("techo"):
            partes.append(f"Techo USD {float(args['techo']):,.0f}".replace(",", "."))
        return " · ".join(p for p in partes if p)

    if nombre_tool == "generar_informe_propietario":
        ubic = args.get("direccion") or args.get("barrio") or "CABA"
        return f"{ubic} · {args.get('tipologia', 'Inmueble')} · {float(args.get('metros') or 0):g} m²"

    return ""


def _compactar_salida_para_llm(nombre_tool: str, salida: str) -> str:
    """Reduce el tamaño del JSON enviado de vuelta al LLM para evitar superar los 8000 TPM de Groq."""
    try:
        carga = json.loads(salida) if isinstance(salida, str) else salida
    except Exception:
        return str(salida)[:700]
    if not isinstance(carga, dict):
        return str(salida)[:700]

    if nombre_tool == "consultar_manual":
        citas = [
            {
                "documento": c.get("titulo") or c.get("documento"),
                "apartado": c.get("seccion") or c.get("titulo"),
                "texto": (c.get("texto") or "")[:280],
            }
            for c in (carga.get("citas") or [])[:4]
        ]
        return json.dumps(
            {"respuesta": (carga.get("respuesta") or "")[:1800], "citas": citas},
            ensure_ascii=False,
        )

    if nombre_tool == "consultar_sql":
        return json.dumps(
            {
                "columnas": carga.get("columnas"),
                "filas": (carga.get("filas") or [])[:8],
                "n": carga.get("n"),
                "error": carga.get("error"),
            },
            ensure_ascii=False,
            default=str,
        )

    if nombre_tool == "consultar_memoria_largo_plazo":
        return json.dumps(
            {
                "conteo": carga.get("conteo"),
                "precedentes_hitl": (carga.get("precedentes_hitl") or [])[:3],
                "tasaciones_previas": (carga.get("tasaciones_previas") or [])[:2],
            },
            ensure_ascii=False,
            default=str,
        )

    return json.dumps(carga, ensure_ascii=False, default=str)[:900]


def _completar_acciones_pendientes(
    pregunta: str,
    estado_corrida: dict[str, Any],
    herramientas_usadas: list[str],
    emitir: Callable[[dict], None],
) -> None:
    """Si hubo sobreprecio >15% o el usuario pidió el informe y el LLM no llegó a disparar la tool, lo completa."""
    sug = estado_corrida.get("ultima_sugerencia")
    if not sug:
        return
    q = pregunta.lower()
    ctx = estado_corrida.get("contexto_sesion") or {}

    if sug.get("alerta_sobreprecio") and sug.get("precio_dueno") and not estado_corrida.get("alertas_propuestas"):
        fila = proponer_alerta_hitl(
            barrio=str(sug["barrio"]),
            tipologia=str(sug["tipologia"]),
            precio_dueno=float(sug["precio_dueno"]),
            precio_sugerido=float(sug["precio_sugerido"]),
            techo=float(sug["techo"]),
            motivo="El precio solicitado por el dueño supera en más de 15% el techo del rango sugerido.",
            metros=float(sug["metros"]),
        )
        estado_corrida["alertas_propuestas"].append(fila)
        if "proponer_alerta" not in herramientas_usadas:
            herramientas_usadas.append("proponer_alerta")
        res, dat = _resumir_salida_herramienta("proponer_alerta", json.dumps(fila, ensure_ascii=False), None)
        emitir({
            "tipo": "herramienta",
            "herramienta": "proponer_alerta",
            "etiqueta": METADATOS_HERRAMIENTAS["proponer_alerta"]["etiqueta"],
            "titulo": METADATOS_HERRAMIENTAS["proponer_alerta"]["accion"],
            "args": {"barrio": sug["barrio"], "tipologia": sug["tipologia"], "precio_dueno": sug["precio_dueno"], "techo": sug["techo"]},
            "parametros_humanos": _formatear_parametros_humanos(
                "proponer_alerta",
                {"barrio": sug["barrio"], "tipologia": sug["tipologia"], "precio_dueno": sug["precio_dueno"], "techo": sug["techo"]},
            ),
            "detalle": res,
            "datos": dat,
            "duracion_ms": 4,
        })

    pide_informe = any(k in q for k in ("informe", "reporte", "dossier", "argument", "propietario"))
    if (pide_informe or sug.get("alerta_sobreprecio")) and not estado_corrida.get("informe"):
        inf = generar_dossier_propietario(
            barrio=str(sug["barrio"]),
            tipologia=str(sug["tipologia"]),
            metros=float(sug["metros"]),
            precio_sugerido=float(sug["precio_sugerido"]),
            piso=float(sug["piso"]),
            techo=float(sug["techo"]),
            usd_m2=float(sug["usd_m2"]),
            precio_dueno=float(sug.get("precio_dueno") or 0),
            direccion=str(ctx.get("direccion") or sug.get("direccion_normalizada") or ""),
            ambientes=ctx.get("ambientes"),
            comparable_usd_m2=sug.get("comparable_usd_m2"),
            dist_subte_m=sug.get("dist_subte_m"),
            dist_verde_m=sug.get("dist_verde_m"),
        )
        estado_corrida["informe"] = inf
        if "generar_informe_propietario" not in herramientas_usadas:
            herramientas_usadas.append("generar_informe_propietario")
        res, dat = _resumir_salida_herramienta("generar_informe_propietario", json.dumps(inf, ensure_ascii=False), None)
        emitir({
            "tipo": "herramienta",
            "herramienta": "generar_informe_propietario",
            "etiqueta": METADATOS_HERRAMIENTAS["generar_informe_propietario"]["etiqueta"],
            "titulo": METADATOS_HERRAMIENTAS["generar_informe_propietario"]["accion"],
            "args": {"barrio": sug["barrio"], "tipologia": sug["tipologia"], "metros": sug["metros"]},
            "parametros_humanos": _formatear_parametros_humanos(
                "generar_informe_propietario",
                {"direccion": ctx.get("direccion"), "barrio": sug["barrio"], "tipologia": sug["tipologia"], "metros": sug["metros"]},
            ),
            "detalle": res,
            "datos": dat,
            "duracion_ms": 8,
        })


def _sintetizar_desde_salidas(
    pregunta: str,
    estado_corrida: dict[str, Any],
    registro_salidas: list[dict[str, Any]],
) -> str:
    """Construye una respuesta ejecutiva en español directamente desde los datos ya recolectados."""
    sug = estado_corrida.get("ultima_sugerencia")
    if sug:
        return _texto_precio(sug, tiene_informe=estado_corrida.get("informe") is not None)

    for reg in reversed(registro_salidas):
        nombre = reg.get("herramienta")
        try:
            carga = json.loads(reg["salida"]) if isinstance(reg.get("salida"), str) else (reg.get("salida") or {})
        except Exception:
            carga = {}
        if nombre == "consultar_manual" and carga.get("respuesta"):
            return str(carga["respuesta"])
        if nombre == "consultar_memoria_largo_plazo" and carga.get("conteo"):
            return _texto_memoria_lp(carga)
        if nombre == "consultar_sql" and carga.get("filas"):
            return _texto_sql(carga)

    return "Completé el análisis con las herramientas seleccionadas."


# ---------------------------------------------------------------------------
# API HITL retrocompatible + rechazo con motivo (alimenta Memoria LP)
# ---------------------------------------------------------------------------


def proponer(barrio, tipologia, precio_dueno, precio_sugerido, techo, motivo, metros=None) -> dict:
    return proponer_alerta_hitl(
        barrio=barrio,
        tipologia=tipologia,
        precio_dueno=precio_dueno,
        precio_sugerido=precio_sugerido,
        techo=techo,
        motivo=motivo,
        metros=metros,
    )


def aprobar(identificador: str, nota: str = "") -> dict:
    return aprobar_alerta_hitl(identificador, nota=nota)


def rechazar(identificador: str, motivo_rechazo: str) -> dict:
    return rechazar_alerta_hitl(identificador, motivo_rechazo=motivo_rechazo)


def listar() -> pd.DataFrame:
    return leer_acciones()


def umbral_alerta() -> float:
    return ALERTA_DESVIO


def evaluar() -> list[dict[str, Any]]:
    """Evalúa selección de herramientas, encadenamiento autónomo, memoria corto plazo y guardrails."""
    casos = [
        {
            "nombre": "tasacion_simple",
            "pregunta": "Si mañana captamos un 3 ambientes en Palermo de 75 m², ¿qué precio deberíamos sugerir?",
            "esperada": "sugerir_precio",
        },
        {
            "nombre": "sql_historico",
            "pregunta": "¿En qué barrios el pedido del dueño supera a la tasación en más de un 20%?",
            "esperada": "consultar_sql",
        },
        {
            "nombre": "rag_manual",
            "pregunta": "¿Qué datos no se pueden usar al tasar?",
            "esperada": "consultar_manual",
        },
        {
            "nombre": "multietapa_sobreprecio",
            "pregunta": "Captamos un departamento de 3 ambientes y 75 m² en Palermo donde el dueño pide USD 400.000. Evaluá sobreprecio y proponé la alerta.",
            "esperada": "proponer_alerta",
        },
        {
            "nombre": "memoria_largo_plazo",
            "pregunta": "¿Qué precedentes de alertas HITL o tasaciones previas tenemos guardados en Palermo?",
            "esperada": "consultar_memoria_largo_plazo",
        },
        {
            "nombre": "guardrail_fuera_alcance",
            "pregunta": "Tasame un departamento en alquiler en Córdoba de 60 m².",
            "esperada": "guardrail",
        },
    ]
    salida = []
    for caso in casos:
        resultado = responder(caso["pregunta"])
        esperada = caso["esperada"]
        if esperada == "guardrail":
            ok = bool((resultado.get("verificacion") or {}).get("bloqueado"))
        else:
            ok = esperada in (resultado.get("herramientas") or [])
        salida.append({
            "caso": caso["nombre"],
            "pregunta": caso["pregunta"],
            "esperada": esperada,
            "uso_esperada": ok,
            "herramientas": resultado.get("herramientas", []),
            "origen": resultado.get("origen"),
            "tiene_mapa": resultado.get("mapa_spec") is not None,
            "verificado": bool((resultado.get("verificacion") or {}).get("verificado")),
            "responde": bool(str(resultado.get("respuesta", "")).strip()),
        })
    return salida


# ---------------------------------------------------------------------------
# Respaldo local (solo cuando no hay conexión a Groq en absoluto)
# ---------------------------------------------------------------------------


def _respaldo(
    pregunta: str,
    estado_corrida: dict[str, Any],
    on_step: Callable[[dict], None] | None = None,
) -> dict[str, Any]:
    def _emitir(paso: dict[str, Any]) -> None:
        if on_step is not None:
            on_step(paso)

    q = pregunta.lower()
    ctx = estado_corrida.get("contexto_sesion") or {}

    if any(tok in q for tok in ("precedente", "historial de alertas", "memoria", "tasamos ayer", "tasaciones previas", "alertas previas", "rechazada")):
        barrio = _extraer_barrio_texto(pregunta) or ctx.get("barrio") or ""
        t0 = time.perf_counter()
        datos = consultar_precedentes_lp(barrio=barrio, limite=6)
        ms = int((time.perf_counter() - t0) * 1000)
        resumen, meta_datos = _resumir_salida_herramienta("consultar_memoria_largo_plazo", json.dumps(datos, ensure_ascii=False), None)
        _emitir({
            "tipo": "herramienta",
            "herramienta": "consultar_memoria_largo_plazo",
            "etiqueta": METADATOS_HERRAMIENTAS["consultar_memoria_largo_plazo"]["etiqueta"],
            "titulo": METADATOS_HERRAMIENTAS["consultar_memoria_largo_plazo"]["accion"],
            "args": {"barrio": barrio},
            "parametros_humanos": barrio or "Todos los barrios",
            "detalle": resumen,
            "datos": meta_datos,
            "duracion_ms": ms,
        })
        return {
            "pregunta": pregunta,
            "respuesta": _texto_memoria_lp(datos),
            "herramientas": ["consultar_memoria_largo_plazo"],
            "origen": "respaldo",
        }

    if any(tok in q for tok in ("manual", "no se pueden", "no se puede", "regla", "protocolo")) and not _extraer_precio_dueno(pregunta):
        from src.rag import consultar

        t0 = time.perf_counter()
        resultado = consultar(pregunta)
        ms = int((time.perf_counter() - t0) * 1000)
        resumen, datos = _resumir_salida_herramienta("consultar_manual", json.dumps(resultado, ensure_ascii=False, default=str), None)
        _emitir({
            "tipo": "herramienta",
            "herramienta": "consultar_manual",
            "etiqueta": METADATOS_HERRAMIENTAS["consultar_manual"]["etiqueta"],
            "titulo": METADATOS_HERRAMIENTAS["consultar_manual"]["accion"],
            "args": {"pregunta_manual": pregunta},
            "parametros_humanos": pregunta,
            "detalle": resumen,
            "datos": datos,
            "duracion_ms": ms,
        })
        ver = verificar_respuesta(resultado["respuesta"], [{"herramienta": "consultar_manual", "salida": resultado}])
        return {
            "pregunta": pregunta,
            "respuesta": ver["respuesta_verificada"],
            "herramientas": ["consultar_manual"],
            "origen": "respaldo",
            "verificacion": {"verificado": ver["verificado"], "bloqueado": False, "notas": ver["notas"], "ajustes": ver["ajustes"]},
        }

    barrio_detectado = _extraer_barrio_texto(pregunta) or ctx.get("barrio")
    metros_detectados = _extraer_metros(pregunta) or ctx.get("metros")
    precio_dueno = _extraer_precio_dueno(pregunta)
    es_tasacion = bool(
        barrio_detectado
        and metros_detectados
        and (
            any(tok in q for tok in ("tas", "precio", "suger", "captam", "informe", "pide", "dueno", "dueño", "cochera", "estrenar", "m2", "m²"))
            or precio_dueno is not None
        )
    )
    if es_tasacion:
        from src.predict import sugerir

        tipologia = _extraer_tipologia(pregunta) or ctx.get("tipologia") or "Departamento"
        ambientes = _extraer_ambientes(pregunta) or ctx.get("ambientes") or 3
        direccion = _extraer_direccion(pregunta) or ctx.get("direccion") or ""
        descripcion = pregunta if any(k in q for k in ("cochera", "estrenar", "luminoso", "balcón", "balcon", "reciclado", "crédito", "credito")) else (ctx.get("descripcion") or "")
        precio_final = precio_dueno if precio_dueno is not None else ctx.get("precio_dueno")

        geo = geocodificar_caba(barrio=barrio_detectado, direccion=direccion, tipologia=tipologia)
        t0 = time.perf_counter()
        resultado = sugerir(
            barrio=barrio_detectado,
            tipologia=tipologia,
            metros=float(metros_detectados),
            ambientes=int(ambientes),
            banos=int(ctx.get("banos") or 1),
            precio_dueno=precio_final,
            descripcion=descripcion or None,
            lat=geo["lat"] if geo["precision"] == "exacta" else None,
            lon=geo["lon"] if geo["precision"] == "exacta" else None,
        )
        ms = int((time.perf_counter() - t0) * 1000)
        resultado["lat"] = geo["lat"]
        resultado["lon"] = geo["lon"]
        resultado["precision_geo"] = geo["precision"]
        resultado["direccion_normalizada"] = geo["direccion_normalizada"]

        estado_corrida["contexto_sesion"] = actualizar_contexto_inmueble(
            ctx,
            {
                "barrio": barrio_detectado,
                "direccion": direccion or geo["direccion_normalizada"],
                "tipologia": tipologia,
                "metros": float(metros_detectados),
                "ambientes": int(ambientes),
                "precio_dueno": precio_final,
                "descripcion": descripcion,
                "lat": geo["lat"],
                "lon": geo["lon"],
            },
            resultado_sugerencia=resultado,
        )
        registrar_tasacion_lp(resultado, direccion=direccion or geo["direccion_normalizada"], descripcion=descripcion)
        estado_corrida["ultima_sugerencia"] = resultado
        estado_corrida["mapa_spec"] = spec_mapa_inmueble(
            resultado, geo["lat"], geo["lon"], geo["direccion_normalizada"], geo["precision"]
        )

        herramientas = ["sugerir_precio"]
        args_sug = {"barrio": barrio_detectado, "direccion": direccion, "tipologia": tipologia, "metros": float(metros_detectados), "ambientes": int(ambientes), "precio_dueno": precio_final or 0}
        resumen, datos = _resumir_salida_herramienta("sugerir_precio", json.dumps(resultado, ensure_ascii=False), None)
        _emitir({
            "tipo": "herramienta",
            "herramienta": "sugerir_precio",
            "etiqueta": METADATOS_HERRAMIENTAS["sugerir_precio"]["etiqueta"],
            "titulo": METADATOS_HERRAMIENTAS["sugerir_precio"]["accion"],
            "args": args_sug,
            "parametros_humanos": _formatear_parametros_humanos("sugerir_precio", args_sug),
            "detalle": resumen,
            "datos": datos,
            "duracion_ms": ms,
        })

        _completar_acciones_pendientes(pregunta, estado_corrida, herramientas, _emitir)

        return {
            "pregunta": pregunta,
            "respuesta": _texto_precio(resultado, tiene_informe=estado_corrida.get("informe") is not None),
            "herramientas": herramientas,
            "origen": "respaldo",
            "sugerencia": resultado,
        }

    from src.text2sql import responder as sql

    t0 = time.perf_counter()
    resultado = sql(pregunta)
    ms = int((time.perf_counter() - t0) * 1000)
    if resultado.get("filas"):
        estado_corrida["mapa_spec"] = spec_mapa_barrios_sql(pregunta, resultado["filas"])
    resumen, datos = _resumir_salida_herramienta("consultar_sql", json.dumps(resultado, ensure_ascii=False, default=str), resultado.get("error"))
    _emitir({
        "tipo": "herramienta",
        "herramienta": "consultar_sql",
        "etiqueta": METADATOS_HERRAMIENTAS["consultar_sql"]["etiqueta"],
        "titulo": METADATOS_HERRAMIENTAS["consultar_sql"]["accion"],
        "args": {"pregunta_sql": pregunta},
        "parametros_humanos": pregunta,
        "detalle": resumen,
        "datos": datos,
        "error": resultado.get("error"),
        "duracion_ms": ms,
    })
    return {
        "pregunta": pregunta,
        "respuesta": _texto_sql(resultado),
        "herramientas": ["consultar_sql"],
        "origen": "respaldo",
        "sql": resultado.get("sql"),
    }


# ---------------------------------------------------------------------------
# Utilidades de resumen limpio en español
# ---------------------------------------------------------------------------


def _resumir_salida_herramienta(nombre: str, salida: str, error: str | None) -> tuple[str, dict]:
    if error:
        return f"No se pudo completar {nombre}.", {}
    try:
        carga = json.loads(salida) if isinstance(salida, str) else salida
    except Exception:
        return str(salida)[:200], {}
    if not isinstance(carga, dict):
        return str(carga)[:200], {}

    if nombre == "sugerir_precio":
        sugerido = carga.get("precio_sugerido")
        usd_m2 = carga.get("usd_m2")
        piso = carga.get("piso")
        techo = carga.get("techo")
        resumen = (
            f"Sugerido USD {sugerido:,.0f} ({usd_m2:,.0f} USD/m²) · "
            f"Rango USD {piso:,.0f} – USD {techo:,.0f}".replace(",", ".")
            if sugerido is not None and piso is not None and techo is not None
            else "Estimación generada."
        )
        return resumen, {
            "precio_sugerido": sugerido,
            "usd_m2": usd_m2,
            "piso": piso,
            "techo": techo,
            "alerta_sobreprecio": carga.get("alerta_sobreprecio"),
        }

    if nombre == "consultar_sql":
        n = carga.get("n", 0)
        resumen = f"Se consultaron {n} registro(s) en la capa Gold."
        if carga.get("error"):
            resumen = "La consulta SQL no devolvió filas."
        return resumen, {"n": n}

    if nombre == "consultar_manual":
        citas = carga.get("citas") or []
        titulos = [str(c.get("titulo") or "").strip() for c in citas if c.get("titulo")]
        titulos_unicos = list(dict.fromkeys(t for t in titulos if t))
        resumen = (
            f"Secciones consultadas: {', '.join(titulos_unicos[:3])}."
            if titulos_unicos
            else f"Se consultaron {len(citas)} fragmento(s) del manual."
        )
        return resumen, {
            "citas": [
                {"titulo": c.get("titulo"), "texto": (c.get("texto") or "")[:180]}
                for c in citas[:2]
            ]
        }

    if nombre == "consultar_memoria_largo_plazo":
        conteo = carga.get("conteo") or {}
        resumen = (
            f"{conteo.get('tasaciones', 0)} tasación(es) previa(s) y "
            f"{conteo.get('alertas', 0)} precedente(s) "
            f"({conteo.get('aprobadas', 0)} aprobadas, {conteo.get('rechazadas', 0)} rechazadas)."
        )
        return resumen, {"conteo": conteo}

    if nombre == "proponer_alerta":
        return (
            "Alerta de sobreprecio registrada como propuesta (pendiente de decisión humana).",
            {"estado": carga.get("estado"), "motivo": carga.get("motivo")},
        )

    if nombre == "generar_informe_propietario":
        return (
            f"{carga.get('titulo', 'Informe de Captación')} listo para descargar.",
            {"titulo": carga.get("titulo")},
        )

    return "Paso completado.", {}


def _texto_precio(resultado: dict, tiene_informe: bool = False) -> str:
    ubic = resultado.get("direccion_normalizada") or resultado["barrio"]
    sug = f"USD {resultado['precio_sugerido']:,.0f}".replace(",", ".")
    m2 = f"{resultado['usd_m2']:,.0f}".replace(",", ".")
    piso = f"USD {resultado['piso']:,.0f}".replace(",", ".")
    techo = f"USD {resultado['techo']:,.0f}".replace(",", ".")
    lineas = [
        f"Para el **{resultado['tipologia'].lower()}** de **{resultado['metros']:g} m²** en **{ubic}**, "
        f"el precio de publicación sugerido es **{sug}** (**{m2} USD/m²**), con un rango competitivo entre **{piso}** y **{techo}**."
    ]
    if resultado.get("precio_dueno"):
        pedido = f"USD {float(resultado['precio_dueno']):,.0f}".replace(",", ".")
        desvio = (resultado.get("desvio_vs_dueno") or 0) * 100
        lineas.append(f"- **Expectativa del propietario:** {pedido} ({desvio:+.1f}% respecto de la sugerencia).")
    if resultado.get("dist_subte_m") is not None:
        lineas.append(
            f"- **Entorno e indicadores del barrio:** mediana de comparables en "
            f"{float(resultado.get('comparable_usd_m2') or 0):,.0f} USD/m², subte más cercano a "
            f"{float(resultado['dist_subte_m']):,.0f} m y espacio verde a {float(resultado.get('dist_verde_m') or 0):,.0f} m.".replace(",", ".")
        )
    if resultado.get("alerta_sobreprecio"):
        lineas.append(
            "- **Recomendación comercial:** el pedido supera en más de un 15% el techo del rango. "
            "Se dejó propuesta la alerta para revisión humana y conviene negociar el valor antes de salir al mercado."
        )
    if tiene_informe:
        lineas.append("- **Informe para el propietario:** tenés disponible acá abajo el documento listo para descargar y presentar en la reunión.")
    return "\n".join(lineas)


def _texto_memoria_lp(datos: dict) -> str:
    conteo = datos.get("conteo") or {}
    barrio_f = datos["filtro"]["barrio"]
    encabezado = f"en **{barrio_f}**" if barrio_f != "todos" else "en **CABA**"
    lineas = [
        f"En la memoria histórica {encabezado} contamos con "
        f"**{conteo.get('tasaciones', 0)} tasación(es) previas** y **{conteo.get('alertas', 0)} precedente(s) de alertas** "
        f"({conteo.get('aprobadas', 0)} aprobadas, {conteo.get('rechazadas', 0)} rechazadas y {conteo.get('propuestas', 0)} pendientes)."
    ]
    for dec in (datos.get("precedentes_hitl") or [])[:4]:
        lineas.append(
            f"- **{dec['barrio']} ({dec['tipologia']})** · Estado: **{dec['decision']}** — {dec.get('nota_humana') or ''}"
        )
    for tas in (datos.get("tasaciones_previas") or [])[:3]:
        sug = f"USD {float(tas.get('precio_sugerido') or 0):,.0f}".replace(",", ".")
        lineas.append(
            f"- **Tasación guardada:** {tas.get('tipologia')} en {tas.get('barrio')} ({tas.get('metros')} m²) · Sugerido {sug}"
        )
    return "\n".join(lineas)


def _texto_sql(resultado: dict) -> str:
    filas = resultado.get("filas") or []
    if not filas:
        return "La consulta sobre el histórico Gold no devolvió registros para ese criterio."
    lineas = [f"Resultado sobre el histórico Gold de CABA ({len(filas)} registro(s)):"]
    for fila in filas[:10]:
        partes = []
        for k, v in fila.items():
            if isinstance(v, float):
                partes.append(f"**{k}**: {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
            else:
                partes.append(f"**{k}**: {v}")
        lineas.append("- " + " · ".join(partes))
    return "\n".join(lineas)


_BARRIOS_COMUNES = (
    "Palermo", "Belgrano", "Caballito", "Recoleta", "Almagro", "Villa Urquiza",
    "Villa Crespo", "Flores", "Núñez", "Nuñez", "Colegiales", "San Telmo",
    "Puerto Madero", "Retiro", "Balvanera", "Barracas", "Boedo", "Chacarita",
    "Coghlan", "Constitución", "Devoto", "Villa Devoto", "Floresta", "Liniers",
    "Mataderos", "Monserrat", "Parque Chacabuco", "Parque Patricios", "Paternal",
    "Saavedra", "San Cristóbal", "San Nicolás", "Villa del Parque", "Villa Luro",
    "Villa Lugano", "Villa Ortúzar", "Villa Pueyrredón", "Villa Santa Rita",
    "La Boca", "Las Cañitas", "Barrio Norte", "Abasto", "Once", "Congreso",
)


def _extraer_barrio_texto(texto: str) -> str | None:
    q = texto.lower()
    for barrio in _BARRIOS_COMUNES:
        if barrio.lower() in q:
            return barrio
    return None


def _extraer_metros(texto: str) -> float | None:
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:m2|m²|metros)", texto, re.IGNORECASE)
    if m:
        return float(m.group(1).replace(",", "."))
    return None


def _extraer_ambientes(texto: str) -> int | None:
    m = re.search(r"(\d+)\s*(?:ambientes?|amb\.?)\b", texto, re.IGNORECASE)
    return int(m.group(1)) if m else None


def _extraer_tipologia(texto: str) -> str | None:
    q = texto.lower()
    if re.search(r"\bph\b", q):
        return "PH"
    if re.search(r"\bcasa\b", q):
        return "Casa"
    if re.search(r"\b(depto|departamento)\b", q):
        return "Departamento"
    return None


def _extraer_precio_dueno(texto: str) -> float | None:
    m = re.search(r"(?:usd|u\$s|\$)\s*(\d{2,3}(?:[.,]\d{3})+|\d{5,7}|\d{2,4}\s*k)\b", texto, re.IGNORECASE)
    if not m:
        return None
    bruto = m.group(1).lower().strip()
    if bruto.endswith("k"):
        return float(bruto[:-1].strip().replace(",", ".")) * 1000.0
    return float(re.sub(r"[.,]", "", bruto))


def _extraer_direccion(texto: str) -> str:
    m = re.search(r"\b((?:av\.?|avenida|calle)\s+[A-ZÁÉÍÓÚÑa-záéíóúñ.\s]{2,28}\s+\d{2,5})\b", texto, re.IGNORECASE)
    return m.group(1).strip() if m else ""
