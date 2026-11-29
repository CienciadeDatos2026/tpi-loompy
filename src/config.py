"""Rutas y umbrales del laboratorio. Un solo lugar para que notebooks y la app coincidan."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "0-raw"
BRONZE = ROOT / "data" / "1-bronze"
SILVER = ROOT / "data" / "2-silver"
GOLD = ROOT / "data" / "3-gold"
STAGING = GOLD / "_staging"
PUBLISHED = GOLD / "publicado"
QUARANTINE = SILVER / "cuarentena"
EXTERNOS = RAW / "externos"
ARTIFACTS = ROOT / "artifacts"
DOCS_INTERNO = ROOT / "docs" / "interno"
DOCS_REFERENCIA = ROOT / "docs" / "referencia"

CATALOGO = RAW / "catalogo_avisos.csv"
HISTORIAL = RAW / "historial_publicacion.csv"
CRM = RAW / "crm_properati.sqlite"
FEED_DIR = RAW / "feed_inmobiliarias"
NEA_XLSX = RAW / "red_nea" / "avisos_red_nea.xlsx"

SURFACE_MIN = 12.0
SURFACE_MAX = 1000.0
CUBIERTA_HOLGURA = 1.05
NULL_RATE_MAX = 0.02
DUPLICATE_RATE_MAX = 0.45
MIN_FILAS_GOLD = 1000
VENTANA_MESES = 6
ALERTA_DESVIO = 0.15
TIPOS_HABITACIONALES = ("Departamento", "PH", "Casa")
CIUDAD = "Capital Federal"
OPERACION_OBJETIVO = "Venta"

# Percentiles del propio recorte. Se calibran al correr el pipeline.
PERCENTIL_BAJO = 0.01
PERCENTIL_ALTO = 0.99

SUBTE_URL = (
    "https://cdn.buenosaires.gob.ar/datosabiertos/datasets/"
    "sbase/subte-estaciones/estaciones_de_subte.csv"
)
VERDES_URL = (
    "https://cdn.buenosaires.gob.ar/datosabiertos/datasets/"
    "secretaria-de-desarrollo-urbano/espacios-verdes/espacios-verdes-catastrales.csv"
)
DELITOS_URLS = [
    "https://cdn.buenosaires.gob.ar/datosabiertos/datasets/"
    "ministerio-de-justicia-y-seguridad/delitos/delitos_2025.csv",
    "https://cdn.buenosaires.gob.ar/datosabiertos/datasets/"
    "ministerio-de-justicia-y-seguridad/delitos/delitos_2026.csv",
]
BCRA_URL = "https://api.bcra.gob.ar/estadisticascambiarias/v1.0/Cotizaciones/USD"
VERDE_M2_MIN = 10_000.0

GROQ_MODEL_DEFAULT = "openai/gpt-oss-120b"


def groq_api_key() -> str | None:
    cargar_env()
    valor = os.environ.get("GROQ_API_KEY", "").strip()
    return valor or None


def groq_model() -> str:
    cargar_env()
    return os.environ.get("GROQ_MODEL", GROQ_MODEL_DEFAULT).strip() or GROQ_MODEL_DEFAULT


def cargar_env() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for linea in env.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))
