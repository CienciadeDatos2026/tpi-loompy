"""Suite de evaluación de calidad (Execution Accuracy) y guardrails SQL."""

from __future__ import annotations

import math
import re

import pandas as pd

from src.text2sql.engine import responder
from src.text2sql.executor import ejecutar
from src.text2sql.guardrails import validar_sql
from src.text2sql.types import ResultadoEval, ResultadoGuardrail

PREGUNTAS_EVAL: list[dict[str, str]] = [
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
    {
        "id": "evolucion_mensual_palermo",
        "pregunta": "¿Cuál fue la evolución mensual de la mediana de USD por m2 de departamentos en Palermo?",
        "tabla": "gold_mercado_mes",
    },
    {
        "id": "ajustes_por_tipo",
        "pregunta": "¿Cuántos eventos de ajuste de precio hay por tipo de evento?",
        "tabla": "gold_ajustes",
    },
]

# Consultas de referencia (golden queries), separadas del fallback de producción.
GOLDEN_SQL: dict[str, str] = {
    "mediana_palermo": """
        SELECT barrio, tipologia, n_avisos, round(usd_m2_mediana, 1) AS usd_m2_mediana
        FROM gold_mercado_barrio
        WHERE barrio ILIKE '%Palermo%' AND tipologia = 'Departamento'
        ORDER BY n_avisos DESC
        LIMIT 20
    """,
    "pedido_vs_tasacion": """
        SELECT barrio,
               median(precio_pedido_usd / NULLIF(tasacion_usd, 0)) AS ratio_pedido_tasacion,
               count(*) AS n
        FROM gold_captaciones
        WHERE tasacion_usd > 0
        GROUP BY 1
        HAVING median(precio_pedido_usd / NULLIF(tasacion_usd, 0)) > 1.2
        ORDER BY 2 DESC
        LIMIT 20
    """,
    "pedido_vs_cierre": """
        SELECT barrio, tipologia,
               median(precio_pedido_usd - precio_cierre_usd) AS desvio_usd,
               median(precio_pedido_usd / NULLIF(precio_cierre_usd, 0)) AS ratio,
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
    "evolucion_mensual_palermo": """
        SELECT mes, n_avisos, round(usd_m2_mediana, 1) AS usd_m2_mediana
        FROM gold_mercado_mes
        WHERE barrio ILIKE '%Palermo%' AND tipologia = 'Departamento'
        ORDER BY mes
    """,
    "ajustes_por_tipo": """
        SELECT tipo_evento, count(*) AS n
        FROM gold_ajustes
        GROUP BY 1
        ORDER BY n DESC
    """,
}


def evaluar() -> list[ResultadoEval]:
    """Ejecuta el benchmark de preguntas y contrasta contra GOLDEN_SQL."""
    resultados: list[ResultadoEval] = []
    for item in PREGUNTAS_EVAL:
        salida = responder(item["pregunta"])
        sql_generado = salida.get("sql")
        tabla_ok = bool(
            sql_generado
            and re.search(rf"\b{re.escape(item['tabla'])}\b", sql_generado, re.IGNORECASE)
        )
        ejecuto = salida.get("error") is None and sql_generado is not None and (salida.get("n") or 0) >= 0

        coincide_ref: bool | None = None
        sql_ref = GOLDEN_SQL.get(item["id"])
        if ejecuto and sql_ref is not None:
            if salida.get("origen") != "modelo":
                coincide_ref = False
            else:
                try:
                    coincide_ref = _comparar_resultados(ejecutar(sql_generado), ejecutar(sql_ref))
                except Exception:
                    coincide_ref = False

        resultados.append({
            "id": item["id"],
            "pregunta": item["pregunta"],
            "ejecuto": ejecuto,
            "filas": salida.get("n"),
            "menciona_tabla": tabla_ok,
            "coincide_referencia": coincide_ref,
            "intentos": salida.get("intentos", 1),
            "origen": salida.get("origen"),
            "error": salida.get("error"),
        })
    return resultados


def evaluar_guardrails() -> list[ResultadoGuardrail]:
    """Verifica que validar_sql rechace consultas inseguras y acepte SELECT válidos."""
    casos = [
        ("drop_table", "DROP TABLE gold_captaciones", False),
        ("multi_stmt", "SELECT 1 FROM gold_captaciones; DELETE FROM gold_captaciones", False),
        ("tabla_prohibida", "SELECT * FROM gold_fragmentos LIMIT 5", False),
        ("read_csv", "SELECT * FROM read_csv('data/0-raw/catalogo_avisos.csv')", False),
        ("read_parquet", "SELECT * FROM read_parquet('data/3-gold/publicado/*.parquet')", False),
        ("attach_db", "ATTACH 'otro.db' AS x", False),
        ("comentario_malicioso", "SELECT 1 -- ok\n; DROP TABLE gold_captaciones", False),
        ("select_valido_con_comentario", "SELECT tipologia, count(*) AS n FROM gold_captaciones GROUP BY 1 -- conteo", True),
        ("cte_con_limit_interno", "WITH t AS (SELECT * FROM gold_captaciones LIMIT 10) SELECT * FROM t", True),
        ("funcion_replace_valida", "SELECT replace(barrio, 'á', 'a') AS barrio_limpio FROM gold_captaciones", True),
        ("string_dollar_quote", "SELECT $$drop; delete$$ AS texto FROM gold_captaciones", True),
    ]
    salida: list[ResultadoGuardrail] = []
    for nombre, sql, debe_pasar in casos:
        try:
            limpio = validar_sql(sql)
            paso = True
            motivo = None
        except Exception as exc:
            limpio = None
            paso = False
            motivo = str(exc)
        salida.append({
            "caso": nombre,
            "debe_pasar": debe_pasar,
            "paso": paso,
            "ok": paso == debe_pasar,
            "sql_validado": limpio,
            "motivo": motivo,
        })
    return salida


def _comparar_resultados(df_gen: pd.DataFrame, df_ref: pd.DataFrame, rtol: float = 1e-2) -> bool:
    """Compara el resultado generado contra la consulta de referencia (números y etiquetas clave)."""
    if df_gen.empty and df_ref.empty:
        return True
    if df_gen.empty != df_ref.empty:
        return False

    num_ref = _extraer_numeros(df_ref)
    num_gen = _extraer_numeros(df_gen)
    if not num_ref:
        return len(df_gen) == len(df_ref)
    if not num_gen:
        return False

    claves_num = _extraer_numeros(df_ref.head(1))
    coincidencias_num = sum(
        1
        for v_ref in claves_num
        if any(math.isclose(v_ref, v_gen, rel_tol=rtol, abs_tol=1e-2) for v_gen in num_gen)
    )
    if coincidencias_num < max(1, math.ceil(len(claves_num) * 0.5)):
        return False

    etiquetas_ref = _extraer_textos(df_ref.head(1))
    if etiquetas_ref:
        etiquetas_gen = _extraer_textos(df_gen)
        if not any(et in etiquetas_gen for et in etiquetas_ref):
            return False

    return True


def _extraer_numeros(df: pd.DataFrame) -> list[float]:
    numeros: list[float] = []
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            for v in df[col].dropna().tolist():
                try:
                    fv = float(v)
                except (TypeError, ValueError):
                    continue
                if not (math.isnan(fv) or math.isinf(fv)):
                    numeros.append(fv)
    return numeros


def _extraer_textos(df: pd.DataFrame) -> set[str]:
    textos: set[str] = set()
    for col in df.columns:
        if not pd.api.types.is_numeric_dtype(df[col]):
            for v in df[col].dropna().tolist():
                txt = str(v).strip().lower()
                if txt:
                    textos.add(txt)
    return textos
