"""Geocodificación precisa exclusiva de CABA (USIG GCBA + Gold publicado) y búsqueda de comparables cercanos."""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
import requests

from src.config import PUBLISHED

# Caja geográfica estricta de la Ciudad Autónoma de Buenos Aires (CABA)
CABA_CENTER = (-34.6037, -58.4316)
CABA_BOUNDS = ((-34.706, -58.532), (-34.526, -58.335))
USIG_URL = "https://servicios.usig.buenosaires.gob.ar/normalizar/"

_RADIO_TIERRA_M = 6_371_000.0
_CACHE_GOLD: pd.DataFrame | None = None
_CACHE_LOOKUP: pd.DataFrame | None = None


def en_caba(lat: float | None, lon: float | None) -> bool:
    if lat is None or lon is None:
        return False
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(la) and math.isfinite(lo)):
        return False
    (lat_min, lon_min), (lat_max, lon_max) = CABA_BOUNDS
    return lat_min <= la <= lat_max and lon_min <= lo <= lon_max


def _norm(texto: str | None) -> str:
    if not texto:
        return ""
    reemplazos = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
    return str(texto).strip().translate(reemplazos).lower()


def _cargar_lookup() -> pd.DataFrame:
    global _CACHE_LOOKUP
    if _CACHE_LOOKUP is not None:
        return _CACHE_LOOKUP
    ruta = PUBLISHED / "lookup_tasador.parquet"
    if not ruta.exists():
        _CACHE_LOOKUP = pd.DataFrame()
        return _CACHE_LOOKUP
    df = pd.read_parquet(ruta)
    df["_barrio_norm"] = df["barrio"].map(_norm)
    _CACHE_LOOKUP = df
    return _CACHE_LOOKUP


def _cargar_gold_geo() -> pd.DataFrame:
    global _CACHE_GOLD
    if _CACHE_GOLD is not None:
        return _CACHE_GOLD
    ruta = PUBLISHED / "gold_captaciones.parquet"
    if not ruta.exists():
        _CACHE_GOLD = pd.DataFrame()
        return _CACHE_GOLD
    cols = [
        "id_captacion", "barrio", "tipologia", "ambientes", "superficie_usable",
        "usd_m2_tasacion", "tasacion_usd", "precio_publicacion_usd",
        "lat", "lon", "dist_subte_m", "dist_verde_m", "fecha_captacion",
    ]
    df = pd.read_parquet(ruta, columns=[c for c in cols])
    df = df.dropna(subset=["lat", "lon"]).copy()
    mask = (
        (df["lat"] >= CABA_BOUNDS[0][0]) & (df["lat"] <= CABA_BOUNDS[1][0]) &
        (df["lon"] >= CABA_BOUNDS[0][1]) & (df["lon"] <= CABA_BOUNDS[1][1])
    )
    df = df.loc[mask].copy()
    df["_barrio_norm"] = df["barrio"].map(_norm)
    _CACHE_GOLD = df
    return _CACHE_GOLD


@lru_cache(maxsize=128)
def _consultar_usig(direccion_limpia: str) -> dict[str, Any] | None:
    """Consulta el normalizador oficial de direcciones del GCBA (solo CABA, gratuito, sin API key)."""
    if not direccion_limpia:
        return None
    try:
        resp = requests.get(
            USIG_URL,
            params={"direccion": direccion_limpia, "geocodificar": "TRUE", "maxOptions": 3},
            timeout=2.8,
            headers={"User-Agent": "loompy-tpi/1.0"},
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return None

    candidatos = data.get("direccionesNormalizadas") or []
    for item in candidatos:
        partido = _norm(item.get("nombre_partido") or item.get("cod_partido"))
        # Aceptar únicamente CABA
        if partido and partido not in ("caba", "capital federal", "ciudad autonoma de buenos aires"):
            continue
        coords = item.get("coordenadas") or {}
        lon = coords.get("x")
        lat = coords.get("y")
        if lat is None or lon is None:
            continue
        try:
            lat_f, lon_f = float(lat), float(lon)
        except (TypeError, ValueError):
            continue
        if en_caba(lat_f, lon_f):
            return {
                "lat": lat_f,
                "lon": lon_f,
                "direccion_normalizada": item.get("direccion") or direccion_limpia,
                "precision": "exacta",
                "fuente_geo": "usig_gcba",
            }
    return None


def centroide_barrio(barrio: str, tipologia: str | None = None) -> tuple[float, float] | None:
    """Obtiene coordenadas medianas reales de un barrio de CABA desde lookup_tasador o gold_captaciones."""
    q = _norm(barrio)
    if not q:
        return None
    lookup = _cargar_lookup()
    if not lookup.empty:
        sub = lookup[lookup["_barrio_norm"] == q]
        if tipologia and not sub.empty:
            sub_t = sub[sub["tipologia"].str.lower() == tipologia.lower()]
            if not sub_t.empty:
                sub = sub_t
        if sub.empty:
            sub = lookup[lookup["_barrio_norm"].str.contains(q, regex=False, na=False)]
        if not sub.empty:
            lat = sub["lat"].dropna().median()
            lon = sub["lon"].dropna().median()
            if en_caba(lat, lon):
                return float(lat), float(lon)

    gold = _cargar_gold_geo()
    if not gold.empty:
        sub = gold[gold["_barrio_norm"] == q]
        if sub.empty:
            sub = gold[gold["_barrio_norm"].str.contains(q, regex=False, na=False)]
        if not sub.empty:
            lat = float(sub["lat"].median())
            lon = float(sub["lon"].median())
            if en_caba(lat, lon):
                return lat, lon
    return None


def geocodificar_caba(
    barrio: str | None = None,
    direccion: str | None = None,
    tipologia: str | None = None,
) -> dict[str, Any]:
    """Resuelve coordenadas precisas dentro de CABA (USIG si hay dirección exacta; centroide real si es barrio)."""
    dir_txt = (direccion or "").strip()
    if dir_txt:
        # Si el usuario no puso ", CABA", agregamos contexto para desambiguar solo dentro de CABA
        consulta = dir_txt if "caba" in dir_txt.lower() or "capital" in dir_txt.lower() else f"{dir_txt}, CABA"
        exacto = _consultar_usig(consulta)
        if exacto is None and consulta != dir_txt:
            exacto = _consultar_usig(dir_txt)
        if exacto is not None:
            return exacto

    if barrio:
        coords = centroide_barrio(barrio, tipologia=tipologia)
        if coords is not None:
            return {
                "lat": coords[0],
                "lon": coords[1],
                "direccion_normalizada": f"{barrio}, CABA",
                "precision": "barrio",
                "fuente_geo": "gold_caba",
            }

    return {
        "lat": CABA_CENTER[0],
        "lon": CABA_CENTER[1],
        "direccion_normalizada": "CABA",
        "precision": "ciudad",
        "fuente_geo": "centro_caba",
    }


def _haversine_m(lat1: float, lon1: float, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
    r_lat1 = np.radians(lat1)
    r_lon1 = np.radians(lon1)
    r_lats = np.radians(lats)
    r_lons = np.radians(lons)
    dlat = r_lats - r_lat1
    dlon = r_lons - r_lon1
    a = np.sin(dlat / 2.0) ** 2 + np.cos(r_lat1) * np.cos(r_lats) * np.sin(dlon / 2.0) ** 2
    return 2.0 * _RADIO_TIERRA_M * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def buscar_comparables_cercanos(
    lat: float,
    lon: float,
    barrio: str | None = None,
    tipologia: str | None = None,
    radio_m: float = 900.0,
    limite: int = 14,
) -> list[dict[str, Any]]:
    """Devuelve comparables reales más cercanos en CABA desde gold_captaciones.parquet."""
    if not en_caba(lat, lon):
        return []
    gold = _cargar_gold_geo()
    if gold.empty:
        return []

    sub = gold
    if tipologia:
        sub_t = sub[sub["tipologia"].str.lower() == tipologia.lower()]
        if not sub_t.empty:
            sub = sub_t
    if barrio:
        b_norm = _norm(barrio)
        sub_b = sub[sub["_barrio_norm"] == b_norm]
        if len(sub_b) >= 5:
            sub = sub_b

    dist = _haversine_m(lat, lon, sub["lat"].to_numpy(dtype=float), sub["lon"].to_numpy(dtype=float))
    sub = sub.assign(dist_m=dist)

    cercanos = sub[sub["dist_m"] <= radio_m].sort_values("dist_m")
    if len(cercanos) < 5:
        cercanos = sub.sort_values("dist_m").head(limite * 2)

    # Evitar superponer exactamente el mismo punto varias veces
    cercanos = cercanos.drop_duplicates(subset=["lat", "lon"]).head(limite)

    salida: list[dict[str, Any]] = []
    for row in cercanos.itertuples():
        salida.append({
            "lat": round(float(row.lat), 6),
            "lon": round(float(row.lon), 6),
            "barrio": str(row.barrio),
            "tipologia": str(row.tipologia),
            "ambientes": None if pd.isna(row.ambientes) else int(round(float(row.ambientes))),
            "metros": None if pd.isna(row.superficie_usable) else round(float(row.superficie_usable), 0),
            "usd_m2": None if pd.isna(row.usd_m2_tasacion) else round(float(row.usd_m2_tasacion), 0),
            "precio_usd": None if pd.isna(row.tasacion_usd) else round(float(row.tasacion_usd), 0),
            "dist_m": int(round(float(row.dist_m))),
        })
    return salida


def poi_cercanos(lat: float, lon: float) -> dict[str, dict[str, Any] | None]:
    """Busca la estación de subte y espacio verde más cercanos si existen los caches locales."""
    resultado: dict[str, dict[str, Any] | None] = {"subte": None, "verde": None}
    if not en_caba(lat, lon):
        return resultado
    try:
        from src.external import cargar_subte, cargar_verdes
    except Exception:
        return resultado

    for clave, loader in (("subte", cargar_subte), ("verde", cargar_verdes)):
        try:
            df = loader()
            if df is None or df.empty:
                continue
            df = df.dropna(subset=["lat", "lon"])
            if df.empty:
                continue
            dists = _haversine_m(lat, lon, df["lat"].to_numpy(dtype=float), df["lon"].to_numpy(dtype=float))
            idx = int(np.argmin(dists))
            fila = df.iloc[idx]
            lat_p, lon_p = float(fila["lat"]), float(fila["lon"])
            if en_caba(lat_p, lon_p):
                resultado[clave] = {
                    "nombre": str(fila.get("nombre") or ("Subte" if clave == "subte" else "Espacio verde")),
                    "lat": round(lat_p, 6),
                    "lon": round(lon_p, 6),
                    "dist_m": int(round(float(dists[idx]))),
                }
        except Exception:
            continue
    return resultado


def resolver_barrios_sql(filas: list[dict[str, Any]], limite: int = 18) -> list[dict[str, Any]]:
    """Convierte filas SQL que contengan columna 'barrio' en puntos geolocalizados dentro de CABA."""
    if not filas:
        return []
    primera = filas[0]
    col_barrio = next((k for k in primera.keys() if "barrio" in str(k).lower()), None)
    if not col_barrio:
        return []

    # Elegir la primera columna numérica representativa para el tooltip y radio de burbuja
    col_metrica = None
    for k, v in primera.items():
        if k == col_barrio:
            continue
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            col_metrica = k
            break

    puntos: list[dict[str, Any]] = []
    vistos: set[str] = set()
    for fila in filas:
        barrio = str(fila.get(col_barrio) or "").strip()
        clave = _norm(barrio)
        if not barrio or clave in vistos:
            continue
        coords = centroide_barrio(barrio)
        if coords is None:
            continue
        vistos.add(clave)
        valor = fila.get(col_metrica) if col_metrica else None
        try:
            valor_num = float(valor) if valor is not None else None
        except (TypeError, ValueError):
            valor_num = None
        resumen_cols = {
            str(k): v for k, v in fila.items() if k != col_barrio and v is not None
        }
        puntos.append({
            "barrio": barrio,
            "lat": round(coords[0], 6),
            "lon": round(coords[1], 6),
            "metrica": col_metrica or "",
            "valor": valor_num,
            "detalle": resumen_cols,
        })
        if len(puntos) >= limite:
            break
    return puntos
