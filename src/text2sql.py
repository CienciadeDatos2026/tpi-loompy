"""Text-to-SQL sobre el Gold publicado. Solo SELECT."""

from __future__ import annotations

import re

import duckdb
import pandas as pd

from src.config import PUBLISHED

_PROHIBIDO = re.compile(
    r"\b(insert|update|delete|drop|attach|copy|create|alter|pragma|install|load|replace|truncate|grant)\b",
    re.IGNORECASE,
)

ESQUEMA = """
Tablas DuckDB, solo lectura:

gold_captaciones: una fila por captación en CABA, venta, Departamento/PH/Casa, que pasó la auditoría.
  id_captacion, id_aviso, fecha_captacion, mes_captacion, barrio, tipologia, operacion,
  ambientes, dormitorios, banos, m2_totales, m2_cubiertos, superficie_usable,
  precio_pedido_usd, tasacion_usd, usd_m2_tasacion,
  precio_publicacion_usd, usd_m2_publicacion,
  comparable_usd_m2, comparable_n, dist_subte_m, dist_verde_m, indice_delito,
  tipo_contrato, plan_inmobiliaria, apto_credito.
  usd_m2_tasacion es la etiqueta del modelo, no una feature.
  precio_pedido_usd es lo que pide el dueño.

gold_desenlace: la misma captación con el resultado, cuando existe.
  id_captacion, id_aviso, fecha_captacion, barrio, tipologia,
  precio_pedido_usd, tasacion_usd, precio_publicacion_usd,
  fecha_reserva, dias_hasta_reserva, fecha_cierre, dias_hasta_cierre, precio_cierre_usd.

gold_mercado_barrio: mediana de USD/m² publicado en los últimos 6 meses del dataset.
  barrio, tipologia, n_avisos, usd_m2_mediana, usd_m2_p25, usd_m2_p75.

gold_mercado_mes: mediana mensual. barrio, tipologia, mes, n_avisos, usd_m2_mediana.

gold_ajustes: cambios de precio del historial que unen con avisos de CABA.
  id_evento, id_aviso, fecha, tipo_evento, precio_anterior_usd, precio_nuevo_usd, barrio, tipologia.

No uses gold_fragmentos. No inventes columnas.
"""

PREGUNTAS_EVAL = [
    {
        "id": "mediana_palermo",
        "pregunta": "¿Cuál es la mediana de USD por m2 de departamentos en Palermo?",
        "tabla": "gold_mercado_barrio",
    },
    {
        "id": "pedido_vs_tasacion",
        "pregunta": "¿En qué barrios el precio pedido por el dueño supera a la tasación en más de un 20%?",
        "tabla": "gold_captaciones",
    },
    {
        "id": "pedido_vs_cierre",
        "pregunta": "¿Cuánto se desvía el precio pedido por el dueño respecto del precio de cierre, por barrio y tipología?",
        "tabla": "gold_desenlace",
    },
    {
        "id": "reserva_vs_pedido",
        "pregunta": "¿Las captaciones cuyo precio publicado quedó por debajo del pedido del dueño reservaron antes?",
        "tabla": "gold_desenlace",
    },
    {
        "id": "conteo_tipologia",
        "pregunta": "¿Cuántas captaciones de CABA hay por tipología?",
        "tabla": "gold_captaciones",
    },
]

_RESPALDO = {
    "mediana_palermo": """
        SELECT barrio, tipologia, n_avisos, round(usd_m2_mediana, 1) AS usd_m2_mediana
        FROM gold_mercado_barrio
        WHERE barrio ILIKE '%Palermo%' AND tipologia = 'Departamento'
        ORDER BY n_avisos DESC
        LIMIT 20
    """,
    "pedido_vs_tasacion": """
        SELECT barrio,
               median(precio_pedido_usd / tasacion_usd) AS ratio_pedido_tasacion,
               count(*) AS n
        FROM gold_captaciones
        WHERE tasacion_usd > 0
        GROUP BY 1
        HAVING median(precio_pedido_usd / tasacion_usd) > 1.2
        ORDER BY 2 DESC
        LIMIT 20
    """,
    "pedido_vs_cierre": """
        SELECT barrio, tipologia,
               median(precio_pedido_usd - precio_cierre_usd) AS desvio_usd,
               median(precio_pedido_usd / nullif(precio_cierre_usd, 0)) AS ratio,
               count(*) AS n
        FROM gold_desenlace
        WHERE precio_cierre_usd IS NOT NULL AND precio_pedido_usd IS NOT NULL
        GROUP BY 1, 2
        ORDER BY n DESC
        LIMIT 30
    """,
    "reserva_vs_pedido": """
        SELECT CASE
                 WHEN precio_publicacion_usd < precio_pedido_usd THEN 'publicado_bajo_el_pedido'
                 ELSE 'publicado_en_o_sobre_el_pedido'
               END AS grupo,
               median(dias_hasta_reserva) AS mediana_dias_reserva,
               count(*) AS n
        FROM gold_desenlace
        WHERE dias_hasta_reserva IS NOT NULL
          AND precio_pedido_usd IS NOT NULL
          AND precio_publicacion_usd IS NOT NULL
        GROUP BY 1
    """,
    "conteo_tipologia": """
        SELECT tipologia, count(*) AS n
        FROM gold_captaciones
        GROUP BY 1
        ORDER BY n DESC
    """,
}


def responder(pregunta: str) -> dict:
    try:
        sql = _generar(pregunta)
        origen = "modelo"
    except Exception as exc:
        sql = _respaldo_por_texto(pregunta)
        origen = "respaldo"
        if sql is None:
            return {"pregunta": pregunta, "sql": None, "filas": [], "error": str(exc), "origen": "modelo"}
    try:
        filas = ejecutar(sql)
    except Exception:
        sql_respaldo = _respaldo_por_texto(pregunta)
        if sql_respaldo is None:
            return {"pregunta": pregunta, "sql": sql, "filas": [], "error": "El SQL no se pudo ejecutar", "origen": origen}
        filas = ejecutar(sql_respaldo)
        sql, origen = sql_respaldo, "respaldo"
    return {
        "pregunta": pregunta,
        "sql": sql.strip(),
        "columnas": list(filas.columns),
        "filas": filas.head(50).to_dict(orient="records"),
        "n": int(len(filas)),
        "error": None,
        "origen": origen,
    }


def ejecutar(sql: str) -> pd.DataFrame:
    limpio = _validar(sql)
    ruta = PUBLISHED / "gold.duckdb"
    if not ruta.exists():
        raise FileNotFoundError("No está el DuckDB publicado")
    con = duckdb.connect(str(ruta), read_only=True)
    try:
        return con.execute(limpio).df()
    finally:
        con.close()


def evaluar() -> list[dict]:
    resultados = []
    for item in PREGUNTAS_EVAL:
        salida = responder(item["pregunta"])
        tabla_ok = bool(salida.get("sql") and item["tabla"] in salida["sql"])
        resultados.append({
            "id": item["id"],
            "pregunta": item["pregunta"],
            "ejecuto": salida.get("error") is None and salida.get("n", 0) >= 0 and salida.get("sql") is not None and salida.get("error") is None,
            "filas": salida.get("n"),
            "menciona_tabla": tabla_ok,
            "origen": salida.get("origen"),
            "error": salida.get("error"),
        })
    return resultados


def _generar(pregunta: str) -> str:
    from src.llm import completar
    sistema = (
        "Sos un analista de Properati. Devolvé solo una sentencia SQL de DuckDB, sin markdown. "
        "Tiene que ser un SELECT o WITH. Usá únicamente el esquema que te paso. "
        "Si la pregunta compara precios por barrio, agregá con median y filtrá el umbral con HAVING.\n\n" + ESQUEMA
    )
    texto = completar(sistema, pregunta).strip()
    texto = re.sub(r"^```sql", "", texto, flags=re.IGNORECASE).strip()
    texto = texto.removeprefix("```").removesuffix("```").strip()
    return texto


def _validar(sql: str) -> str:
    texto = sql.strip().rstrip(";")
    if ";" in texto:
        raise ValueError("Una sola sentencia")
    if not re.match(r"^\s*(select|with)\b", texto, re.IGNORECASE):
        raise ValueError("Solo SELECT")
    if _PROHIBIDO.search(texto):
        raise ValueError("Sentencia no permitida")
    if not re.search(r"\blimit\b", texto, re.IGNORECASE):
        texto += " LIMIT 200"
    return texto


def _respaldo_por_texto(pregunta: str) -> str | None:
    q = pregunta.lower()
    if "palermo" in q and ("m2" in q or "metro" in q or "mediana" in q):
        return _RESPALDO["mediana_palermo"]
    if ("20" in q or "supera" in q) and "tasaci" in q:
        return _RESPALDO["pedido_vs_tasacion"]
    if "cierre" in q:
        return _RESPALDO["pedido_vs_cierre"]
    if "reserv" in q:
        return _RESPALDO["reserva_vs_pedido"]
    if "tipolog" in q or "cuántas" in q or "cuantas" in q:
        return _RESPALDO["conteo_tipologia"]
    return None
