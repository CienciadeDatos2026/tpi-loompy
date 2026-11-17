"""Medallón Bronze → Silver → Gold con Audit-Write-Audit-Publish.

Un comando: ``python -m src.pipeline``.
Quien consume precios lee solo ``data/3-gold/publicado``.
"""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone

import duckdb
import pandas as pd

from src.config import (
    ARTIFACTS,
    BRONZE,
    CATALOGO,
    CIUDAD,
    CRM,
    CUBIERTA_HOLGURA,
    DOCS_INTERNO,
    DUPLICATE_RATE_MAX,
    FEED_DIR,
    GOLD,
    HISTORIAL,
    MIN_FILAS_GOLD,
    NEA_XLSX,
    NULL_RATE_MAX,
    OPERACION_OBJETIVO,
    PERCENTIL_ALTO,
    PERCENTIL_BAJO,
    PUBLISHED,
    QUARANTINE,
    SILVER,
    STAGING,
    SURFACE_MAX,
    SURFACE_MIN,
    TIPOS_HABITACIONALES,
    VENTANA_MESES,
)
from src.external import (
    cargar_cotizacion,
    cargar_delitos,
    cargar_subte,
    cargar_verdes,
    preparar_externos,
)
from src.geo import distancias_metros
from src.parse import (
    apto_credito_bool,
    barrio_norm,
    normalizar_operacion,
    normalizar_provincia,
    normalizar_tipologia,
    parse_fecha_serie,
    parse_numeros_ar,
    superficie_desde_texto,
)

ALIASES_BARRIO = {
    "PALERMO HOLLYWOOD": "PALERMO",
    "PALERMO SOHO": "PALERMO",
    "PALERMO CHICO": "PALERMO",
    "PALERMO VIEJO": "PALERMO",
    "PALERMO NUEVO": "PALERMO",
    "LAS CANITAS": "PALERMO",
    "BOCA": "LA BOCA",
    "VILLA GRAL. MITRE": "VILLA GENERAL MITRE",
    "VILLA GRAL MITRE": "VILLA GENERAL MITRE",
}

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


def main(rebuild_bronze: bool = False) -> dict:
    for carpeta in (BRONZE, SILVER, QUARANTINE, STAGING, ARTIFACTS, ARTIFACTS / "auditoria"):
        carpeta.mkdir(parents=True, exist_ok=True)
    print("Externos")
    externos = preparar_externos()
    for nombre, estado in externos.items():
        print(f"  {nombre}: {estado}")
    print("Bronze")
    construir_bronze(rebuild_bronze)
    print("Silver y Gold")
    reporte = construir_capas(externos)
    destino = ARTIFACTS / "auditoria" / "latest.json"
    destino.write_text(json.dumps(reporte, ensure_ascii=False, indent=2, default=_json), encoding="utf-8")
    print(f"Auditoría escrita en {destino}")
    print("Publicado:" , reporte["publicado"])
    return reporte


def construir_bronze(rebuild: bool) -> None:
    _exportar_catalogo(rebuild)
    _exportar_feed(rebuild)
    _exportar_nea(rebuild)
    _exportar_crm_e_historial(rebuild)


def construir_capas(externos: dict) -> dict:
    con = duckdb.connect()
    con.execute("SET preserve_insertion_order=false")
    _silver_avisos(con)
    _registrar_crm(con)
    _registrar_externos_sql(con)

    mercado_info = _armar_mercado(con)
    alcance = _armar_candidatos(con)
    umbrales = _aplicar_rango_usd_m2(con)
    pasan = _pasar_con_features(con)
    pasan = _agregar_distancias(pasan)
    cuarentena = con.execute(
        """
        SELECT id_captacion, id_aviso, barrio, tipologia, fecha_captacion,
               superficie_usable, tasacion_usd, usd_m2_tasacion, motivos
        FROM candidatos
        WHERE motivos IS NOT NULL AND motivos <> ''
        """
    ).df()
    motivos = _contar_motivos(cuarentena["motivos"] if not cuarentena.empty else pd.Series(dtype="string"))

    desenlace = _armar_desenlace(con, pasan)
    mercado_barrio, mercado_mes = _armar_mercado_gold(con)
    ajustes = _armar_ajustes(con)
    documentos, fragmentos = _fragmentar_manual()

    controles, publica = _auditar_dataset(pasan, mercado_info)
    conteos = {
        "silver_avisos": int(con.execute("SELECT count(*) FROM silver_avisos").fetchone()[0]),
        "mercado_dedup": mercado_info["filas_dedup"],
        "captaciones": int(con.execute("SELECT count(*) FROM captaciones").fetchone()[0]),
        "gold": int(len(pasan)),
        "cuarentena": int(len(cuarentena)),
        "fuera_de_alcance": alcance["fuera_de_alcance"],
        "sin_aviso": alcance["sin_aviso"],
        "desenlace": int(len(desenlace)),
        "fragmentos": int(len(fragmentos)),
    }
    reporte = {
        "patron": "Audit-Write-Audit-Publish",
        "referencia": "Konieczny, Data Engineering Design Patterns, capítulo 9",
        "generado_en": datetime.now(timezone.utc).isoformat(),
        "externos": externos,
        "umbrales_tasacion_usd_m2": umbrales,
        "umbrales_mercado_usd_m2": mercado_info["umbrales"],
        "tasa_duplicados_avisos": mercado_info["tasa_duplicados"],
        "auditoria_filas": {
            "en_alcance": alcance["en_alcance"],
            "pasan": int(len(pasan)),
            "cuarentena": int(len(cuarentena)),
            "por_motivo": motivos,
        },
        "auditoria_dataset": controles,
        "barrios_sin_delito": _barrios_sin_delito(pasan),
        "conteos": conteos,
        "publicado": False,
        "motivo_no_publica": None,
    }
    _escribir_staging(pasan, cuarentena, desenlace, mercado_barrio, mercado_mes, ajustes, documentos, fragmentos, reporte)
    if publica:
        _publicar_staging()
        reporte["publicado"] = True
        (PUBLISHED / "auditoria.json").write_text(
            json.dumps(reporte, ensure_ascii=False, indent=2, default=_json), encoding="utf-8"
        )
    else:
        reporte["motivo_no_publica"] = "La auditoría del dataset no dejó publicar. El Gold anterior, si existía, sigue vigente."
        print(reporte["motivo_no_publica"])
    con.close()
    return reporte


def _exportar_catalogo(rebuild: bool) -> None:
    destino = BRONZE / "catalogo_avisos.parquet"
    if destino.exists() and destino.stat().st_size > 0 and not rebuild:
        print("  catálogo: cache")
        return
    print("  catálogo: leyendo CSV (puede tardar)")
    con = duckdb.connect()
    con.execute(
        f"""
        COPY (
            SELECT * FROM read_csv(
                '{CATALOGO.as_posix()}',
                header=true,
                auto_detect=true,
                sample_size=-1,
                ignore_errors=true,
                strict_mode=false
            )
        ) TO '{destino.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )
    con.close()


def _exportar_feed(rebuild: bool) -> None:
    destino = BRONZE / "feed_inmobiliarias.parquet"
    if destino.exists() and not rebuild:
        print("  feed: cache")
        return
    import json
    frames = []
    for path in sorted(FEED_DIR.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            payload = payload.get("avisos") or payload.get("items") or []
        filas = [_fila_feed(item, path.name) for item in payload]
        frames.append(pd.DataFrame(filas))
        print(f"  feed {path.name}: {len(filas)}")
    pd.concat(frames, ignore_index=True).to_parquet(destino, index=False)


def _fila_feed(item: dict, archivo: str) -> dict:
    ubi = item.get("ubicacion") or {}
    coords = ubi.get("coordenadas") or [None, None]
    if not isinstance(coords, (list, tuple)) or len(coords) < 2:
        lat = lon = None
    else:
        lat, lon = _ordenar_lat_lon(coords[0], coords[1])
    car = item.get("caracteristicas") or {}
    precio = item.get("precio") or {}
    return {
        "archivo": archivo,
        "id_origen": item.get("codigo_feed"),
        "fecha_publicacion": item.get("fecha_publicacion"),
        "fecha_baja": item.get("fecha_baja"),
        "lat": lat,
        "lon": lon,
        "provincia": ubi.get("provincia"),
        "barrio": ubi.get("localidad"),
        "ambientes": car.get("ambientes"),
        "dormitorios": car.get("dormitorios"),
        "banos": car.get("banos") or car.get("baños"),
        "m2_totales": car.get("m2_totales"),
        "m2_cubiertos": car.get("m2_cubiertos"),
        "precio_original": (precio or {}).get("valor") if isinstance(precio, dict) else None,
        "moneda": (precio or {}).get("moneda") if isinstance(precio, dict) else None,
        "titulo": item.get("titulo"),
        "descripcion": item.get("descripcion"),
        "tipologia": item.get("tipo"),
        "operacion": item.get("operacion"),
    }


def _ordenar_lat_lon(a, b):
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return None, None
    if abs(a) <= 90 and abs(b) > 90:
        return a, b
    if abs(b) <= 90 and abs(a) > 90:
        return b, a
    return a, b


def _exportar_nea(rebuild: bool) -> None:
    destino = BRONZE / "red_nea.parquet"
    if destino.exists() and not rebuild:
        print("  NEA: cache")
        return
    hojas = {"Resistencia": "Chaco", "Corrientes": "Corrientes"}
    frames = []
    for hoja, provincia in hojas.items():
        crudo = pd.read_excel(NEA_XLSX, sheet_name=hoja, header=None)
        encabezado = crudo.index[crudo.iloc[:, 0].astype(str).str.contains("digo", case=False, na=False)]
        if len(encabezado) == 0:
            raise RuntimeError(f"La hoja {hoja} no tiene encabezado")
        fila = int(encabezado[0])
        frame = crudo.iloc[fila + 1:].copy()
        frame.columns = [str(c).strip() for c in crudo.iloc[fila].tolist()]
        frame = frame.dropna(subset=[frame.columns[0]])
        frames.append(pd.DataFrame({
            "hoja": hoja,
            "id_origen": frame["Código"],
            "fecha_publicacion": frame["Fecha publicación"],
            "provincia": provincia,
            "barrio": frame["Barrio o zona"],
            "dormitorios": frame["Dormitorios"],
            "superficie_texto": frame["Superficie"],
            "precio_texto": frame["Precio"],
            "moneda": frame["Moneda"],
            "titulo": frame["Dirección"],
            "descripcion": frame["Observaciones"],
            "tipologia": frame["Tipo"],
            "operacion": "Venta",
        }))
    pd.concat(frames, ignore_index=True).to_parquet(destino, index=False)
    print(f"  NEA: {sum(len(f) for f in frames)} filas")


def _exportar_crm_e_historial(rebuild: bool) -> None:
    tablas = {
        "captaciones": "captaciones",
        "inmobiliarias": "inmobiliarias",
        "asesores": "asesores",
        "publicaciones": "publicaciones",
        "visitas": "visitas",
        "reservas": "reservas",
        "operaciones": "operaciones",
    }
    pendiente = rebuild or any(not (BRONZE / f"{nombre}.parquet").exists() for nombre in list(tablas) + ["historial_publicacion"])
    if not pendiente:
        print("  CRM e historial: cache")
        return
    con = duckdb.connect()
    con.execute(f"ATTACH '{CRM.as_posix()}' AS crm (TYPE SQLITE)")
    for archivo, tabla in tablas.items():
        destino = BRONZE / f"{archivo}.parquet"
        con.execute(
            f"COPY (SELECT * FROM crm.{tabla}) TO '{destino.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)"
        )
        print(f"  CRM {tabla}")
    destino = BRONZE / "historial_publicacion.parquet"
    con.execute(
        f"""
        COPY (
            SELECT * FROM read_csv('{HISTORIAL.as_posix()}', header=true, auto_detect=true, strict_mode=false)
        ) TO '{destino.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )
    con.close()
    print("  historial")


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


def _auditar_dataset(pasan: pd.DataFrame, mercado_info: dict) -> tuple[list[dict], bool]:
    n = len(pasan)
    duplicados = 0 if n == 0 else int(n - pasan["id_captacion"].nunique())
    fuera = 0 if n == 0 else int((pasan["provincia"] != CIUDAD).sum())
    tipos_ok = set(TIPOS_HABITACIONALES)
    tipo_mal = 0 if n == 0 else int((~pasan["tipologia"].isin(tipos_ok)).sum())
    nulos = 1.0 if n == 0 else float(pasan["usd_m2_tasacion"].isna().mean())
    tasa_dup = float(mercado_info["tasa_duplicados"])
    controles = [
        _control("sin_id_captacion_duplicado", duplicados, 0, duplicados == 0),
        _control("sin_filas_fuera_de_caba", fuera, 0, fuera == 0),
        _control("tipologia_en_alcance", tipo_mal, 0, tipo_mal == 0),
        _control("tasa_nulos_etiqueta", round(nulos, 6), NULL_RATE_MAX, nulos <= NULL_RATE_MAX),
        _control("tasa_duplicados_avisos", round(tasa_dup, 6), DUPLICATE_RATE_MAX, tasa_dup <= DUPLICATE_RATE_MAX),
        _control("minimo_de_filas", n, MIN_FILAS_GOLD, n >= MIN_FILAS_GOLD),
    ]
    for control in controles:
        estado = "pasa" if control["pasa"] else "FALLA"
        print(f"  audit dataset {control['control']}: {control['valor']} ({estado})")
    return controles, all(c["pasa"] for c in controles)


def _control(nombre: str, valor, umbral, pasa: bool) -> dict:
    return {"control": nombre, "valor": valor, "umbral": umbral, "pasa": bool(pasa)}


def _escribir_staging(pasan, cuarentena, desenlace, mercado_barrio, mercado_mes, ajustes, documentos, fragmentos, reporte) -> None:
    if STAGING.exists():
        shutil.rmtree(STAGING)
    STAGING.mkdir(parents=True)
    QUARANTINE.mkdir(parents=True, exist_ok=True)
    gold = _ordenar_gold(pasan)
    gold.to_parquet(STAGING / "gold_captaciones.parquet", index=False)
    cuarentena.to_parquet(QUARANTINE / "captaciones.parquet", index=False)
    cuarentena.to_parquet(STAGING / "cuarentena.parquet", index=False)
    desenlace.to_parquet(STAGING / "gold_desenlace.parquet", index=False)
    mercado_barrio.to_parquet(STAGING / "gold_mercado_barrio.parquet", index=False)
    mercado_mes.to_parquet(STAGING / "gold_mercado_mes.parquet", index=False)
    ajustes.to_parquet(STAGING / "gold_ajustes.parquet", index=False)
    documentos.to_parquet(SILVER / "documentos.parquet", index=False)
    fragmentos.to_parquet(STAGING / "gold_fragmentos.parquet", index=False)
    lookup = _lookup_tasador(gold)
    lookup.to_parquet(STAGING / "lookup_tasador.parquet", index=False)
    (STAGING / "auditoria.json").write_text(
        json.dumps(reporte, ensure_ascii=False, indent=2, default=_json), encoding="utf-8"
    )
    _escribir_duckdb(STAGING)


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


def _escribir_duckdb(carpeta) -> None:
    ruta = carpeta / "gold.duckdb"
    if ruta.exists():
        ruta.unlink()
    con = duckdb.connect(str(ruta))
    for nombre in (
        "gold_captaciones",
        "gold_desenlace",
        "gold_mercado_barrio",
        "gold_mercado_mes",
        "gold_ajustes",
        "gold_fragmentos",
    ):
        parquet = carpeta / f"{nombre}.parquet"
        con.execute(
            f"CREATE TABLE {nombre} AS SELECT * FROM read_parquet('{parquet.as_posix()}')"
        )
    con.close()


def _publicar_staging() -> None:
    temporal = GOLD / "_publicado_swap"
    viejo = GOLD / "_publicado_viejo"
    if temporal.exists():
        shutil.rmtree(temporal)
    if viejo.exists():
        shutil.rmtree(viejo)
    shutil.copytree(STAGING, temporal)
    if PUBLISHED.exists():
        PUBLISHED.rename(viejo)
    temporal.rename(PUBLISHED)
    if viejo.exists():
        shutil.rmtree(viejo, ignore_errors=True)
    print(f"  publicado en {PUBLISHED}")


def _alias_barrio(valor) -> str:
    normal = barrio_norm(valor)
    return ALIASES_BARRIO.get(normal, normal)


def _id_texto(valor) -> str | None:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    texto = str(valor).strip()
    if texto.endswith(".0") and texto.replace(".", "", 1).isdigit():
        texto = texto[:-2]
    return texto or None


def _fechas_nea(serie: pd.Series) -> pd.Series:
    fechas = pd.to_datetime(serie, errors="coerce")
    faltan = fechas.isna() & serie.notna()
    if not faltan.any():
        return fechas
    numericos = pd.to_numeric(serie.loc[faltan], errors="coerce")
    serial = numericos.notna() & (numericos > 20000) & (numericos < 100000)
    if serial.any():
        fechas.loc[numericos.index[serial]] = (
            pd.Timestamp("1899-12-30") + pd.to_timedelta(numericos.loc[serial].astype(float), unit="D")
        )
    resto = faltan & fechas.isna()
    if resto.any():
        fechas.loc[resto] = parse_fecha_serie(serie.loc[resto])
    return fechas


def _contar_motivos(serie: pd.Series) -> dict:
    conteo: dict[str, int] = {}
    for valor in serie.dropna():
        for motivo in str(valor).split(";"):
            if motivo:
                conteo[motivo] = conteo.get(motivo, 0) + 1
    return dict(sorted(conteo.items(), key=lambda kv: -kv[1]))


def _barrios_sin_delito(frame: pd.DataFrame) -> list[str]:
    if frame.empty or "indice_delito" not in frame.columns:
        return []
    sin = frame.loc[frame["indice_delito"].isna(), "barrio"].dropna().drop_duplicates()
    return sorted(sin.astype(str).tolist())[:40]


def _json(valor):
    if isinstance(valor, (pd.Timestamp, datetime)):
        return valor.isoformat()
    if hasattr(valor, "item"):
        return valor.item()
    raise TypeError(type(valor))


def _cli() -> None:
    parser = argparse.ArgumentParser(description="Pipeline medallón Loompy")
    parser.add_argument("--rebuild-bronze", action="store_true")
    args = parser.parse_args()
    main(rebuild_bronze=args.rebuild_bronze)


if __name__ == "__main__":
    _cli()
