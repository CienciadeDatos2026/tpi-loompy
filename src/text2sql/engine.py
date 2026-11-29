"""Motor principal Text-to-SQL: prompting, autocorrección, respaldo y serialización."""

from __future__ import annotations

import logging
import math
import re
from typing import Any, Callable

import pandas as pd

from src.text2sql.executor import ejecutar
from src.text2sql.schema import esquema_actual
from src.text2sql.types import LIMITE_FILAS_AGENTE, MAX_REINTENTOS_SQL, RespuestaSQL

logger = logging.getLogger(__name__)

GeneradorSQL = Callable[[str, list[tuple[str, str]]], str]
EjecutorSQL = Callable[[str], pd.DataFrame]

_INSTRUCCIONES_SISTEMA = (
    "Sos un analista de datos de Loompy experto en DuckDB. "
    "Devolvé únicamente una consulta SQL de DuckDB, sin texto explicativo ni bloques Markdown. "
    "Tiene que ser una sola sentencia SELECT o WITH. Usá únicamente las tablas y columnas del esquema. "
    "Para filtrar barrios usá ILIKE (o barrio_norm). Usá NULLIF en denominadores para evitar división por cero. "
    "Si la pregunta compara precios por barrio, agregá con median(), incluí count(*) AS n y filtrá umbrales con HAVING."
)

_EJEMPLOS_FEW_SHOT = """
Ejemplos de SQL válido en DuckDB:

Pregunta: ¿Cuál es la mediana de USD por m2 de departamentos en Palermo?
SQL:
SELECT barrio, tipologia, n_avisos, round(usd_m2_mediana, 1) AS usd_m2_mediana
FROM gold_mercado_barrio
WHERE barrio ILIKE '%Palermo%' AND tipologia = 'Departamento'
ORDER BY n_avisos DESC

Pregunta: ¿En qué barrios el precio pedido por el dueño supera a la tasación en más de un 20%?
SQL:
SELECT barrio,
       median(precio_pedido_usd / NULLIF(tasacion_usd, 0)) AS ratio_pedido_tasacion,
       count(*) AS n
FROM gold_captaciones
WHERE tasacion_usd > 0 AND precio_pedido_usd IS NOT NULL
GROUP BY barrio
HAVING median(precio_pedido_usd / NULLIF(tasacion_usd, 0)) > 1.2
ORDER BY ratio_pedido_tasacion DESC

Pregunta: ¿Cómo evolucionó mes a mes la mediana de USD/m2 de departamentos en Belgrano?
SQL:
SELECT mes, n_avisos, round(usd_m2_mediana, 1) AS usd_m2_mediana
FROM gold_mercado_mes
WHERE barrio ILIKE '%Belgrano%' AND tipologia = 'Departamento'
ORDER BY mes

Pregunta: ¿Cuántos eventos de ajuste de precio hubo por tipo de evento?
SQL:
SELECT tipo_evento, count(*) AS n
FROM gold_ajustes
GROUP BY tipo_evento
ORDER BY n DESC
""".strip()

# Consultas de respaldo offline cuando el LLM no responde o falla tras agotar reintentos.
_RESPALDO_LOCAL: dict[str, str] = {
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


def responder(
    pregunta: str,
    *,
    max_reintentos: int = MAX_REINTENTOS_SQL,
    generador: GeneradorSQL | None = None,
    ejecutor: EjecutorSQL | None = None,
) -> RespuestaSQL:
    """Traduce una pregunta en español a SQL, la ejecuta con self-repair y serializa el resultado."""
    fn_generar = generador or generar_sql
    fn_ejecutar = ejecutor or ejecutar

    errores_previos: list[tuple[str, str]] = []
    ultimo_sql: str | None = None
    ultimo_error: str | None = None
    intentos = 0

    for intento in range(1, max(0, max_reintentos) + 2):
        intentos = intento
        try:
            sql = fn_generar(pregunta, errores_previos)
            ultimo_sql = sql
        except Exception as exc:
            ultimo_error = str(exc)
            logger.warning("Falló la generación SQL con el LLM: %s", ultimo_error)
            break

        try:
            filas = fn_ejecutar(sql)
            return _armar_respuesta(pregunta, sql, filas, origen="modelo", intentos=intentos)
        except Exception as exc:
            ultimo_error = str(exc)
            errores_previos.append((sql, ultimo_error))
            logger.info("Intento %d fallido (%s); solicitando autocorrección.", intento, ultimo_error)

    sql_respaldo = respaldo_por_texto(pregunta)
    if sql_respaldo is not None:
        try:
            filas = fn_ejecutar(sql_respaldo)
            logger.info("Consulta resuelta mediante respaldo local.")
            return _armar_respuesta(pregunta, sql_respaldo, filas, origen="respaldo", intentos=intentos)
        except Exception as exc:
            ultimo_error = str(exc)

    return {
        "pregunta": pregunta,
        "sql": ultimo_sql.strip() if ultimo_sql else None,
        "columnas": [],
        "filas": [],
        "n": 0,
        "truncado": False,
        "intentos": intentos,
        "error": ultimo_error or "El SQL no se pudo ejecutar",
        "origen": "modelo",
    }


def generar_sql(pregunta: str, errores_previos: list[tuple[str, str]] | None = None) -> str:
    """Construye el prompt con esquema dinámico + few-shot y llama al LLM."""
    from src.llm import completar

    sistema = f"{_INSTRUCCIONES_SISTEMA}\n\n{esquema_actual()}\n\n{_EJEMPLOS_FEW_SHOT}"
    usuario = _construir_prompt_usuario(pregunta, errores_previos or [])
    texto = completar(sistema, usuario).strip()
    return extraer_sql(texto)


def extraer_sql(texto: str) -> str:
    """Extrae la sentencia SQL limpia aunque el modelo incluya fences Markdown."""
    bloque = re.search(r"```(?:sql)?\s*(.*?)```", texto, flags=re.IGNORECASE | re.DOTALL)
    if bloque:
        return bloque.group(1).strip()
    limpio = re.sub(r"^```sql", "", texto, flags=re.IGNORECASE).strip()
    return limpio.removeprefix("```").removesuffix("```").strip()


def respaldo_por_texto(pregunta: str) -> str | None:
    """Selecciona una consulta SQL prefijada cuando coincide con preguntas conocidas."""
    q = pregunta.lower()
    if "palermo" in q and ("mensual" in q or "mes" in q or "evoluci" in q):
        return _RESPALDO_LOCAL["evolucion_mensual_palermo"]
    if "palermo" in q and ("m2" in q or "metro" in q or "mediana" in q):
        return _RESPALDO_LOCAL["mediana_palermo"]
    if ("20" in q or "supera" in q) and "tasaci" in q:
        return _RESPALDO_LOCAL["pedido_vs_tasacion"]
    if "cierre" in q:
        return _RESPALDO_LOCAL["pedido_vs_cierre"]
    if "reserv" in q:
        return _RESPALDO_LOCAL["reserva_vs_pedido"]
    if "ajuste" in q or "evento" in q:
        return _RESPALDO_LOCAL["ajustes_por_tipo"]
    if "tipolog" in q or "cuántas" in q or "cuantas" in q:
        return _RESPALDO_LOCAL["conteo_tipologia"]
    return None


def _construir_prompt_usuario(pregunta: str, errores_previos: list[tuple[str, str]]) -> str:
    if not errores_previos:
        return pregunta

    historial = "\n\n".join(
        f"Intento {i} fallido:\nSQL:\n{sql_err}\nError de DuckDB/validación:\n{msg_err}"
        for i, (sql_err, msg_err) in enumerate(errores_previos, start=1)
    )
    return (
        f"Pregunta original: {pregunta}\n\n"
        f"{historial}\n\n"
        "Corregí el SQL para resolver el error usando exclusivamente las tablas y columnas del esquema. "
        "Devolvé solo la sentencia SQL corregida."
    )


def _armar_respuesta(
    pregunta: str,
    sql: str,
    filas: pd.DataFrame,
    *,
    origen: str,
    intentos: int,
) -> RespuestaSQL:
    total = int(len(filas))
    return {
        "pregunta": pregunta,
        "sql": sql.strip(),
        "columnas": list(filas.columns),
        "filas": _serializar_filas(filas.head(LIMITE_FILAS_AGENTE)),
        "n": total,
        "truncado": total > LIMITE_FILAS_AGENTE,
        "intentos": intentos,
        "error": None,
        "origen": origen,  # type: ignore[typeddict-item]
    }


def _serializar_filas(df: pd.DataFrame) -> list[dict[str, Any]]:
    limpios: list[dict[str, Any]] = []
    for fila in df.to_dict(orient="records"):
        limpios.append({clave: _normalizar_valor(valor) for clave, valor in fila.items()})
    return limpios


def _normalizar_valor(valor: Any) -> Any:
    if isinstance(valor, float):
        return None if (math.isnan(valor) or math.isinf(valor)) else round(valor, 4)
    if not isinstance(valor, (list, dict, tuple, set)) and _es_nulo(valor):
        return None
    return valor


def _es_nulo(valor: Any) -> bool:
    try:
        res = pd.isna(valor)
        return bool(res) if isinstance(res, bool) else False
    except Exception:
        return False
