"""Parseo de números y fechas que llegan con formatos distintos según el sistema."""

from __future__ import annotations

import re
import unicodedata

import pandas as pd

_MESES = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9,
    "octubre": 10, "noviembre": 11, "diciembre": 12,
}


def sin_acentos(valor) -> str:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return ""
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip()


def barrio_norm(valor) -> str:
    return sin_acentos(valor).upper()


def parse_numero_ar(valor):
    """Lee montos con punto de miles y coma decimal, o un float ya limpio."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return float(valor)
    texto = str(valor).strip()
    if not texto or texto.lower() in {"nan", "none", "null"}:
        return None
    texto = re.sub(r"[^0-9,.\-]", "", texto)
    if not texto or texto in {"-", ".", ",", "-."}:
        return None
    if "," in texto and "." in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif "," in texto:
        texto = texto.replace(",", ".")
    elif texto.count(".") > 1:
        texto = texto.replace(".", "")
    elif re.fullmatch(r"\d{1,3}\.\d{3}", texto):
        texto = texto.replace(".", "")
    try:
        return float(texto)
    except ValueError:
        return None


def parse_numeros_ar(serie: pd.Series) -> pd.Series:
    return serie.map(parse_numero_ar).astype("float64")


def parse_fecha_serie(serie: pd.Series) -> pd.Series:
    """Acepta ISO, DD/MM/YYYY, '19-jun-2025' y seriales de Excel.

    El día va primero en las fechas con barra. `format='mixed'` las leería al revés.
    """
    texto = serie.astype("string").str.strip()
    resultado = pd.to_datetime(pd.Series(pd.NA, index=serie.index), errors="coerce")
    iso = texto.str.match(r"^\d{4}-\d{2}-\d{2}", na=False)
    if iso.any():
        resultado.loc[iso] = pd.to_datetime(texto.loc[iso].str.slice(0, 10), format="%Y-%m-%d", errors="coerce")
    dmy = texto.str.match(r"^\d{1,2}/\d{1,2}/\d{4}$", na=False)
    if dmy.any():
        resultado.loc[dmy] = pd.to_datetime(texto.loc[dmy], format="%d/%m/%Y", errors="coerce")
    resto = resultado.isna() & texto.notna() & ~texto.str.lower().isin(["", "<na>", "nat", "none", "nan"])
    if resto.any():
        resultado.loc[resto] = pd.to_datetime(texto.loc[resto].map(_parse_fecha_una), errors="coerce")
    return resultado


def _parse_fecha_una(valor: str):
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return pd.NaT
    texto = str(valor).strip()
    if not texto or texto.lower() in {"nat", "none", "nan"}:
        return pd.NaT
    if re.fullmatch(r"\d{5}", texto):
        serial = int(texto)
        if serial > 20000:
            return pd.Timestamp("1899-12-30") + pd.Timedelta(days=serial)
    match = re.fullmatch(r"(\d{1,2})[-/]([A-Za-z]+)[-/](\d{4})", texto)
    if match:
        dia, mes_txt, anio = match.groups()
        mes = _MESES.get(sin_acentos(mes_txt).lower()[:3])
        if mes is None:
            mes = _MESES.get(sin_acentos(mes_txt).lower())
        if mes:
            try:
                return pd.Timestamp(int(anio), mes, int(dia))
            except ValueError:
                return pd.NaT
    match_iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2}).*", texto)
    if match_iso:
        try:
            return pd.Timestamp(texto[:10])
        except ValueError:
            return pd.NaT
    match_dmy = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", texto)
    if match_dmy:
        dia, mes, anio = match_dmy.groups()
        try:
            return pd.Timestamp(int(anio), int(mes), int(dia))
        except ValueError:
            return pd.NaT
    return pd.NaT


def superficie_desde_texto(valor):
    numero = parse_numero_ar(valor)
    return numero


def normalizar_tipologia(valor) -> str | None:
    texto = sin_acentos(valor).lower()
    if not texto:
        return None
    if texto in {"departamento", "depto", "dto", "dpto"}:
        return "Departamento"
    if texto in {"ph", "p.h.", "propiedad horizontal"}:
        return "PH"
    if texto == "casa":
        return "Casa"
    return str(valor).strip() or None


def normalizar_operacion(valor) -> str | None:
    texto = sin_acentos(valor).lower()
    if not texto:
        return None
    if "temporal" in texto:
        return "Alquiler temporal"
    if "alquiler" in texto:
        return "Alquiler"
    if "venta" in texto:
        return "Venta"
    return str(valor).strip()


def normalizar_provincia(valor) -> str | None:
    texto = sin_acentos(valor)
    if not texto:
        return None
    clave = texto.lower()
    if clave in {
        "capital federal",
        "caba",
        "ciudad autonoma de buenos aires",
        "ciudad de buenos aires",
        "capital",
    }:
        return "Capital Federal"
    return texto


def apto_credito_bool(valor) -> bool | None:
    texto = sin_acentos(valor).lower()
    if texto in {"si", "s", "yes", "true", "1"}:
        return True
    if texto in {"no", "n", "false", "0"}:
        return False
    return None
