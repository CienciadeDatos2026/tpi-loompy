"""Capa Gold: tablas de la situación (captaciones, mercado, desenlace)."""

from __future__ import annotations

import duckdb
import pandas as pd

from src.config import (
    CIUDAD,
    CUBIERTA_HOLGURA,
    DOCS_INTERNO,
    OPERACION_OBJETIVO,
    PERCENTIL_ALTO,
    PERCENTIL_BAJO,
    SURFACE_MAX,
    SURFACE_MIN,
    TIPOS_HABITACIONALES,
    VENTANA_MESES,
)
from src.external import cargar_subte, cargar_verdes
from src.geo import distancias_metros
from src.medallion.helpers import _alias_barrio, _id_texto
from src.parse import apto_credito_bool, barrio_norm

COLUMNAS_GOLD = [
    "id_captacion", "id_aviso", "id_inmobiliaria", "fecha_captacion", "mes_captacion",
    "barrio", "barrio_norm", "tipologia", "operacion", "provincia",
    "ambientes", "dormitorios", "banos",
    "m2_totales", "m2_cubiertos", "superficie_usable", "ratio_cubierta",
    "lat", "lon", "titulo", "descripcion",
    "dist_subte_m", "dist_verde_m", "indice_delito",
    "comparable_usd_m2", "comparable_n",
    "tipo_contrato", "plan_inmobiliaria", "apto_credito",
    "precio_pedido_usd", "tasacion_usd", "usd_m2_tasacion",
    "precio_publicacion_usd", "usd_m2_publicacion",
]



def _armar_mercado(con: duckdb.DuckDBPyConnection) -> dict:
    tipos = ", ".join(f"'{t}'" for t in TIPOS_HABITACIONALES)
    con.execute(
        f"""
        CREATE OR REPLACE TABLE mercado_base AS
        SELECT *
        FROM silver_avisos
        WHERE provincia = '{CIUDAD}'
          AND operacion = '{OPERACION_OBJETIVO}'
          AND tipologia IN ({tipos})
          AND superficie_usable IS NOT NULL
          AND precio_usd > 0
          AND usd_m2 IS NOT NULL
          AND fecha_publicacion IS NOT NULL
          AND barrio_norm IS NOT NULL
          AND barrio_norm <> ''
        """
    )
    fila = con.execute(
        f"""
        SELECT
            quantile_cont(usd_m2, {PERCENTIL_BAJO}) AS p01,
            quantile_cont(usd_m2, {PERCENTIL_ALTO}) AS p99,
            count(*) AS n
        FROM mercado_base
        """
    ).fetchone()
    p01, p99, _ = fila
    p01 = float(p01 or 0)
    p99 = float(p99 or 0)
    con.execute(
        f"""
        CREATE OR REPLACE TABLE mercado_ok AS
        SELECT * FROM mercado_base
        WHERE usd_m2 BETWEEN {p01} AND {p99}
          AND NOT (
                m2_totales IS NOT NULL AND m2_cubiertos IS NOT NULL
                AND m2_cubiertos > m2_totales * {CUBIERTA_HOLGURA}
          )
        """
    )
    tasa = con.execute(
        """
        WITH claves AS (
            SELECT
                barrio_norm || '|' || tipologia || '|' ||
                CAST(round(superficie_usable, 0) AS VARCHAR) || '|' ||
                CAST(round(precio_usd, 0) AS VARCHAR) || '|' ||
                coalesce(titulo, '') || '|' || CAST(mes AS VARCHAR) AS clave
            FROM mercado_ok
        )
        SELECT CASE WHEN count(*) = 0 THEN 0
                    ELSE (count(*) - count(DISTINCT clave)) * 1.0 / count(*) END
        FROM claves
        """
    ).fetchone()[0]
    con.execute(
        """
        CREATE OR REPLACE TABLE mercado_dedup AS
        SELECT * EXCLUDE (rn)
        FROM (
            SELECT *,
                row_number() OVER (
                    PARTITION BY barrio_norm, tipologia,
                        round(superficie_usable, 0),
                        round(precio_usd, 0),
                        coalesce(titulo, ''),
                        mes
                    ORDER BY fecha_publicacion, id_origen
                ) AS rn
            FROM mercado_ok
        )
        WHERE rn = 1
        """
    )
    filas = int(con.execute("SELECT count(*) FROM mercado_dedup").fetchone()[0])
    print(f"  mercado dedup {filas}, duplicados crudos {float(tasa):.3f}, usd/m2 {p01:.0f}-{p99:.0f}")
    return {
        "umbrales": {"p01": p01, "p99": p99},
        "tasa_duplicados": float(tasa or 0),
        "filas_dedup": filas,
    }


def _armar_candidatos(con: duckdb.DuckDBPyConnection) -> dict:
    tipos = ", ".join(f"'{t}'" for t in TIPOS_HABITACIONALES)
    sin_aviso = int(con.execute(
        """
        SELECT count(*) FROM captaciones c
        LEFT JOIN silver_avisos a
          ON a.origen = 'catalogo' AND a.id_origen = c.id_aviso
        WHERE a.id_origen IS NULL
        """
    ).fetchone()[0])
    fuera = int(con.execute(
        f"""
        SELECT count(*) FROM captaciones c
        JOIN silver_avisos a ON a.origen = 'catalogo' AND a.id_origen = c.id_aviso
        WHERE NOT (
            a.provincia = '{CIUDAD}'
            AND a.operacion = '{OPERACION_OBJETIVO}'
            AND a.tipologia IN ({tipos})
        )
        """
    ).fetchone()[0])
    con.execute(
        f"""
        CREATE OR REPLACE TABLE candidatos AS
        SELECT
            c.id_captacion,
            c.id_aviso,
            c.id_inmobiliaria,
            c.fecha_captacion,
            date_trunc('month', c.fecha_captacion)::DATE AS mes_captacion,
            a.barrio,
            a.barrio_norm,
            a.tipologia,
            a.operacion,
            a.provincia,
            a.ambientes,
            a.dormitorios,
            a.banos,
            a.m2_totales,
            a.m2_cubiertos,
            a.superficie_usable,
            a.ratio_cubierta,
            a.lat,
            a.lon,
            a.titulo,
            a.descripcion,
            c.tipo_contrato,
            i.plan AS plan_inmobiliaria,
            pub.apto_credito_bool AS apto_credito,
            c.precio_pedido_usd,
            c.tasacion_usd,
            CASE WHEN a.superficie_usable > 0 AND c.tasacion_usd > 0
                 THEN c.tasacion_usd / a.superficie_usable END AS usd_m2_tasacion,
            a.precio_usd AS precio_publicacion_usd,
            a.usd_m2 AS usd_m2_publicacion,
            NULLIF(concat_ws(';',
                CASE WHEN c.fecha_captacion IS NULL THEN 'fecha_no_parseable' END,
                CASE
                    WHEN a.superficie_usable IS NULL THEN 'sin_superficie_usable'
                    WHEN a.superficie_usable < {SURFACE_MIN} OR a.superficie_usable > {SURFACE_MAX}
                        THEN 'superficie_fuera_de_rango'
                END,
                CASE
                    WHEN a.m2_totales IS NOT NULL AND a.m2_cubiertos IS NOT NULL
                     AND a.m2_cubiertos > a.m2_totales * {CUBIERTA_HOLGURA}
                    THEN 'cubierta_mayor_que_total'
                END,
                CASE WHEN c.tasacion_usd IS NULL OR c.tasacion_usd <= 0 THEN 'tasacion_invalida' END,
                CASE WHEN c.moneda IS DISTINCT FROM 'USD' THEN 'moneda_no_usd' END,
                CASE WHEN a.barrio_norm IS NULL OR a.barrio_norm = '' THEN 'barrio_vacio' END
            ), '') AS motivos
        FROM captaciones c
        JOIN silver_avisos a ON a.origen = 'catalogo' AND a.id_origen = c.id_aviso
        LEFT JOIN (
            SELECT id_inmobiliaria, any_value(plan) AS plan
            FROM inmobiliarias
            GROUP BY 1
        ) i ON i.id_inmobiliaria = c.id_inmobiliaria
        LEFT JOIN (
            SELECT id_aviso, any_value(apto_credito_bool) AS apto_credito_bool
            FROM publicaciones
            GROUP BY 1
        ) pub ON pub.id_aviso = c.id_aviso
        WHERE a.provincia = '{CIUDAD}'
          AND a.operacion = '{OPERACION_OBJETIVO}'
          AND a.tipologia IN ({tipos})
        """
    )
    en_alcance = int(con.execute("SELECT count(*) FROM candidatos").fetchone()[0])
    print(f"  candidatos en alcance {en_alcance}, fuera {fuera}, sin aviso {sin_aviso}")
    return {"en_alcance": en_alcance, "fuera_de_alcance": fuera, "sin_aviso": sin_aviso}


def _aplicar_rango_usd_m2(con: duckdb.DuckDBPyConnection) -> dict:
    fila = con.execute(
        f"""
        SELECT
            quantile_cont(usd_m2_tasacion, {PERCENTIL_BAJO}),
            quantile_cont(usd_m2_tasacion, {PERCENTIL_ALTO})
        FROM candidatos
        WHERE (motivos IS NULL OR motivos = '')
          AND usd_m2_tasacion IS NOT NULL
        """
    ).fetchone()
    p01 = float(fila[0] or 0)
    p99 = float(fila[1] or 0)
    con.execute(
        f"""
        UPDATE candidatos
        SET motivos = 'usd_m2_fuera_de_rango'
        WHERE (motivos IS NULL OR motivos = '')
          AND (
                usd_m2_tasacion IS NULL
                OR usd_m2_tasacion < {p01}
                OR usd_m2_tasacion > {p99}
          )
        """
    )
    print(f"  umbral tasación USD/m2 {p01:.0f}-{p99:.0f}")
    return {"p01": p01, "p99": p99}


def _pasar_con_features(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    print("  comparables por barrio, tipología y mes")
    # Un aviso propio no mueve la mediana del barrio. Se calcula una vez por grupo.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE comparables AS
        SELECT
            c.barrio_norm,
            c.tipologia,
            c.mes_captacion,
            median(m.usd_m2) AS comparable_usd_m2,
            count(*)::BIGINT AS comparable_n
        FROM (
            SELECT DISTINCT barrio_norm, tipologia, mes_captacion
            FROM candidatos
            WHERE motivos IS NULL OR motivos = ''
        ) c
        JOIN mercado_dedup m
          ON m.barrio_norm = c.barrio_norm
         AND m.tipologia = c.tipologia
         AND m.mes >= c.mes_captacion - INTERVAL {VENTANA_MESES} MONTH
         AND m.mes < c.mes_captacion
        GROUP BY 1, 2, 3
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE delito_ventana AS
        SELECT
            c.barrio_norm,
            c.mes_captacion,
            sum(d.cantidad) / {VENTANA_MESES}.0 AS indice_delito
        FROM (
            SELECT DISTINCT barrio_norm, mes_captacion
            FROM candidatos
            WHERE motivos IS NULL OR motivos = ''
        ) c
        JOIN delitos_mes d
          ON d.barrio_norm = c.barrio_norm
         AND d.mes >= c.mes_captacion - INTERVAL {VENTANA_MESES} MONTH
         AND d.mes < c.mes_captacion
        GROUP BY 1, 2
        """
    )
    frame = con.execute(
        """
        SELECT
            c.* EXCLUDE (motivos),
            comp.comparable_usd_m2,
            comp.comparable_n,
            CASE
                WHEN v.barrio_norm IS NULL THEN NULL
                ELSE coalesce(dv.indice_delito, 0)
            END AS indice_delito
        FROM candidatos c
        LEFT JOIN comparables comp
          ON comp.barrio_norm = c.barrio_norm
         AND comp.tipologia = c.tipologia
         AND comp.mes_captacion = c.mes_captacion
        LEFT JOIN vocab_delito v ON v.barrio_norm = c.barrio_norm
        LEFT JOIN delito_ventana dv
          ON dv.barrio_norm = c.barrio_norm AND dv.mes_captacion = c.mes_captacion
        WHERE c.motivos IS NULL OR c.motivos = ''
        """
    ).df()
    print(f"  pasan auditoría de filas: {len(frame)}")
    return frame


def _agregar_distancias(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        frame["dist_subte_m"] = []
        frame["dist_verde_m"] = []
        return frame
    frame = frame.copy()
    frame["dist_subte_m"] = distancias_metros(frame["lat"], frame["lon"], cargar_subte())
    frame["dist_verde_m"] = distancias_metros(frame["lat"], frame["lon"], cargar_verdes())
    return frame


def _armar_desenlace(con: duckdb.DuckDBPyConnection, pasan: pd.DataFrame) -> pd.DataFrame:
    if pasan.empty:
        return pd.DataFrame()
    con.register("pasan_ids", pasan[["id_captacion", "id_aviso", "fecha_captacion", "barrio", "tipologia",
                                      "precio_pedido_usd", "tasacion_usd", "precio_publicacion_usd"]])
    return con.execute(
        """
        WITH reserva AS (
            SELECT id_aviso, min(fecha_reserva) AS fecha_reserva
            FROM reservas
            WHERE fecha_reserva IS NOT NULL
              AND coalesce(lower(estado), '') NOT LIKE '%caid%'
            GROUP BY 1
        ),
        cierre AS (
            SELECT id_aviso, fecha_cierre, precio_cierre_usd
            FROM (
                SELECT *,
                    row_number() OVER (PARTITION BY id_aviso ORDER BY fecha_cierre DESC NULLS LAST) AS rn
                FROM operaciones
            )
            WHERE rn = 1
        )
        SELECT
            p.id_captacion,
            p.id_aviso,
            p.fecha_captacion,
            p.barrio,
            p.tipologia,
            p.precio_pedido_usd,
            p.tasacion_usd,
            p.precio_publicacion_usd,
            r.fecha_reserva,
            CASE
                WHEN r.fecha_reserva IS NULL OR r.fecha_reserva < p.fecha_captacion THEN NULL
                ELSE date_diff('day', p.fecha_captacion, r.fecha_reserva)
            END AS dias_hasta_reserva,
            c.fecha_cierre,
            CASE
                WHEN c.fecha_cierre IS NULL OR c.fecha_cierre < p.fecha_captacion THEN NULL
                ELSE date_diff('day', p.fecha_captacion, c.fecha_cierre)
            END AS dias_hasta_cierre,
            c.precio_cierre_usd
        FROM pasan_ids p
        LEFT JOIN reserva r ON r.id_aviso = p.id_aviso
        LEFT JOIN cierre c ON c.id_aviso = p.id_aviso
        """
    ).df()


def _armar_mercado_gold(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame]:
    barrio = con.execute(
        f"""
        WITH ultimo AS (SELECT max(mes) AS mes FROM mercado_dedup)
        SELECT
            barrio,
            tipologia,
            count(*)::BIGINT AS n_avisos,
            median(usd_m2) AS usd_m2_mediana,
            quantile_cont(usd_m2, 0.25) AS usd_m2_p25,
            quantile_cont(usd_m2, 0.75) AS usd_m2_p75
        FROM mercado_dedup, ultimo
        WHERE mercado_dedup.mes >= ultimo.mes - INTERVAL {VENTANA_MESES} MONTH
          AND mercado_dedup.mes < ultimo.mes
        GROUP BY 1, 2
        ORDER BY usd_m2_mediana DESC
        """
    ).df()
    mensual = con.execute(
        """
        SELECT
            barrio,
            tipologia,
            mes,
            count(*)::BIGINT AS n_avisos,
            median(usd_m2) AS usd_m2_mediana
        FROM mercado_dedup
        GROUP BY 1, 2, 3
        """
    ).df()
    return barrio, mensual


def _armar_ajustes(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    print("  historial")
    historial = pd.read_parquet(BRONZE / "historial_publicacion.parquet")
    historial["fecha"] = parse_fecha_serie(historial["fecha"])
    historial["precio_anterior_usd"] = parse_numeros_ar(historial["precio_anterior"])
    historial["precio_nuevo_usd"] = parse_numeros_ar(historial["precio_nuevo"])
    historial["id_aviso"] = historial["id_aviso"].map(_id_texto)
    con.register(
        "historial",
        historial[["id_evento", "id_aviso", "fecha", "tipo_evento", "precio_anterior_usd", "precio_nuevo_usd", "moneda"]],
    )
    return con.execute(
        f"""
        SELECT
            h.id_evento,
            h.id_aviso,
            a.origen,
            h.fecha,
            h.tipo_evento,
            h.precio_anterior_usd,
            h.precio_nuevo_usd,
            h.moneda,
            a.barrio,
            a.tipologia
        FROM historial h
        JOIN silver_avisos a ON a.id_origen = h.id_aviso
        WHERE a.provincia = '{CIUDAD}'
        """
    ).df()


def _fragmentar_manual() -> tuple[pd.DataFrame, pd.DataFrame]:
    archivos = sorted(DOCS_INTERNO.glob("*.md"))
    documentos = []
    fragmentos = []
    for path in archivos:
        texto = path.read_text(encoding="utf-8")
        documentos.append({"fuente": path.name, "texto": texto, "caracteres": len(texto)})
        titulo = ""
        for i, bloque in enumerate(_bloques(texto), start=1):
            primera = bloque.splitlines()[0].lstrip("# ").strip() if bloque.startswith("#") else titulo
            if bloque.startswith("#"):
                titulo = primera
            fragmentos.append({
                "id_fragmento": f"{path.stem}-{i:03d}",
                "fuente": path.name,
                "titulo": titulo or path.stem,
                "texto": bloque,
                "n_caracteres": len(bloque),
            })
    return pd.DataFrame(documentos), pd.DataFrame(fragmentos)


def _bloques(texto: str, limite: int = 900) -> list[str]:
    import re
    partes = [p.strip() for p in re.split(r"\n(?=#)", texto) if p.strip()]
    salida = []
    for parte in partes:
        if len(parte) <= limite:
            salida.append(parte)
            continue
        for inicio in range(0, len(parte), limite):
            pedazo = parte[inicio:inicio + limite].strip()
            if pedazo:
                salida.append(pedazo)
    return salida


def _ordenar_gold(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    for columna in COLUMNAS_GOLD:
        if columna not in frame.columns:
            frame[columna] = pd.NA
    return frame[COLUMNAS_GOLD]


def _lookup_tasador(gold: pd.DataFrame) -> pd.DataFrame:
    if gold.empty:
        return pd.DataFrame(columns=[
            "barrio", "tipologia", "comparable_usd_m2", "comparable_n",
            "indice_delito", "lat", "lon", "n",
        ])
    ultimo = gold["mes_captacion"].max()
    reciente = gold[gold["mes_captacion"] == ultimo]
    base = reciente if not reciente.empty else gold
    grupo = (
        base.groupby(["barrio", "tipologia"], as_index=False)
        .agg(
            comparable_usd_m2=("comparable_usd_m2", "median"),
            comparable_n=("comparable_n", "median"),
            indice_delito=("indice_delito", "median"),
            lat=("lat", "median"),
            lon=("lon", "median"),
            n=("id_captacion", "count"),
        )
    )
    return grupo
