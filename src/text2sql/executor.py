"""Conexión de solo lectura y ejecución segura sobre el Gold publicado en DuckDB."""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import duckdb
import pandas as pd

from src.config import PUBLISHED
from src.text2sql.guardrails import validar_sql
from src.text2sql.types import TIMEOUT_SQL_S

logger = logging.getLogger(__name__)


def ruta_gold_duckdb(ruta_db: Path | None = None) -> Path:
    """Resuelve la ruta al archivo gold.duckdb publicado."""
    return ruta_db if ruta_db is not None else (PUBLISHED / "gold.duckdb")


@contextmanager
def abrir_gold(ruta_db: Path | None = None) -> Iterator[duckdb.DuckDBPyConnection]:
    """Abre DuckDB en modo solo lectura y sin acceso externo a archivos/red."""
    ruta = ruta_gold_duckdb(ruta_db)
    if not ruta.exists():
        raise FileNotFoundError(f"No está el DuckDB publicado en {ruta}")

    con = duckdb.connect(str(ruta), read_only=True)
    try:
        con.execute("SET enable_external_access = false")
        yield con
    finally:
        con.close()


def ejecutar(
    sql: str,
    *,
    timeout_s: float = TIMEOUT_SQL_S,
    ruta_db: Path | None = None,
) -> pd.DataFrame:
    """Valida el SQL y lo ejecuta en DuckDB con sandbox y timeout."""
    sql_seguro = validar_sql(sql)

    with abrir_gold(ruta_db) as con:
        interrumpido = threading.Event()

        def _interrumpir() -> None:
            interrumpido.set()
            try:
                con.interrupt()
            except Exception:
                pass

        temporizador = (
            threading.Timer(timeout_s, _interrumpir)
            if timeout_s and timeout_s > 0
            else None
        )
        try:
            if temporizador is not None:
                temporizador.start()
            return con.execute(sql_seguro).df()
        except Exception as exc:
            if interrumpido.is_set():
                logger.warning("Consulta SQL interrumpida por timeout (%gs)", timeout_s)
                raise TimeoutError(
                    f"La consulta excedió el tiempo máximo de {timeout_s:g}s"
                ) from exc
            raise
        finally:
            if temporizador is not None:
                temporizador.cancel()
