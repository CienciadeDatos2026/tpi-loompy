"""Sugerencia de precio para una captación nueva. La usa el agente y Streamlit."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from src.config import ALERTA_DESVIO, ARTIFACTS, PUBLISHED, ROOT
from src.features import indicadores_texto
from src.geo import distancias_metros
from src.train import MODELO_DIR, SERVICIO, _predecir

_ESTADO = None
_LOOKUP = None


def sugerir(
    barrio: str,
    tipologia: str,
    metros: float,
    ambientes: float | None = None,
    dormitorios: float | None = None,
    banos: float | None = None,
    metros_cubiertos: float | None = None,
    precio_dueno: float | None = None,
    descripcion: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> dict:
    estado = _cargar_estado()
    lookup = _cargar_lookup()
    fila_lookup = _fila_lookup(lookup, barrio, tipologia)
    if lat is None and fila_lookup is not None and pd.notna(fila_lookup.get("lat")):
        lat = float(fila_lookup["lat"])
        lon = float(fila_lookup["lon"])
    cubiertos = metros_cubiertos if metros_cubiertos else None
    ratio = (cubiertos / metros) if cubiertos and metros else np.nan
    fila = {
        "barrio": barrio,
        "tipologia": tipologia,
        "ambientes": ambientes,
        "dormitorios": dormitorios,
        "banos": banos,
        "m2_totales": metros,
        "m2_cubiertos": cubiertos if cubiertos else np.nan,
        "superficie_usable": metros,
        "ratio_cubierta": ratio,
        "lat": lat,
        "lon": lon,
        "dist_subte_m": _distancia(lat, lon, "subte"),
        "dist_verde_m": _distancia(lat, lon, "verdes"),
        "indice_delito": None if fila_lookup is None else fila_lookup.get("indice_delito"),
        "comparable_usd_m2": None if fila_lookup is None else fila_lookup.get("comparable_usd_m2"),
        "comparable_n": None if fila_lookup is None else fila_lookup.get("comparable_n"),
        "titulo": "",
        "descripcion": descripcion or "",
    }
    frame = pd.DataFrame([fila])
    if estado.get("usa_texto"):
        from src.nlp import predecir_texto
        usd_m2 = float(predecir_texto(estado, frame)[0])
    else:
        usd_m2 = float(_predecir(estado, frame)[0])
    if not np.isfinite(usd_m2) or usd_m2 <= 0:
        usd_m2 = float(fila["comparable_usd_m2"] or 0)
    piso, techo = _rango(estado, barrio, usd_m2)
    total = usd_m2 * float(metros)
    techo_total = techo * float(metros)
    pedido = float(precio_dueno) if precio_dueno else None
    desvio = None
    if pedido and total:
        desvio = (pedido - total) / total
    alerta = bool(pedido and techo_total and pedido > techo_total * (1 + ALERTA_DESVIO))
    return {
        "barrio": barrio,
        "tipologia": tipologia,
        "metros": float(metros),
        "usd_m2": round(usd_m2, 1),
        "precio_sugerido": round(total, 0),
        "piso": round(piso * float(metros), 0),
        "techo": round(techo * float(metros), 0),
        "usd_m2_piso": round(piso, 1),
        "usd_m2_techo": round(techo, 1),
        "precio_dueno": pedido,
        "desvio_vs_dueno": None if desvio is None else round(desvio, 3),
        "comparable_usd_m2": None if fila["comparable_usd_m2"] is None or pd.isna(fila["comparable_usd_m2"]) else round(float(fila["comparable_usd_m2"]), 1),
        "comparable_n": None if fila["comparable_n"] is None or pd.isna(fila["comparable_n"]) else int(fila["comparable_n"]),
        "dist_subte_m": None if fila["dist_subte_m"] is None or not np.isfinite(fila["dist_subte_m"]) else round(float(fila["dist_subte_m"])),
        "dist_verde_m": None if fila["dist_verde_m"] is None or not np.isfinite(fila["dist_verde_m"]) else round(float(fila["dist_verde_m"])),
        "indice_delito": None if fila["indice_delito"] is None or pd.isna(fila["indice_delito"]) else round(float(fila["indice_delito"]), 2),
        "alerta_sobreprecio": alerta,
        "familia": estado.get("familia"),
    }


def _rango(estado: dict, barrio: str, usd_m2: float) -> tuple[float, float]:
    banda = (estado.get("residuales_barrio") or {}).get(barrio) or estado.get("residual_global") or [-0.1 * usd_m2, 0.1 * usd_m2]
    piso = max(usd_m2 + float(banda[0]), usd_m2 * 0.5)
    techo = usd_m2 + float(banda[1])
    if techo <= piso:
        techo = piso * 1.1
    return piso, techo


def _cargar_estado() -> dict:
    global _ESTADO
    if _ESTADO is not None:
        return _ESTADO
    from pathlib import Path
    import joblib
    ruta = MODELO_DIR / "modelo.joblib"
    if SERVICIO.exists():
        info = json.loads(SERVICIO.read_text(encoding="utf-8"))
        ruta_cfg = info.get("ruta")
        if ruta_cfg:
            candidata = Path(ruta_cfg)
            if not candidata.is_absolute():
                candidata = ROOT / candidata
            ruta = candidata
    if not Path_exists(ruta):
        raise FileNotFoundError("No hay modelo entrenado. Corré python -m src.train")
    _ESTADO = joblib.load(ruta)
    return _ESTADO


def recargar():
    global _ESTADO, _LOOKUP
    _ESTADO = None
    _LOOKUP = None


def _cargar_lookup() -> pd.DataFrame:
    global _LOOKUP
    if _LOOKUP is not None:
        return _LOOKUP
    ruta = PUBLISHED / "lookup_tasador.parquet"
    if not ruta.exists():
        _LOOKUP = pd.DataFrame()
        return _LOOKUP
    _LOOKUP = pd.read_parquet(ruta)
    return _LOOKUP


def _fila_lookup(lookup: pd.DataFrame, barrio: str, tipologia: str):
    if lookup.empty:
        return None
    mascara = (lookup["barrio"] == barrio) & (lookup["tipologia"] == tipologia)
    if not mascara.any():
        mascara = lookup["barrio"] == barrio
    if not mascara.any():
        return None
    return lookup.loc[mascara].iloc[0]


def _distancia(lat, lon, cual: str):
    if lat is None or lon is None:
        return np.nan
    from src.external import cargar_subte, cargar_verdes
    destinos = cargar_subte() if cual == "subte" else cargar_verdes()
    return float(distancias_metros([lat], [lon], destinos)[0])


def Path_exists(ruta) -> bool:
    from pathlib import Path
    return Path(ruta).exists()
