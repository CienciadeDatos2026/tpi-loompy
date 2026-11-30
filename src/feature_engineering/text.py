"""Limpieza HTML, normalización Unicode e indicadores léxicos de dominio (Vajjala et al., caps. 2–3)."""

from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup

# Stop words en español + boilerplate inmobiliario sin señal de precio (Cap. 2, p. 48).
STOPWORDS_ES: list[str] = sorted({
    # Artículos, preposiciones, pronombres y conectores frecuentes
    "a", "al", "algo", "algunas", "algunos", "ante", "antes", "aquel", "aquella", "aquellas",
    "aquellos", "aqui", "asi", "aun", "aunque", "bajo", "bien", "cada", "casi", "como", "con",
    "contra", "cual", "cuales", "cuando", "cuanto", "de", "del", "desde", "donde", "dos", "e",
    "el", "ella", "ellas", "ello", "ellos", "en", "entre", "era", "eran", "es", "esa", "esas",
    "ese", "eso", "esos", "esta", "estaba", "estado", "estan", "estar", "estas", "este", "esto",
    "estos", "fue", "fueron", "ha", "haber", "habia", "hace", "hacen", "hacia", "hasta", "hay",
    "la", "las", "le", "les", "lo", "los", "mas", "me", "mi", "mis", "mucho", "muchos", "muy",
    "nada", "ni", "no", "nos", "nosotros", "nuestra", "nuestro", "o", "otra", "otras", "otro",
    "otros", "para", "pero", "poco", "por", "porque", "puede", "pueden", "que", "quien", "se",
    "sea", "segun", "ser", "si", "sido", "siempre", "sin", "sobre", "solo", "son", "su", "sus",
    "tambien", "tan", "tanto", "te", "tendria", "tener", "tiene", "tienen", "toda", "todas",
    "todo", "todos", "tu", "un", "una", "unas", "uno", "unos", "usted", "ustedes", "va", "van",
    "ya", "y",
    # Boilerplate del portal/inmobiliarias (no diferencia USD/m²)
    "caba", "capital", "federal", "buenos", "aires", "argentina", "venta", "propiedad",
    "inmueble", "ubicado", "ubicada", "inmobiliaria", "consultar", "consultas", "consulta",
    "contacto", "whatsapp", "telefono", "mail", "email", "visita", "visitas", "horarios",
    "comercializacion", "corredor", "matricula", "cucicba", "ley", "medidas", "aproximadas",
    "expresadas", "caracter", "orientativo", "fotos", "no", "vinculantes", "aviso",
})

# Abreviaturas frecuentes en avisos de CABA (normalización de texto, Cap. 2, p. 51).
_ABREVIATURAS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bmts2?\b|\bm2\b|\bmetros\s+cuadrados\b"), " m2 "),
    (re.compile(r"\bambs?\b"), " ambientes "),
    (re.compile(r"\bdorms?\b"), " dormitorios "),
    (re.compile(r"\bcfte\b|\bctrafrente\b"), " contrafrente "),
    (re.compile(r"\bfte\b"), " frente "),
    (re.compile(r"\bpb\b"), " planta baja "),
    (re.compile(r"\bexp\b"), " expensas "),
    (re.compile(r"\bdpto\b|\bdepto\b"), " departamento "),
    (re.compile(r"\bprof\b"), " profesional "),
    (re.compile(r"\bcred\b"), " credito "),
)

_RE_URL = re.compile(r"https?://\S+|www\.\S+")
_RE_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_RE_TELEFONO = re.compile(r"\b(?:\+?54\s*9?\s*)?(?:11|15)?[\s.-]*\d{4}[\s.-]*\d{4}\b")
_RE_NO_ALNUM = re.compile(r"[^a-z0-9\s]")
_RE_ESPACIOS = re.compile(r"\s+")

# Features handcrafted de dominio inmobiliario (Vajjala et al., Cap. 3, pp. 104–106).
# Todos los patrones se evalúan sobre texto ya normalizado (minúsculas y sin acentos).
_PATRONES_TEXTO: dict[str, str] = {
    # Originales (ahora normalizados para matchear con o sin tildes)
    "txt_a_estrenar": r"\ba\s+estrenar\b|\bestrenar\b|\bpozo\b",
    "txt_luminoso": r"luminos|muy\s+buena\s+luz|sol\s+todo\s+el\s+dia",
    "txt_apto_credito": r"apto\s+credito|apta\s+credito|credito\s+hipotecario",
    "txt_refaccion": r"reciclad|refaccionad|\ba\s+nuevo\b|hecho\s+a\s+nuevo",
    "txt_amenities": r"pileta|piscina|\bsum\b|parrilla|gimnasio|\bgym\b|laundry|solarium|sauna|coworking",
    "txt_cochera": r"cochera|garage|espacio\s+guardacoche",
    "txt_balcon": r"\bbalcon\b",
    # Señales negativas de estado / disposición
    "txt_a_reciclar": r"\ba\s+(?:reciclar|refaccionar|modernizar|actualizar)\b|para\s+(?:reciclar|refaccionar)|estado\s+original|\bde\s+epoca\b",
    "txt_interno": r"\binterno\b|sin\s+ascensor|por\s+escalera",
    # Señales positivas de categoría y atributos
    "txt_impecable": r"impecable|categoria|de\s+lujo|premium|alta\s+gama|excelente\s+estado",
    "txt_piso_alto_vista": r"piso\s+alto|vista\s+(?:abierta|panoramica|al\s+rio|al\s+parque|despejada)",
    "txt_terraza_patio": r"\bterraza\b|\bpatio\b|\bjardin\b|balcon\s+terraza",
    "txt_seguridad": r"seguridad\s*24|vigilancia|totem\s+de\s+seguridad|control\s+de\s+acceso",
    "txt_suite_vestidor": r"\bsuite\b|\bvestidor\b|\btoilette\b|dependencia",
    "txt_baulera": r"\bbaulera\b",
    "txt_apto_profesional": r"apto\s+profesional|apta\s+profesional",
    "txt_bajas_expensas": r"sin\s+expensas|bajas\s+expensas|expensas\s+bajas",
}


def normalizar_unicode(texto: str) -> str:
    """Descompone caracteres Unicode (NFKD) y elimina diacríticos para unificar acentos y ñ."""
    descompuesto = unicodedata.normalize("NFKD", texto)
    return "".join(ch for ch in descompuesto if unicodedata.category(ch) != "Mn")


def limpiar_texto_unitario(valor) -> str:
    """Limpia HTML, URLs, contactos, acentos y abreviaturas de un único texto."""
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return ""
    bruto = str(valor)
    if "<" in bruto or "&" in bruto:
        texto = BeautifulSoup(bruto, "html.parser").get_text(" ")
    else:
        texto = bruto
    texto = normalizar_unicode(texto.lower())
    texto = _RE_URL.sub(" ", texto)
    texto = _RE_EMAIL.sub(" ", texto)
    texto = _RE_TELEFONO.sub(" ", texto)
    texto = _RE_NO_ALNUM.sub(" ", texto)
    for patron, reemplazo in _ABREVIATURAS:
        texto = patron.sub(reemplazo, texto)
    return _RE_ESPACIOS.sub(" ", texto).strip()


def limpiar_html(serie: pd.Series) -> pd.Series:
    """Aplica extracción HTML y normalización Unicode/léxica a una serie de textos."""
    return pd.Series(serie).fillna("").map(limpiar_texto_unitario)


def indicadores_texto(serie: pd.Series, ya_limpio: bool = False) -> pd.DataFrame:
    """Extrae indicadores léxicos de dominio + señales estructurales del aviso."""
    limpio = pd.Series(serie).fillna("").astype(str) if ya_limpio else limpiar_html(serie)
    columnas: dict[str, pd.Series] = {}
    for nombre, patron in _PATRONES_TEXTO.items():
        columnas[nombre] = limpio.str.contains(patron, regex=True).astype(float)
    longitud = limpio.str.len().astype(float)
    palabras = limpio.str.split().str.len().astype(float)
    columnas["txt_log_len"] = np.log1p(longitud)
    columnas["txt_log_palabras"] = np.log1p(palabras)
    columnas["txt_tiene_descripcion"] = (longitud >= 20).astype(float)
    return pd.DataFrame(columnas, index=limpio.index)
