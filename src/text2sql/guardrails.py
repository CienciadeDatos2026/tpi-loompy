"""Validación y sanitización SQL de solo lectura para DuckDB."""

from __future__ import annotations

import re

from src.text2sql.types import LIMITE_FILAS_SQL, TABLAS_PROHIBIDAS

# Palabras reservadas de escritura, administración o lectura externa.
# Nota: no bloqueamos REPLACE() porque es una función escalar válida de DuckDB;
# CREATE OR REPLACE / INSERT OR REPLACE quedan bloqueados por create/insert.
_PROHIBIDO = re.compile(
    r"\b("
    r"insert|update|delete|drop|attach|detach|copy|create|alter|pragma|install|load|"
    r"truncate|grant|revoke|export|import|call|set|reset|use|checkpoint|"
    r"vacuum|explain|describe|summarize|"
    r"read_parquet|read_csv|read_csv_auto|read_json|read_json_auto|read_ndjson|"
    r"read_xlsx|read_text|read_blob|parquet_scan|csv_scan|sqlite_scan|sqlite_attach|"
    r"glob|duckdb_secrets|duckdb_settings|pragma_database_list"
    r")\b",
    re.IGNORECASE,
)

_TABLA_PROHIBIDA_RE = re.compile(
    r"\b(" + "|".join(re.escape(t) for t in TABLAS_PROHIBIDAS) + r")\b",
    re.IGNORECASE,
)

# Tokenizer simple: distingue strings, identificadores entrecomillados y comentarios.
_TOKENS_SQL = re.compile(
    r"(?P<string_simple>'(?:''|[^'])*')"
    r"|(?P<string_dollar>\$\$[\s\S]*?\$\$)"
    r"|(?P<ident_doble>\"(?:\"\"|[^\"])*\")"
    r"|(?P<comentario_linea>--[^\n]*)"
    r"|(?P<comentario_bloque>/\*[\s\S]*?\*/)",
)


def limpiar_y_enmascarar(sql: str) -> tuple[str, str]:
    """Remueve comentarios SQL y devuelve dos versiones:

    1. ``sql_sin_comentarios``: lista para ejecutar.
    2. ``sql_enmascarado``: con literales de texto reemplazados por ``''``,
       para inspeccionar palabras clave sin falsos positivos dentro de strings.
    """
    sin_comentarios: list[str] = []
    enmascarado: list[str] = []
    cursor = 0

    for match in _TOKENS_SQL.finditer(sql):
        inicio, fin = match.span()
        fragmento_previo = sql[cursor:inicio]
        sin_comentarios.append(fragmento_previo)
        enmascarado.append(fragmento_previo)

        tipo = match.lastgroup
        valor = match.group(0)

        if tipo in ("comentario_linea", "comentario_bloque"):
            sin_comentarios.append(" ")
            enmascarado.append(" ")
        elif tipo in ("string_simple", "string_dollar"):
            sin_comentarios.append(valor)
            enmascarado.append("''")
        else:
            sin_comentarios.append(valor)
            enmascarado.append(valor)

        cursor = fin

    cola = sql[cursor:]
    sin_comentarios.append(cola)
    enmascarado.append(cola)

    return "".join(sin_comentarios).strip(), "".join(enmascarado).strip()


def validar_sql(sql: str, limite: int = LIMITE_FILAS_SQL) -> str:
    """Valida que el SQL sea una única consulta SELECT/WITH segura y aplica LIMIT exterior."""
    if not sql or not sql.strip():
        raise ValueError("Consulta SQL vacía")

    sin_comentarios, enmascarado = limpiar_y_enmascarar(sql)
    texto = sin_comentarios.rstrip().rstrip(";").strip()
    enmascarado_limpio = enmascarado.rstrip().rstrip(";").strip()

    if not texto:
        raise ValueError("Consulta SQL vacía")
    if ";" in enmascarado_limpio:
        raise ValueError("Una sola sentencia")
    if not re.match(r"^\s*(select|with)\b", enmascarado_limpio, re.IGNORECASE):
        raise ValueError("Solo SELECT")

    prohibida = _PROHIBIDO.search(enmascarado_limpio)
    if prohibida:
        raise ValueError(f"Sentencia o función no permitida: {prohibida.group(0)}")

    tabla_prohibida = _TABLA_PROHIBIDA_RE.search(enmascarado_limpio)
    if tabla_prohibida:
        raise ValueError(f"Tabla no permitida: {tabla_prohibida.group(0)}")

    return f"SELECT * FROM ({texto}) AS _q LIMIT {int(limite)}"
