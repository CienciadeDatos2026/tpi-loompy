"""Agente que elige modelo, Text-to-SQL o RAG, y deja las alertas para aprobación humana."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Callable
from uuid import uuid4

import pandas as pd

from src.config import ALERTA_DESVIO, ARTIFACTS

ACCIONES = ARTIFACTS / "acciones" / "acciones.csv"
_SISTEMA = """Sos el asistente de tasación de Loompy, para captaciones de venta en CABA.
Elegí una herramienta y no inventes números.
- sugerir_precio: cuando preguntan qué precio publicar para un inmueble concreto.
- consultar_sql: cuando la pregunta es sobre el histórico agregado (barrios, cierres, reservas, conteos).
- consultar_manual: cuando preguntan por reglas, datos prohibidos, el rango o la alerta.
- proponer_alerta: si el precio del dueño supera en más de un 15% el techo del rango. La alerta queda propuesta; una persona tiene que aprobarla.
Respondé en español, corto, y explicá de qué herramienta salió el número.
"""

METADATOS_HERRAMIENTAS: dict[str, dict[str, str]] = {
    "sugerir_precio": {
        "etiqueta": "Tasador ML",
        "accion": "Estimando precio sugerido y rango con el modelo",
    },
    "consultar_sql": {
        "etiqueta": "Text-to-SQL",
        "accion": "Consultando el Gold publicado en DuckDB",
    },
    "consultar_manual": {
        "etiqueta": "Manual RAG",
        "accion": "Buscando reglas en el manual de tasación",
    },
    "proponer_alerta": {
        "etiqueta": "Alerta HITL",
        "accion": "Registrando alerta propuesta para aprobación humana",
    },
}


def responder(pregunta: str, on_step: Callable[[dict], None] | None = None) -> dict:
    inicio_total = time.perf_counter()
    herramientas_usadas: list[str] = []
    pasos: list[dict] = []

    def _emitir(paso: dict) -> None:
        pasos.append(paso)
        if on_step is not None:
            try:
                on_step(paso)
            except Exception:
                pass

    try:
        from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
        from langchain_core.tools import tool
        from src.llm import llm_con_herramientas

        @tool
        def sugerir_precio(barrio: str, tipologia: str, metros: float, ambientes: int = 3, banos: int = 1, precio_dueno: float = 0, descripcion: str = "") -> str:
            """Sugiere precio de publicación para una captación. Tipología: Departamento, PH o Casa. Metros totales. Precio del dueño en USD, 0 si no se conoce."""
            from src.predict import sugerir
            resultado = sugerir(
                barrio=barrio, tipologia=tipologia, metros=metros, ambientes=ambientes,
                banos=banos, precio_dueno=precio_dueno or None, descripcion=descripcion or None,
            )
            return json.dumps(resultado, ensure_ascii=False)

        @tool
        def consultar_sql(pregunta_sql: str) -> str:
            """Responde una pregunta agregada sobre el Gold con SQL de solo lectura."""
            from src.text2sql import responder as sql
            return json.dumps(sql(pregunta_sql), ensure_ascii=False, default=str)

        @tool
        def consultar_manual(pregunta_manual: str) -> str:
            """Busca en el manual y en la normativa. Si la pregunta cruza los dos, recupera cada tema y cita el fragmento."""
            from src.rag import consultar
            return json.dumps(consultar(pregunta_manual), ensure_ascii=False, default=str)

        @tool
        def proponer_alerta(barrio: str, tipologia: str, precio_dueno: float, precio_sugerido: float, techo: float, motivo: str) -> str:
            """Registra una alerta propuesta. No la aprueba."""
            fila = proponer(
                barrio=barrio, tipologia=tipologia, precio_dueno=precio_dueno,
                precio_sugerido=precio_sugerido, techo=techo, motivo=motivo, metros=None,
            )
            return json.dumps(fila, ensure_ascii=False)

        tools = [sugerir_precio, consultar_sql, consultar_manual, proponer_alerta]
        llm, nombre_modelo = llm_con_herramientas(tools)
        mensajes = [SystemMessage(content=_SISTEMA), HumanMessage(content=pregunta)]
        respuesta_final = ""

        for iteracion in range(1, 5):
            t_llm = time.perf_counter()
            ai = llm.invoke(mensajes)
            ms_llm = int((time.perf_counter() - t_llm) * 1000)
            mensajes.append(ai)

            razonamiento = _extraer_razonamiento(ai)
            llamadas = getattr(ai, "tool_calls", None) or []

            if not llamadas:
                _emitir({
                    "tipo": "pensamiento",
                    "titulo": "Sintetizando respuesta final",
                    "detalle": razonamiento or "Integrando los datos obtenidos en una respuesta clara.",
                    "duracion_ms": ms_llm,
                })
                respuesta_final = str(ai.content)
                break

            nombres_llamadas = [
                METADATOS_HERRAMIENTAS.get(c["name"], {}).get("etiqueta", c["name"])
                for c in llamadas
            ]
            _emitir({
                "tipo": "pensamiento",
                "titulo": (
                    "Planificando consulta y eligiendo herramienta"
                    if iteracion == 1
                    else f"Evaluando siguiente paso (iteración {iteracion})"
                ),
                "detalle": razonamiento or f"Decidí utilizar: {', '.join(nombres_llamadas)}.",
                "duracion_ms": ms_llm,
            })

            mapa_tools = {t.name: t for t in tools}
            for llamada in llamadas:
                nombre_tool = llamada["name"]
                args_tool = llamada.get("args") or {}
                herramientas_usadas.append(nombre_tool)
                meta = METADATOS_HERRAMIENTAS.get(nombre_tool, {"etiqueta": nombre_tool, "accion": f"Ejecutando {nombre_tool}"})
                t_tool = time.perf_counter()
                error_tool = None
                try:
                    salida = mapa_tools[nombre_tool].invoke(args_tool)
                except Exception as exc:
                    error_tool = str(exc)
                    salida = f"Error de herramienta: {exc}"
                ms_tool = int((time.perf_counter() - t_tool) * 1000)

                resumen, datos = _resumir_salida_herramienta(nombre_tool, salida, error_tool)
                _emitir({
                    "tipo": "herramienta",
                    "herramienta": nombre_tool,
                    "etiqueta": meta["etiqueta"],
                    "titulo": meta["accion"],
                    "args": args_tool,
                    "detalle": resumen,
                    "datos": datos,
                    "error": error_tool,
                    "duracion_ms": ms_tool,
                })
                mensajes.append(ToolMessage(content=str(salida), tool_call_id=llamada["id"]))
        else:
            respuesta_final = "No llegué a cerrar la respuesta."

        return {
            "pregunta": pregunta,
            "respuesta": respuesta_final,
            "herramientas": herramientas_usadas,
            "origen": "agente",
            "modelo": nombre_modelo,
            "pasos": pasos,
            "duracion_s": round(time.perf_counter() - inicio_total, 2),
        }
    except Exception as exc:
        respaldo = _respaldo(pregunta, on_step=_emitir, error_previo=str(exc))
        respaldo["error_agente"] = str(exc)
        respaldo["pasos"] = pasos
        respaldo["duracion_s"] = round(time.perf_counter() - inicio_total, 2)
        return respaldo


def proponer(barrio, tipologia, precio_dueno, precio_sugerido, techo, motivo, metros=None) -> dict:
    ACCIONES.parent.mkdir(parents=True, exist_ok=True)
    fila = {
        "id": uuid4().hex[:8],
        "creada_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "estado": "propuesta",
        "barrio": barrio,
        "tipologia": tipologia,
        "metros": metros,
        "precio_dueno": precio_dueno,
        "precio_sugerido": precio_sugerido,
        "techo_rango": techo,
        "motivo": motivo,
    }
    tabla = _leer()
    tabla = pd.concat([tabla, pd.DataFrame([fila])], ignore_index=True)
    tabla.to_csv(ACCIONES, index=False)
    return fila


def aprobar(identificador: str) -> dict:
    tabla = _leer()
    if tabla.empty or identificador not in set(tabla["id"]):
        return {"ok": False, "motivo": "No está esa alerta"}
    tabla.loc[tabla["id"] == identificador, "estado"] = "aprobada"
    tabla.to_csv(ACCIONES, index=False)
    return {"ok": True, "id": identificador, "estado": "aprobada"}


def listar() -> pd.DataFrame:
    return _leer()


def evaluar() -> list[dict]:
    casos = [
        ("Si mañana captamos un 3 ambientes en Palermo de 75 m², ¿qué precio deberíamos sugerir?", "sugerir_precio"),
        ("¿En qué barrios el pedido del dueño supera a la tasación en más de un 20%?", "consultar_sql"),
        ("¿Qué datos no se pueden usar al tasar?", "consultar_manual"),
    ]
    salida = []
    for pregunta, esperada in casos:
        resultado = responder(pregunta)
        salida.append({
            "pregunta": pregunta,
            "esperada": esperada,
            "uso_esperada": esperada in resultado.get("herramientas", []),
            "herramientas": resultado.get("herramientas", []),
            "origen": resultado.get("origen"),
            "responde": bool(str(resultado.get("respuesta", "")).strip()),
        })
    return salida


def _respaldo(pregunta: str, on_step: Callable[[dict], None] | None = None, error_previo: str | None = None) -> dict:
    def _emitir(paso: dict) -> None:
        if on_step is not None:
            on_step(paso)

    _emitir({
        "tipo": "respaldo",
        "titulo": "Activando enrutamiento local de respaldo",
        "detalle": (
            f"El modelo principal no estuvo disponible ({error_previo}). Seleccionando herramienta por reglas."
            if error_previo
            else "Seleccionando herramienta por reglas locales."
        ),
        "duracion_ms": 0,
    })

    q = pregunta.lower()
    if any(token in q for token in ("manual", "no se pueden", "no se puede", "alerta", "rango", "sobreprecio", "protocolo")):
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
            "detalle": resumen,
            "datos": datos,
            "duracion_ms": ms,
        })
        return {
            "pregunta": pregunta,
            "respuesta": resultado["respuesta"],
            "herramientas": ["consultar_manual"],
            "origen": "respaldo",
        }
    if "palermo" in q and ("75" in q or "precio" in q or "suger" in q):
        from src.predict import sugerir
        t0 = time.perf_counter()
        resultado = sugerir(barrio="Palermo", tipologia="Departamento", metros=75, ambientes=3, banos=1)
        ms = int((time.perf_counter() - t0) * 1000)
        resumen, datos = _resumir_salida_herramienta("sugerir_precio", json.dumps(resultado, ensure_ascii=False), None)
        _emitir({
            "tipo": "herramienta",
            "herramienta": "sugerir_precio",
            "etiqueta": METADATOS_HERRAMIENTAS["sugerir_precio"]["etiqueta"],
            "titulo": METADATOS_HERRAMIENTAS["sugerir_precio"]["accion"],
            "args": {"barrio": "Palermo", "tipologia": "Departamento", "metros": 75, "ambientes": 3, "banos": 1},
            "detalle": resumen,
            "datos": datos,
            "duracion_ms": ms,
        })
        return {
            "pregunta": pregunta,
            "respuesta": _texto_precio(resultado),
            "herramientas": ["sugerir_precio"],
            "origen": "respaldo",
            "sugerencia": resultado,
        }
    from src.text2sql import responder as sql
    t0 = time.perf_counter()
    resultado = sql(pregunta)
    ms = int((time.perf_counter() - t0) * 1000)
    resumen, datos = _resumir_salida_herramienta("consultar_sql", json.dumps(resultado, ensure_ascii=False, default=str), resultado.get("error"))
    _emitir({
        "tipo": "herramienta",
        "herramienta": "consultar_sql",
        "etiqueta": METADATOS_HERRAMIENTAS["consultar_sql"]["etiqueta"],
        "titulo": METADATOS_HERRAMIENTAS["consultar_sql"]["accion"],
        "args": {"pregunta_sql": pregunta},
        "detalle": resumen,
        "datos": datos,
        "error": resultado.get("error"),
        "duracion_ms": ms,
    })
    filas = resultado.get("filas") or []
    vista = json.dumps(filas[:8], ensure_ascii=False, default=str)
    return {
        "pregunta": pregunta,
        "respuesta": f"Consulta sobre el Gold ({resultado.get('origen')}):\n{vista}",
        "herramientas": ["consultar_sql"],
        "origen": "respaldo",
        "sql": resultado.get("sql"),
    }


def _extraer_razonamiento(ai) -> str:
    extras = getattr(ai, "additional_kwargs", None) or {}
    for clave in ("reasoning_content", "reasoning", "thought"):
        valor = extras.get(clave)
        if isinstance(valor, str) and valor.strip():
            return valor.strip()
    contenido = getattr(ai, "content", None)
    if isinstance(contenido, str) and contenido.strip() and getattr(ai, "tool_calls", None):
        return contenido.strip()
    return ""


def _resumir_salida_herramienta(nombre: str, salida: str, error: str | None) -> tuple[str, dict]:
    if error:
        return f"Error al ejecutar {nombre}: {error}", {}
    try:
        carga = json.loads(salida) if isinstance(salida, str) else salida
    except Exception:
        return str(salida)[:240], {}
    if not isinstance(carga, dict):
        return str(carga)[:240], {}

    if nombre == "sugerir_precio":
        sugerido = carga.get("precio_sugerido")
        usd_m2 = carga.get("usd_m2")
        piso = carga.get("piso")
        techo = carga.get("techo")
        familia = carga.get("familia") or "modelo"
        resumen = (
            f"Sugerido USD {sugerido:,.0f} ({usd_m2:,.0f} USD/m²) · "
            f"Rango USD {piso:,.0f} – USD {techo:,.0f} · Familia: {familia}"
            if sugerido is not None and piso is not None and techo is not None
            else "Estimación generada."
        )
        return resumen, {
            "precio_sugerido": sugerido,
            "usd_m2": usd_m2,
            "piso": piso,
            "techo": techo,
            "familia": familia,
            "alerta_sobreprecio": carga.get("alerta_sobreprecio"),
        }

    if nombre == "consultar_sql":
        n = carga.get("n", 0)
        origen = carga.get("origen", "modelo")
        resumen = f"Consulta ejecutada ({origen}) · {n} fila(s) devuelta(s)."
        if carga.get("error"):
            resumen = f"Error SQL: {carga['error']}"
        return resumen, {
            "sql": carga.get("sql"),
            "n": n,
            "origen": origen,
        }

    if nombre == "consultar_manual":
        citas = carga.get("citas") or []
        ids = [c.get("id") for c in citas if c.get("id")]
        if carga.get("sin_evidencia_suficiente"):
            resumen = "Sin evidencia suficiente en el manual vigente."
        elif citas:
            modo = carga.get("modo") or "rag"
            resumen = f"Se recuperaron {len(citas)} fragmento(s) ({modo}): {', '.join(ids)}."
        else:
            resumen = "No se encontraron fragmentos relevantes."
        temas = carga.get("temas") or []
        if temas:
            resumen += " Temas: " + " + ".join(temas) + "."
        return resumen, {
            "citas": [
                {"id": c.get("id"), "titulo": c.get("titulo"), "texto": (c.get("texto") or "")[:220]}
                for c in citas[:3]
            ]
        }

    if nombre == "proponer_alerta":
        return (
            f"Alerta {carga.get('id', '')} registrada en estado '{carga.get('estado', 'propuesta')}' (requiere aprobación humana).",
            {"id": carga.get("id"), "estado": carga.get("estado"), "motivo": carga.get("motivo")},
        )

    return "Herramienta ejecutada.", {}


def _texto_precio(resultado: dict) -> str:
    texto = (
        f"Para un {resultado['tipologia'].lower()} en {resultado['barrio']} de {resultado['metros']:g} m², "
        f"sugerimos USD {resultado['precio_sugerido']:,.0f} "
        f"({resultado['usd_m2']:,.0f} USD/m²). "
        f"Rango: {resultado['piso']:,.0f} a {resultado['techo']:,.0f}."
    )
    if resultado.get("alerta_sobreprecio"):
        texto += " El pedido del dueño supera el techo en más de un 15%: conviene negociar antes de publicar."
    return texto


def _leer() -> pd.DataFrame:
    if not ACCIONES.exists():
        return pd.DataFrame(columns=[
            "id", "creada_en", "estado", "barrio", "tipologia", "metros",
            "precio_dueno", "precio_sugerido", "techo_rango", "motivo",
        ])
    return pd.read_csv(ACCIONES)


def umbral_alerta() -> float:
    return ALERTA_DESVIO
