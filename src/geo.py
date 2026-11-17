"""Distancias a subte y a espacios verdes. Las usa el pipeline y el tasador."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree

_RADIO_TIERRA_M = 6_371_000.0


def distancias_metros(origen_lat, origen_lon, destinos: pd.DataFrame) -> np.ndarray:
    """Metros al destino más cercano. NaN si el origen no tiene coordenada o no hay destinos."""
    n = len(origen_lat)
    vacio = np.full(n, np.nan)
    if destinos is None or destinos.empty:
        return vacio
    dest = destinos.dropna(subset=["lat", "lon"])
    if dest.empty:
        return vacio
    lat = pd.to_numeric(pd.Series(origen_lat), errors="coerce").to_numpy(dtype=float)
    lon = pd.to_numeric(pd.Series(origen_lon), errors="coerce").to_numpy(dtype=float)
    validos = np.isfinite(lat) & np.isfinite(lon)
    if not validos.any():
        return vacio
    arbol = BallTree(np.radians(dest[["lat", "lon"]].to_numpy(dtype=float)), metric="haversine")
    distancias, _ = arbol.query(np.radians(np.column_stack([lat[validos], lon[validos]])), k=1)
    vacio[validos] = distancias[:, 0] * _RADIO_TIERRA_M
    return vacio
