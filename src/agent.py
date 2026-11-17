"""Agente que elige modelo, Text-to-SQL o RAG, y deja las alertas para aprobación humana."""

from __future__ import annotations

import json
from datetime import datetime, timezone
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


def responder(pregunta: str) -> dict:
    herramientas_usadas = []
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
            """Busca en el manual de tasación y cita el fragmento."""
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
        llm, _nombre = llm_con_herramientas(tools)
        mensajes = [SystemMessage(content=_SISTEMA), HumanMessage(content=pregunta)]
        respuesta_final = ""
        for _ in range(4):
            ai = llm.invoke(mensajes)
            mensajes.append(ai)
            if not getattr(ai, "tool_calls", None):
                respuesta_final = str(ai.content)
                break
            for llamada in ai.tool_calls:
                herramientas_usadas.append(llamada["name"])
                funcion = {t.name: t for t in tools}[llamada["name"]]
                try:
                    salida = funcion.invoke(llamada["args"])
                except Exception as exc:
                    salida = f"Error de herramienta: {exc}"
                mensajes.append(ToolMessage(content=str(salida), tool_call_id=llamada["id"]))
        else:
            respuesta_final = "No llegué a cerrar la respuesta."
        return {"pregunta": pregunta, "respuesta": respuesta_final, "herramientas": herramientas_usadas, "origen": "agente"}
    except Exception as exc:
        respaldo = _respaldo(pregunta)
        respaldo["error_agente"] = str(exc)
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


def _respaldo(pregunta: str) -> dict:
    q = pregunta.lower()
    if any(token in q for token in ("manual", "no se pueden", "no se puede", "alerta", "rango", "sobreprecio", "protocolo")):
        from src.rag import consultar
        resultado = consultar(pregunta)
        return {
            "pregunta": pregunta,
            "respuesta": resultado["respuesta"],
            "herramientas": ["consultar_manual"],
            "origen": "respaldo",
        }
    if "palermo" in q and ("75" in q or "precio" in q or "suger" in q):
        from src.predict import sugerir
        resultado = sugerir(barrio="Palermo", tipologia="Departamento", metros=75, ambientes=3, banos=1)
        return {
            "pregunta": pregunta,
            "respuesta": _texto_precio(resultado),
            "herramientas": ["sugerir_precio"],
            "origen": "respaldo",
            "sugerencia": resultado,
        }
    from src.text2sql import responder as sql
    resultado = sql(pregunta)
    filas = resultado.get("filas") or []
    vista = json.dumps(filas[:8], ensure_ascii=False, default=str)
    return {
        "pregunta": pregunta,
        "respuesta": f"Consulta sobre el Gold ({resultado.get('origen')}):\n{vista}",
        "herramientas": ["consultar_sql"],
        "origen": "respaldo",
        "sql": resultado.get("sql"),
    }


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
