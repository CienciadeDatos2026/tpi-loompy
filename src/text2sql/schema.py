"""Introspección dinámica del esquema Gold en DuckDB y notas semánticas."""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

import duckdb
import pandas as pd

from src.text2sql.executor import abrir_gold, ruta_gold_duckdb
from src.text2sql.types import TABLAS_PERMITIDAS

logger = logging.getLogger(__name__)

_NOTAS_TABLAS: dict[str, str] = {
    "gold_captaciones": (
        "Una fila por captación en CABA, venta, Departamento/PH/Casa, que pasó la auditoría. "
        "usd_m2_tasacion es la etiqueta del modelo (no una feature); precio_pedido_usd es lo que pide el dueño."
    ),
    "gold_desenlace": (
        "La misma captación con su resultado comercial (reserva y/o cierre), cuando existe. "
        "Filtrar IS NOT NULL en columnas de reserva o cierre según la pregunta."
    ),
    "gold_mercado_barrio": (
        "Mediana y cuartiles (p25, p75) de USD/m² publicado por barrio y tipología en los últimos 6 meses."
    ),
    "gold_mercado_mes": (
        "Evolución mensual de la mediana de USD/m² publicado y cantidad de avisos por barrio y tipología."
    ),
    "gold_ajustes": (
        "Eventos de cambio de precio del historial que unen con avisos de CABA "
        "(incluye precio_anterior_usd, precio_nuevo_usd, tipo_evento, origen y moneda)."
    ),
}

_COLUMNAS_CATEGORICAS: dict[str, tuple[str, ...]] = {
    "gold_captaciones": ("tipologia", "operacion", "tipo_contrato"),
    "gold_ajustes": ("tipo_evento", "origen", "moneda"),
}

# Esquema estático de respaldo si todavía no se publicó gold.duckdb.
ESQUEMA = """
Tablas DuckDB, solo lectura:

gold_captaciones: una fila por captación en CABA, venta, Departamento/PH/Casa, que pasó la auditoría.
  id_captacion, id_aviso, fecha_captacion, mes_captacion, barrio, barrio_norm, tipologia, operacion,
  ambientes, dormitorios, banos, m2_totales, m2_cubiertos, superficie_usable, ratio_cubierta,
  precio_pedido_usd, tasacion_usd, usd_m2_tasacion,
  precio_publicacion_usd, usd_m2_publicacion,
  comparable_usd_m2, comparable_n, dist_subte_m, dist_verde_m, indice_delito,
  lat, lon, titulo, descripcion, id_inmobiliaria,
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
  id_evento, id_aviso, fecha, tipo_evento, precio_anterior_usd, precio_nuevo_usd,
  origen, moneda, barrio, tipologia.

No uses gold_fragmentos. No inventes columnas.
"""


def esquema_actual(ruta_db: Path | None = None) -> str:
    """Devuelve el esquema real de gold.duckdb cacheado por fecha de modificación."""
    ruta = ruta_gold_duckdb(ruta_db)
    if not ruta.exists():
        return ESQUEMA

    try:
        mtime_ns = ruta.stat().st_mtime_ns
    except OSError:
        return ESQUEMA

    return _construir_esquema_cacheado(str(ruta), mtime_ns)


@lru_cache(maxsize=2)
def _construir_esquema_cacheado(ruta_str: str, _mtime_ns: int) -> str:
    try:
        with abrir_gold(Path(ruta_str)) as con:
            cols_df = _leer_columnas(con)
            if cols_df.empty:
                return ESQUEMA
            return _formatear_esquema(con, cols_df)
    except Exception as exc:
        logger.warning("No se pudo inspeccionar el esquema de DuckDB (%s); usando ESQUEMA estático.", exc)
        return ESQUEMA


def _leer_columnas(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    placeholders = ", ".join("?" for _ in TABLAS_PERMITIDAS)
    return con.execute(
        f"""
        SELECT table_name, column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'main'
          AND table_name IN ({placeholders})
        ORDER BY table_name, ordinal_position
        """,
        list(TABLAS_PERMITIDAS),
    ).df()


def _leer_valores_categoricos(
    con: duckdb.DuckDBPyConnection,
    tabla: str,
    columna: str,
    limite: int = 12,
) -> list[str]:
    filas = con.execute(
        f'SELECT DISTINCT "{columna}" FROM "{tabla}" '
        f'WHERE "{columna}" IS NOT NULL ORDER BY 1 LIMIT {int(limite)}'
    ).fetchall()
    return [str(r[0]) for r in filas]


def _leer_barrios_frecuentes(con: duckdb.DuckDBPyConnection, limite: int = 12) -> list[str]:
    filas = con.execute(
        f"""
        SELECT barrio
        FROM gold_mercado_barrio
        WHERE barrio IS NOT NULL
        GROUP BY barrio
        ORDER BY sum(n_avisos) DESC
        LIMIT {int(limite)}
        """
    ).fetchall()
    return [str(r[0]) for r in filas]


def _formatear_esquema(con: duckdb.DuckDBPyConnection, cols_df: pd.DataFrame) -> str:
    lineas = ["Tablas DuckDB disponibles (solo lectura):"]
    tablas_presentes = set(cols_df["table_name"])

    for tabla in TABLAS_PERMITIDAS:
        if tabla not in tablas_presentes:
            continue
        sub = cols_df[cols_df["table_name"] == tabla]
        nota = _NOTAS_TABLAS.get(tabla, "")
        cols_txt = ", ".join(
            f"{row.column_name} ({row.data_type})" for row in sub.itertuples(index=False)
        )

        lineas.append(f"\n{tabla}: {nota}")
        lineas.append(f"  Columnas: {cols_txt}")

        columnas_presentes = set(sub["column_name"])
        for col in _COLUMNAS_CATEGORICAS.get(tabla, ()):
            if col in columnas_presentes:
                valores = _leer_valores_categoricos(con, tabla, col)
                if valores:
                    lineas.append(f"  Valores de {col}: {', '.join(valores)}")

    if "gold_mercado_barrio" in tablas_presentes:
        barrios = _leer_barrios_frecuentes(con)
        if barrios:
            lineas.append(
                "\nBarrios frecuentes (usar ILIKE para evitar diferencias de mayúsculas/tildes): "
                + ", ".join(barrios)
            )

    lineas.append("\nNo uses gold_fragmentos. No inventes columnas ni tablas.")
    return "\n".join(lineas)
