"""Descarga y cachea tipo de cambio, subte, espacios verdes y delitos."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import requests

from src.config import (
    BCRA_URL,
    DELITOS_URLS,
    EXTERNOS,
    SUBTE_URL,
    VERDES_URL,
    VERDE_M2_MIN,
)
from src.parse import barrio_norm, parse_fecha_serie, sin_acentos

_SESSION = requests.Session()
_SESSION.headers.update({"User-Agent": "loompy-tpi/1.0"})


def preparar_externos() -> dict:
    EXTERNOS.mkdir(parents=True, exist_ok=True)
    reporte = {
        "cotizacion": _cachear_cotizacion(),
        "subte": _cachear_subte(),
        "verdes": _cachear_verdes(),
        "delitos": _cachear_delitos(),
    }
    return reporte


def _descargar(url: str, destino: Path) -> bool:
    if destino.exists() and destino.stat().st_size > 0:
        return True
    try:
        respuesta = _SESSION.get(url, timeout=120)
        respuesta.raise_for_status()
    except requests.RequestException as exc:
        try:
            respuesta = _SESSION.get(url, timeout=120, verify=False)
            respuesta.raise_for_status()
        except requests.RequestException as exc2:
            print(f"  no se pudo descargar {url}: {exc2}")
            return False
    destino.write_bytes(respuesta.content)
    print(f"  descargado {destino.name} ({destino.stat().st_size} bytes)")
    return True


def _leer_csv(path: Path) -> pd.DataFrame:
    errores = []
    for encoding in ("utf-8", "latin-1"):
        for sep in (",", ";"):
            try:
                return pd.read_csv(path, encoding=encoding, sep=sep, low_memory=False)
            except Exception as exc:
                errores.append(str(exc)[:120])
    raise RuntimeError(f"No se pudo leer {path.name}: {errores[:2]}")


def _cachear_cotizacion() -> str:
    destino = EXTERNOS / "cotizacion_mensual.parquet"
    if destino.exists() and destino.stat().st_size > 0:
        frame = pd.read_parquet(destino)
        if not frame.empty:
            return "cache"
    registros = []
    for anio, mes in _meses(2025, 1, 2026, 7):
        inicio = f"{anio:04d}-{mes:02d}-01"
        if mes == 12:
            fin = f"{anio:04d}-12-31"
        else:
            fin = f"{anio:04d}-{mes + 1:02d}-01"
        url = f"{BCRA_URL}?fechadesde={inicio}&fechahasta={fin}"
        try:
            respuesta = _SESSION.get(url, timeout=40)
            respuesta.raise_for_status()
            payload = respuesta.json()
        except (requests.RequestException, ValueError) as exc:
            print(f"  BCRA {inicio}: {exc}")
            continue
        for item in payload.get("results") or []:
            detalle = item.get("detalle") or []
            if not item.get("fecha") or not detalle:
                continue
            cotizacion = detalle[0].get("tipoCotizacion")
            if cotizacion is None:
                continue
            registros.append({"fecha": item["fecha"], "ars_por_usd": float(cotizacion)})
    if not registros:
        print("  BCRA sin cotizaciones. Los avisos en ARS quedan sin convertir.")
        return "vacio"
    frame = pd.DataFrame(registros)
    frame["fecha"] = pd.to_datetime(frame["fecha"])
    frame["mes"] = frame["fecha"].dt.to_period("M").dt.to_timestamp()
    mensual = frame.groupby("mes", as_index=False)["ars_por_usd"].mean()
    mensual.to_parquet(destino, index=False)
    return f"{len(mensual)} meses"


def _meses(anio_desde, mes_desde, anio_hasta, mes_hasta):
    anio, mes = anio_desde, mes_desde
    while (anio, mes) <= (anio_hasta, mes_hasta):
        yield anio, mes
        mes += 1
        if mes == 13:
            mes = 1
            anio += 1


def _cachear_subte() -> str:
    destino = EXTERNOS / "subte.parquet"
    if destino.exists():
        return "cache"
    crudo = EXTERNOS / "estaciones_de_subte.csv"
    if not _descargar(SUBTE_URL, crudo):
        return "vacio"
    frame = _leer_csv(crudo)
    columnas = {sin_acentos(c).lower(): c for c in frame.columns}
    geometria = None
    for candidata in ("geometry", "geom", "wkt", "punto"):
        if candidata in columnas:
            geometria = columnas[candidata]
            break
    nombre_col = None
    for candidata in ("estacion", "nombre", "name"):
        if candidata in columnas:
            nombre_col = columnas[candidata]
            break
    if geometria is None:
        lat_col = next((columnas[c] for c in ("lat", "latitude", "y") if c in columnas), None)
        lon_col = next((columnas[c] for c in ("lon", "long", "lng", "longitude", "x") if c in columnas), None)
        if lat_col and lon_col:
            out = pd.DataFrame({
                "nombre": frame[nombre_col] if nombre_col else "",
                "lat": pd.to_numeric(frame[lat_col], errors="coerce"),
                "lon": pd.to_numeric(frame[lon_col], errors="coerce"),
            })
        else:
            out = pd.DataFrame(columns=["nombre", "lat", "lon"])
    else:
        coords = frame[geometria].map(_punto_wkt)
        out = pd.DataFrame({
            "nombre": frame[nombre_col] if nombre_col else "",
            "lat": [c[0] if c else None for c in coords],
            "lon": [c[1] if c else None for c in coords],
        })
    out = out.dropna(subset=["lat", "lon"])
    out.to_parquet(destino, index=False)
    return f"{len(out)} estaciones"


def _punto_wkt(valor):
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    numeros = re.findall(r"-?\d+\.\d+", str(valor))
    if len(numeros) < 2:
        return None
    lon, lat = float(numeros[0]), float(numeros[1])
    if abs(lat) > 90 and abs(lon) <= 90:
        lat, lon = lon, lat
    return lat, lon


def _cachear_verdes() -> str:
    destino = EXTERNOS / "verdes.parquet"
    if destino.exists():
        return "cache"
    crudo = EXTERNOS / "espacios_verdes.csv"
    if not _descargar(VERDES_URL, crudo):
        return "vacio"
    frame = _leer_csv(crudo)
    columnas = {sin_acentos(c).lower(): c for c in frame.columns}
    geom_col = next((columnas[c] for c in columnas if "wkt" in c or "geom" in c or "multipolygon" in c), None)
    if geom_col is None:
        for columna in frame.columns:
            muestra = str(frame[columna].dropna().head(1).tolist() or "")
            if "POLYGON" in muestra or "POINT" in muestra:
                geom_col = columna
                break
    m2_col = next((columnas[c] for c in columnas if "superficie" in c or c in {"m2", "area", "shape_area"}), None)
    nombre_col = next((columnas[c] for c in ("nombre", "name", "denominacion") if c in columnas), None)
    if geom_col is None:
        pd.DataFrame(columns=["nombre", "lat", "lon", "m2"]).to_parquet(destino, index=False)
        return "sin_geometria"
    centroides = frame[geom_col].map(_centroide_wkt)
    out = pd.DataFrame({
        "nombre": frame[nombre_col] if nombre_col else "",
        "lat": [c[0] if c else None for c in centroides],
        "lon": [c[1] if c else None for c in centroides],
        "m2": pd.to_numeric(frame[m2_col], errors="coerce") if m2_col else None,
    })
    if m2_col:
        grandes = out["m2"].fillna(0) >= VERDE_M2_MIN
        if grandes.any():
            out = out.loc[grandes]
    out = out.dropna(subset=["lat", "lon"])
    out.to_parquet(destino, index=False)
    return f"{len(out)} espacios"


def _centroide_wkt(valor):
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    numeros = re.findall(r"-?\d+\.\d+", str(valor))
    if len(numeros) < 2:
        return None
    pares = list(zip(numeros[0::2], numeros[1::2]))
    lons = [float(a) for a, _ in pares]
    lats = [float(b) for _, b in pares]
    lat, lon = sum(lats) / len(lats), sum(lons) / len(lons)
    if abs(lat) > 90 and abs(lon) <= 90:
        lat, lon = lon, lat
    return lat, lon


def _cachear_delitos() -> str:
    destino = EXTERNOS / "delitos_mes.parquet"
    if destino.exists():
        return "cache"
    frames = []
    for url in DELITOS_URLS:
        nombre = url.rsplit("/", 1)[-1]
        crudo = EXTERNOS / nombre
        if not _descargar(url, crudo):
            continue
        frame = _leer_csv(crudo)
        frame.columns = [sin_acentos(c).lower().strip() for c in frame.columns]
        if "barrio" not in frame.columns or "fecha" not in frame.columns:
            print(f"  {nombre} sin columnas barrio/fecha: {list(frame.columns)[:12]}")
            continue
        cantidad = frame["cantidad"] if "cantidad" in frame.columns else 1
        trozo = pd.DataFrame({
            "fecha": parse_fecha_serie(frame["fecha"]),
            "barrio_norm": frame["barrio"].map(barrio_norm),
            "cantidad": pd.to_numeric(cantidad, errors="coerce").fillna(1),
        })
        frames.append(trozo.dropna(subset=["fecha"]))
    if not frames:
        return "vacio"
    todo = pd.concat(frames, ignore_index=True)
    todo["mes"] = todo["fecha"].dt.to_period("M").dt.to_timestamp()
    mensual = (
        todo.groupby(["barrio_norm", "mes"], as_index=False)["cantidad"].sum()
    )
    mensual.to_parquet(destino, index=False)
    return f"{len(mensual)} barrio-mes"


def cargar_subte() -> pd.DataFrame:
    path = EXTERNOS / "subte.parquet"
    if not path.exists():
        return pd.DataFrame(columns=["nombre", "lat", "lon"])
    return pd.read_parquet(path)


def cargar_verdes() -> pd.DataFrame:
    path = EXTERNOS / "verdes.parquet"
    if not path.exists():
        return pd.DataFrame(columns=["nombre", "lat", "lon", "m2"])
    return pd.read_parquet(path)


def cargar_cotizacion() -> pd.DataFrame:
    path = EXTERNOS / "cotizacion_mensual.parquet"
    if not path.exists():
        return pd.DataFrame(columns=["mes", "ars_por_usd"])
    frame = pd.read_parquet(path)
    if not frame.empty:
        frame["mes"] = pd.to_datetime(frame["mes"])
    return frame


def cargar_delitos() -> pd.DataFrame:
    path = EXTERNOS / "delitos_mes.parquet"
    if not path.exists():
        return pd.DataFrame(columns=["barrio_norm", "mes", "cantidad"])
    frame = pd.read_parquet(path)
    if not frame.empty:
        frame["mes"] = pd.to_datetime(frame["mes"])
    return frame
