"""Tipos, contratos y constantes compartidas del paquete Text-to-SQL."""

from __future__ import annotations

from typing import Any, Literal, TypedDict

LIMITE_FILAS_SQL = 200
LIMITE_FILAS_AGENTE = 50
TIMEOUT_SQL_S = 8.0
MAX_REINTENTOS_SQL = 2

TABLAS_PERMITIDAS: tuple[str, ...] = (
    "gold_captaciones",
    "gold_desenlace",
    "gold_mercado_barrio",
    "gold_mercado_mes",
    "gold_ajustes",
)

TABLAS_PROHIBIDAS: tuple[str, ...] = ("gold_fragmentos",)


class RespuestaSQL(TypedDict):
    pregunta: str
    sql: str | None
    columnas: list[str]
    filas: list[dict[str, Any]]
    n: int
    truncado: bool
    intentos: int
    error: str | None
    origen: Literal["modelo", "respaldo"]


class ResultadoEval(TypedDict):
    id: str
    pregunta: str
    ejecuto: bool
    filas: int | None
    menciona_tabla: bool
    coincide_referencia: bool | None
    intentos: int
    origen: str | None
    error: str | None


class ResultadoGuardrail(TypedDict):
    caso: str
    debe_pasar: bool
    paso: bool
    ok: bool
    sql_validado: str | None
    motivo: str | None
