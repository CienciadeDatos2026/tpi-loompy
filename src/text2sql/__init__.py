"""Paquete Text-to-SQL sobre el Gold publicado en DuckDB.

Flujo de cuatro etapas:
    1. ``schema``     — introspección dinámica del catálogo DuckDB + notas semánticas.
    2. ``engine``     — generación SQL con LLM, ciclo de autocorrección y respaldo local.
    3. ``guardrails`` — sanitización de comentarios/strings y validación solo lectura.
    4. ``executor``   — ejecución en DuckDB ``read_only`` sin acceso externo y con timeout.
"""

from src.text2sql.engine import extraer_sql, generar_sql, respaldo_por_texto, responder
from src.text2sql.eval import GOLDEN_SQL, PREGUNTAS_EVAL, evaluar, evaluar_guardrails
from src.text2sql.executor import abrir_gold, ejecutar
from src.text2sql.guardrails import limpiar_y_enmascarar, validar_sql
from src.text2sql.schema import ESQUEMA, esquema_actual
from src.text2sql.types import (
    LIMITE_FILAS_AGENTE,
    LIMITE_FILAS_SQL,
    MAX_REINTENTOS_SQL,
    TABLAS_PERMITIDAS,
    TABLAS_PROHIBIDAS,
    TIMEOUT_SQL_S,
    RespuestaSQL,
    ResultadoEval,
    ResultadoGuardrail,
)

__all__ = [
    "ESQUEMA",
    "GOLDEN_SQL",
    "LIMITE_FILAS_AGENTE",
    "LIMITE_FILAS_SQL",
    "MAX_REINTENTOS_SQL",
    "PREGUNTAS_EVAL",
    "RespuestaSQL",
    "ResultadoEval",
    "ResultadoGuardrail",
    "TABLAS_PERMITIDAS",
    "TABLAS_PROHIBIDAS",
    "TIMEOUT_SQL_S",
    "abrir_gold",
    "ejecutar",
    "esquema_actual",
    "evaluar",
    "evaluar_guardrails",
    "extraer_sql",
    "generar_sql",
    "limpiar_y_enmascarar",
    "respaldo_por_texto",
    "responder",
    "validar_sql",
]
