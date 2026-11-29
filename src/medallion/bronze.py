"""Capa Bronze: fuentes tal como llegan → Parquet."""

from __future__ import annotations

import json

import duckdb
import pandas as pd

from src.config import BRONZE, CATALOGO, CRM, FEED_DIR, HISTORIAL, NEA_XLSX
from src.medallion.helpers import _fechas_nea, _fila_feed, _id_texto
from src.parse import parse_fecha_serie, parse_numeros_ar, superficie_desde_texto

def construir_bronze(rebuild: bool) -> None:
    _exportar_catalogo(rebuild)
    _exportar_feed(rebuild)
    _exportar_nea(rebuild)
    _exportar_crm_e_historial(rebuild)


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
