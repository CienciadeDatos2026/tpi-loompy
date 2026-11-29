"""Utilidades compartidas del medallion."""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from src.parse import barrio_norm, parse_fecha_serie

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


def _json(valor):
    if isinstance(valor, (pd.Timestamp, datetime)):
        return valor.isoformat()
    if hasattr(valor, "item"):
        return valor.item()
    raise TypeError(type(valor))
