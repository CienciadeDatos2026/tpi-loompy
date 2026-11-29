"""Capa Silver: esquema común, tipado y unificación."""

from __future__ import annotations

import duckdb
import pandas as pd

from src.config import BRONZE, SILVER, SURFACE_MAX, SURFACE_MIN
from src.external import cargar_cotizacion, cargar_delitos
from src.medallion.helpers import _alias_barrio, _fechas_nea, _id_texto
from src.parse import (
    apto_credito_bool,
    normalizar_operacion,
    normalizar_provincia,
    normalizar_tipologia,
    parse_fecha_serie,
    parse_numeros_ar,
    superficie_desde_texto,
)

def _silver_avisos(con: duckdb.DuckDBPyConnection) -> None:
    destino = SILVER / "avisos.parquet"
    if destino.exists() and destino.stat().st_size > 50_000_000:
        print("  silver avisos: cache")
        con.execute(
            f"CREATE OR REPLACE TABLE silver_avisos AS SELECT * FROM read_parquet('{destino.as_posix()}')"
        )
        total = con.execute("SELECT origen, count(*) FROM silver_avisos GROUP BY 1 ORDER BY 1").fetchall()
        print("  silver avisos", total)
        return
    con.execute(
        f"""
        CREATE OR REPLACE TABLE avisos_crudos AS
        SELECT * FROM (
            SELECT
                'catalogo' AS origen,
                CASE WHEN TRY_CAST(id AS BIGINT) IS NOT NULL
                     THEN CAST(TRY_CAST(id AS BIGINT) AS VARCHAR)
                     ELSE CAST(id AS VARCHAR) END AS id_origen,
                COALESCE(TRY_CAST(start_date AS TIMESTAMP), TRY_CAST(created_on AS TIMESTAMP)) AS fecha_publicacion,
                TRY_CAST(end_date AS TIMESTAMP) AS fecha_baja,
                CASE
                    WHEN TRY_CAST(lat AS DOUBLE) < -50 AND TRY_CAST(lon AS DOUBLE) > -50 THEN TRY_CAST(lon AS DOUBLE)
                    ELSE TRY_CAST(lat AS DOUBLE)
                END AS lat,
                CASE
                    WHEN TRY_CAST(lat AS DOUBLE) < -50 AND TRY_CAST(lon AS DOUBLE) > -50 THEN TRY_CAST(lat AS DOUBLE)
                    ELSE TRY_CAST(lon AS DOUBLE)
                END AS lon,
                CAST(l2 AS VARCHAR) AS provincia,
                CAST(l3 AS VARCHAR) AS barrio,
                TRY_CAST(rooms AS DOUBLE) AS ambientes,
                TRY_CAST(bedrooms AS DOUBLE) AS dormitorios,
                TRY_CAST(bathrooms AS DOUBLE) AS banos,
                TRY_CAST(surface_total AS DOUBLE) AS m2_totales,
                TRY_CAST(surface_covered AS DOUBLE) AS m2_cubiertos,
                TRY_CAST(price AS DOUBLE) AS precio_original,
                CAST(currency AS VARCHAR) AS moneda,
                CAST(title AS VARCHAR) AS titulo,
                CAST(description AS VARCHAR) AS descripcion,
                CAST(property_type AS VARCHAR) AS tipologia,
                CAST(operation_type AS VARCHAR) AS operacion
            FROM read_parquet('{ (BRONZE / "catalogo_avisos.parquet").as_posix() }')
            UNION ALL
            SELECT
                'feed' AS origen,
                CAST(id_origen AS VARCHAR),
                TRY_CAST(fecha_publicacion AS TIMESTAMP),
                TRY_CAST(fecha_baja AS TIMESTAMP),
                CASE
                    WHEN TRY_CAST(lat AS DOUBLE) < -50 AND TRY_CAST(lon AS DOUBLE) > -50 THEN TRY_CAST(lon AS DOUBLE)
                    ELSE TRY_CAST(lat AS DOUBLE)
                END,
                CASE
                    WHEN TRY_CAST(lat AS DOUBLE) < -50 AND TRY_CAST(lon AS DOUBLE) > -50 THEN TRY_CAST(lat AS DOUBLE)
                    ELSE TRY_CAST(lon AS DOUBLE)
                END,
                CAST(provincia AS VARCHAR),
                CAST(barrio AS VARCHAR),
                TRY_CAST(ambientes AS DOUBLE),
                TRY_CAST(dormitorios AS DOUBLE),
                TRY_CAST(banos AS DOUBLE),
                TRY_CAST(m2_totales AS DOUBLE),
                TRY_CAST(m2_cubiertos AS DOUBLE),
                TRY_CAST(precio_original AS DOUBLE),
                CAST(moneda AS VARCHAR),
                CAST(titulo AS VARCHAR),
                CAST(descripcion AS VARCHAR),
                CAST(tipologia AS VARCHAR),
                CAST(operacion AS VARCHAR)
            FROM read_parquet('{ (BRONZE / "feed_inmobiliarias.parquet").as_posix() }')
            UNION ALL
            SELECT
                'nea' AS origen,
                CAST(id_origen AS VARCHAR),
                NULL AS fecha_publicacion,
                NULL AS fecha_baja,
                NULL AS lat,
                NULL AS lon,
                CAST(provincia AS VARCHAR),
                CAST(barrio AS VARCHAR),
                NULL AS ambientes,
                TRY_CAST(dormitorios AS DOUBLE),
                NULL AS banos,
                NULL AS m2_totales,
                NULL AS m2_cubiertos,
                NULL AS precio_original,
                CAST(moneda AS VARCHAR),
                CAST(titulo AS VARCHAR),
                CAST(descripcion AS VARCHAR),
                CAST(tipologia AS VARCHAR),
                'Venta' AS operacion
            FROM read_parquet('{ (BRONZE / "red_nea.parquet").as_posix() }')
        )
        """
    )
    crudos = con.execute(
        "SELECT DISTINCT provincia, barrio, tipologia, operacion FROM avisos_crudos"
    ).df()
    # El NEA trae la fecha y la superficie en otro formato: se completan abajo.
    nea = pd.read_parquet(BRONZE / "red_nea.parquet")
    nea_enriquecido = pd.DataFrame({
        "id_origen": nea["id_origen"].astype("string"),
        "fecha_publicacion": _fechas_nea(nea["fecha_publicacion"]),
        "m2_totales": nea["superficie_texto"].map(superficie_desde_texto),
        "precio_original": parse_numeros_ar(nea["precio_texto"]),
    })
    con.register("nea_enriquecido", nea_enriquecido)
    mapa = (
        crudos[["barrio"]]
        .drop_duplicates()
        .assign(barrio_norm=lambda d: d["barrio"].map(_alias_barrio))
    )
    con.register("mapa_barrio", mapa)
    tipos = (
        crudos[["tipologia"]]
        .drop_duplicates()
        .assign(tipologia_norm=lambda d: d["tipologia"].map(normalizar_tipologia))
    )
    con.register("mapa_tipo", tipos)
    ops = (
        crudos[["operacion"]]
        .drop_duplicates()
        .assign(operacion_norm=lambda d: d["operacion"].map(normalizar_operacion))
    )
    con.register("mapa_op", ops)
    prov = (
        crudos[["provincia"]]
        .drop_duplicates()
        .assign(provincia_norm=lambda d: d["provincia"].map(normalizar_provincia))
    )
    con.register("mapa_prov", prov)
    cot = cargar_cotizacion()
    if cot.empty:
        cot = pd.DataFrame({"mes": pd.to_datetime([]), "ars_por_usd": pd.Series(dtype="float64")})
    con.register("cotizacion", cot)

    con.execute(
        """
        CREATE OR REPLACE TABLE silver_avisos AS
        SELECT
            a.origen,
            a.id_origen,
            COALESCE(n.fecha_publicacion, a.fecha_publicacion) AS fecha_publicacion,
            a.fecha_baja,
            a.lat,
            a.lon,
            p.provincia_norm AS provincia,
            a.barrio,
            b.barrio_norm,
            a.ambientes,
            a.dormitorios,
            a.banos,
            COALESCE(n.m2_totales, a.m2_totales) AS m2_totales,
            a.m2_cubiertos,
            COALESCE(n.precio_original, a.precio_original) AS precio_original,
            upper(trim(a.moneda)) AS moneda,
            a.titulo,
            a.descripcion,
            t.tipologia_norm AS tipologia,
            o.operacion_norm AS operacion,
            CASE
                WHEN upper(trim(a.moneda)) = 'USD' THEN COALESCE(n.precio_original, a.precio_original)
                WHEN upper(trim(a.moneda)) = 'ARS' AND c.ars_por_usd > 0
                    THEN COALESCE(n.precio_original, a.precio_original) / c.ars_por_usd
                ELSE NULL
            END AS precio_usd
        FROM avisos_crudos a
        LEFT JOIN nea_enriquecido n ON a.origen = 'nea' AND a.id_origen = n.id_origen
        LEFT JOIN mapa_barrio b ON a.barrio IS NOT DISTINCT FROM b.barrio
        LEFT JOIN mapa_tipo t ON a.tipologia IS NOT DISTINCT FROM t.tipologia
        LEFT JOIN mapa_op o ON a.operacion IS NOT DISTINCT FROM o.operacion
        LEFT JOIN mapa_prov p ON a.provincia IS NOT DISTINCT FROM p.provincia
        LEFT JOIN cotizacion c
            ON c.mes = date_trunc('month', COALESCE(n.fecha_publicacion, a.fecha_publicacion))
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE silver_base AS
        SELECT
            *,
            CASE
                WHEN m2_totales BETWEEN {SURFACE_MIN} AND {SURFACE_MAX} THEN m2_totales
                WHEN m2_cubiertos BETWEEN {SURFACE_MIN} AND {SURFACE_MAX} THEN m2_cubiertos
                ELSE NULL
            END AS superficie_usable,
            CASE
                WHEN m2_totales > 0 AND m2_cubiertos > 0 THEN m2_cubiertos / m2_totales
                ELSE NULL
            END AS ratio_cubierta,
            date_trunc('month', fecha_publicacion)::DATE AS mes
        FROM silver_avisos
        """
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE silver_avisos AS
        SELECT *,
            CASE WHEN superficie_usable > 0 AND precio_usd > 0
                 THEN precio_usd / superficie_usable END AS usd_m2
        FROM silver_base
        """
    )
    destino = SILVER / "avisos.parquet"
    con.execute(f"COPY silver_avisos TO '{destino.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")
    total = con.execute("SELECT origen, count(*) FROM silver_avisos GROUP BY 1 ORDER BY 1").fetchall()
    print("  silver avisos", total)


def _registrar_crm(con: duckdb.DuckDBPyConnection) -> None:
    print("  leyendo CRM")
    captaciones = pd.read_parquet(BRONZE / "captaciones.parquet")
    captaciones["id_aviso"] = captaciones["id_aviso"].map(_id_texto)
    captaciones["fecha_captacion"] = parse_fecha_serie(captaciones["fecha_captacion"])
    captaciones["precio_pedido_usd"] = parse_numeros_ar(captaciones["precio_pedido_dueno"])
    captaciones["tasacion_usd"] = parse_numeros_ar(captaciones["tasacion"])
    captaciones["moneda"] = captaciones["moneda"].astype("string").str.upper().str.strip()
    con.register("captaciones", captaciones[[
        "id_captacion", "id_aviso", "id_inmobiliaria", "fecha_captacion",
        "precio_pedido_usd", "tasacion_usd", "moneda", "tipo_contrato",
    ]])

    inmobiliarias = pd.read_parquet(BRONZE / "inmobiliarias.parquet")
    con.register("inmobiliarias", inmobiliarias[["id_inmobiliaria", "plan", "provincia", "zona"]])

    publicaciones = pd.read_parquet(BRONZE / "publicaciones.parquet")
    publicaciones["id_aviso"] = publicaciones["id_aviso"].map(_id_texto)
    publicaciones["apto_credito_bool"] = publicaciones["apto_credito"].map(apto_credito_bool)
    con.register("publicaciones", publicaciones[["id_aviso", "apto_credito_bool", "fecha_carga"]])

    reservas = pd.read_parquet(BRONZE / "reservas.parquet")
    reservas["id_aviso"] = reservas["id_aviso"].map(_id_texto)
    reservas["fecha_reserva"] = parse_fecha_serie(reservas["fecha_reserva"])
    con.register("reservas", reservas[["id_aviso", "fecha_reserva", "estado"]])

    operaciones = pd.read_parquet(BRONZE / "operaciones.parquet")
    operaciones["id_aviso"] = operaciones["id_aviso"].map(_id_texto)
    operaciones["fecha_cierre"] = parse_fecha_serie(operaciones["fecha_cierre"])
    operaciones["precio_cierre_usd"] = parse_numeros_ar(operaciones["precio_cierre"])
    con.register(
        "operaciones",
        operaciones[["id_aviso", "fecha_cierre", "precio_publicado_usd", "precio_cierre_usd", "forma_pago"]],
    )


def _registrar_externos_sql(con: duckdb.DuckDBPyConnection) -> None:
    delitos = cargar_delitos()
    if delitos.empty:
        delitos = pd.DataFrame({
            "barrio_norm": pd.Series(dtype="string"),
            "mes": pd.to_datetime([]),
            "cantidad": pd.Series(dtype="float64"),
        })
    delitos["barrio_norm"] = delitos["barrio_norm"].map(_alias_barrio)
    con.register("delitos_mes", delitos)
    vocab = delitos[["barrio_norm"]].drop_duplicates()
    con.register("vocab_delito", vocab)
