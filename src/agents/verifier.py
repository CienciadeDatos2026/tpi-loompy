"""Guardrails de alcance (CABA · Venta · Depto/PH/Casa) y verificación de Groundedness."""

from __future__ import annotations

import json
import re
from typing import Any

# Jurisdicciones explícitamente fuera de CABA
_FUERA_DE_CABA = [
    "córdoba", "cordoba", "rosario", "mendoza", "salta", "tucumán", "tucuman",
    "mar del plata", "la plata", "bariloche", "neuquén", "neuquen", "resistencia",
    "corrientes", "santa fe", "posadas", "misiones", "chaco", "formosa",
    "tigre", "nordelta", "san isidro", "vicente lópez", "vicente lopez",
    "olivos", "martínez", "martinez", "pilar", "escobar", "quilmes",
    "avellaneda", "lanús", "lanus", "lomas de zamora", "morón", "moron",
    "ramos mejía", "ramos mejia", "castelar", "ituzaingó", "ituzaingo",
    "banfield", "adrogué", "adrogue", "berazategui", "florencio varela",
    "san martín", "san martin", "tres de febrero", "la matanza", "ezeiza",
    "canning", "gba", "gran buenos aires", "zona norte", "zona sur", "zona oeste",
    "provincia de buenos aires", "interior del país", "interior del pais",
    "montevideo", "madrid", "miami", "uruguay", "chile",
]

_OPERACION_PROHIBIDA = [
    r"\balquil\w*\b",
    r"\brenta mensual\b",
    r"\btemporario\b",
    r"\bairbnb\b",
    r"\bexpensas de alquiler\b",
]

_TIPOLOGIA_PROHIBIDA = [
    r"\blocal comercial\b",
    r"\blocales comerciales\b",
    r"\boficina(s)?\b",
    r"\bgalp[oó]n(es)?\b",
    r"\bdep[oó]sito(s)?\b",
    r"\bterreno(s)?\b",
    r"\blote(s)?\b",
    r"\bcampo(s)?\b",
    r"\bfondo de comercio\b",
    r"\bcochera suelta\b",
]

# Preguntas meta sobre el manual/reglas no deben bloquearse aunque mencionen "alquiler" o "NEA"
_INDICADORES_PREGUNTA_MANUAL = (
    "manual",
    "regla",
    "alcance",
    "prohibid",
    "no se puede",
    "no se pueden",
    "por qué no",
    "por que no",
    "cuándo se usa",
    "cuando se usa",
    "protocolo",
)

# Nombres que también son calles/avenidas muy conocidas dentro de CABA
_CALLES_PORTENAS_AMBIGUAS = {
    "santa fe", "córdoba", "cordoba", "corrientes", "mendoza", "salta",
    "tucumán", "tucuman", "la plata", "san martín", "san martin",
    "neuquén", "neuquen", "rosario", "misiones", "avellaneda",
    "quilmes", "lanús", "lanus", "olivos", "olavarria",
}

_BARRIOS_CABA_RE = re.compile(
    r"\b(caba|capital federal|ciudad de buenos aires|palermo|belgrano|caballito|recoleta|"
    r"almagro|villa urquiza|villa crespo|flores|n[úu][ñn]ez|colegiales|san telmo|"
    r"puerto madero|retiro|balvanera|barracas|boedo|chacarita|coghlan|constituci[oó]n|"
    r"devoto|floresta|liniers|mataderos|monserrat|parque chacabuco|parque patricios|"
    r"paternal|saavedra|san crist[oó]bal|san nicol[aá]s|villa del parque|villa luro|"
    r"villa lugano|villa ort[úu]zar|villa pueyrred[oó]n|villa santa rita|la boca|"
    r"las ca[ñn]itas|barrio norte|abasto|once|congreso|microcentro|tribunales)\b",
    re.IGNORECASE,
)


def _es_calle_en_caba(texto: str, lugar: str) -> bool:
    """Detecta si un nombre de provincia/ciudad está usado como calle/avenida porteña (ej. Av. Santa Fe 3200)."""
    if lugar not in _CALLES_PORTENAS_AMBIGUAS:
        return False
    esc = re.escape(lugar)
    # Precedido por av/avenida/calle/esquina/plaza/parque o seguido de altura numérica
    if re.search(rf"\b(?:av\.?|avenida|calle|pje\.?|pasaje|plaza|parque|esq\.?|esquina)\s+{esc}\b", texto, re.IGNORECASE):
        return True
    if re.search(rf"\b{esc}\s+(?:al\s+)?\d{{2,5}}\b", texto, re.IGNORECASE):
        return True
    # Si la consulta ya ubica explícitamente el inmueble en CABA o un barrio porteño
    if _BARRIOS_CABA_RE.search(texto):
        return True
    return False


def verificar_alcance(pregunta: str) -> dict[str, Any]:
    """Pre-check determinista: bloquea pedidos fuera de CABA, fuera de Venta o fuera de Depto/PH/Casa."""
    q = (pregunta or "").strip().lower()
    if not q:
        return {"en_alcance": True, "motivo": None, "respuesta_abstencion": None}

    # Si pregunta por las reglas o el alcance del manual, dejar que responda RAG
    if any(tok in q for tok in _INDICADORES_PREGUNTA_MANUAL):
        return {"en_alcance": True, "motivo": None, "respuesta_abstencion": None}

    # 1) Jurisdicción fuera de CABA
    for lugar in _FUERA_DE_CABA:
        patron = r"\b" + re.escape(lugar) + r"\b"
        if re.search(patron, q):
            if _es_calle_en_caba(q, lugar):
                continue
            return {
                "en_alcance": False,
                "categoria": "jurisdiccion",
                "motivo": f"Ubicación fuera de CABA ({lugar.title()})",
                "respuesta_abstencion": (
                    f"No puedo tasar ni consultar precios para **{lugar.title()}** porque está fuera del alcance de LoomPy. "
                    "Esta herramienta opera exclusivamente para operaciones de **Venta** de **Departamentos, PH y Casas en CABA (Capital Federal)** "
                    "*(Manual de tasación, sección 10 · Alcance)*."
                ),
            }

    # 2) Operación distinta de Venta (alquileres)
    for patron in _OPERACION_PROHIBIDA:
        if re.search(patron, q):
            return {
                "en_alcance": False,
                "categoria": "operacion",
                "motivo": "Operación fuera de alcance (Alquiler)",
                "respuesta_abstencion": (
                    "No puedo estimar valores de **alquiler** ni alquiler temporario. "
                    "LoomPy está entrenado y validado únicamente para **operaciones de Venta en CABA** "
                    "(Departamentos, PH y Casas) *(Manual de tasación, secciones 2 y 10)*."
                ),
            }

    # 3) Tipología no habitacional
    for patron in _TIPOLOGIA_PROHIBIDA:
        m = re.search(patron, q)
        if m:
            termino = m.group(0)
            return {
                "en_alcance": False,
                "categoria": "tipologia",
                "motivo": f"Tipología fuera de alcance ({termino})",
                "respuesta_abstencion": (
                    f"No puedo sugerir precios para **{termino}** porque esa tipología no está incluida en el modelo. "
                    "El alcance vigente de LoomPy cubre únicamente **Departamento, PH y Casa** en **Venta dentro de CABA** "
                    "*(Manual de tasación, sección 10)*."
                ),
            }

    return {"en_alcance": True, "motivo": None, "respuesta_abstencion": None}


def verificar_respuesta(
    respuesta: str,
    registro_salidas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Post-check de Groundedness (sin loop de SQL): valida consistencia con salidas de herramientas y citas RAG."""
    texto = (respuesta or "").strip()
    notas: list[str] = []
    ajustes_aplicados: list[str] = []
    herramientas = [r.get("herramienta") for r in registro_salidas]
    verificado = True

    # 1) Chequeo de citas RAG cuando se consultó el manual (sin ensuciar con códigos internos)
    for reg in registro_salidas:
        if reg.get("herramienta") != "consultar_manual":
            continue
        carga = _parsear_dict(reg.get("salida"))
        citas = carga.get("citas") or []
        ids_citas = [str(c.get("id")) for c in citas if c.get("id")]
        titulos = [str(c.get("titulo") or "").strip() for c in citas if c.get("titulo")]
        nombra_fuente = "manual" in texto.lower() or any(t.lower() in texto.lower() for t in titulos if t)
        if (ids_citas or titulos) and not nombra_fuente:
            ref_humana = ", ".join(dict.fromkeys(t for t in titulos if t)) or "Manual de tasación"
            texto += f"\n\n*Referencia: Manual de tasación ({ref_humana}).*"
            ajustes_aplicados.append("Se anexó referencia al manual de tasación.")
            notas.append(f"Sección del manual verificada: {ref_humana}.")

    # 2) Chequeo de coherencia numérica contra sugerir_precio (ML)
    sugerencias = [
        _parsear_dict(r.get("salida"))
        for r in registro_salidas
        if r.get("herramienta") == "sugerir_precio"
    ]
    sugerencias = [s for s in sugerencias if s.get("precio_sugerido")]
    if sugerencias:
        ultima = sugerencias[-1]
        esperado = float(ultima["precio_sugerido"])
        numeros_respuesta = _extraer_montos_usd(texto)
        coincide = any(abs(n - esperado) / max(esperado, 1.0) <= 0.03 for n in numeros_respuesta)
        if not coincide and numeros_respuesta:
            verificado = False
            notas.append(
                f"Diferencia detectada respecto a la salida ML (esperado USD {esperado:,.0f}). "
                "Se anexa la referencia exacta del modelo."
            )
            texto += (
                f"\n\n*Verificación ML exacta: precio sugerido **USD {esperado:,.0f}** "
                f"({float(ultima.get('usd_m2', 0)):,.0f} USD/m², rango USD {float(ultima.get('piso', 0)):,.0f} – "
                f"USD {float(ultima.get('techo', 0)):,.0f}).*"
            )
            ajustes_aplicados.append("Se reforzó la cifra exacta devuelta por el modelo ML.")
        else:
            notas.append(f"Cifra ML verificada contra herramienta (USD {esperado:,.0f}).")

        # Verificar que si hubo alerta_sobreprecio=True, se haya registrado alerta o se mencione claramente
        if ultima.get("alerta_sobreprecio") and "proponer_alerta" not in herramientas:
            notas.append("El desvío superó el 15% del techo sin herramienta de alerta invocada.")

    # 3) Chequeo de groundedness si no se ejecutó ninguna herramienta pero hay montos en USD
    if not registro_salidas and _extraer_montos_usd(texto):
        verificado = False
        notas.append("La respuesta menciona montos en USD sin haber consultado ninguna herramienta de datos.")

    if not notas:
        notas.append("Respuesta consistente con las herramientas ejecutadas.")

    return {
        "verificado": verificado,
        "notas": notas,
        "ajustes": ajustes_aplicados,
        "respuesta_verificada": texto,
    }


def _parsear_dict(valor: Any) -> dict[str, Any]:
    if isinstance(valor, dict):
        return valor
    if isinstance(valor, str):
        try:
            cargado = json.loads(valor)
            if isinstance(cargado, dict):
                return cargado
        except Exception:
            return {}
    return {}


def _extraer_montos_usd(texto: str) -> list[float]:
    """Extrae números grandes (precios en USD) escritos con punto, coma o espacio fino."""
    encontrados: list[float] = []
    # Captura patrones como 268.180, 268,180, 268 180, 268180 o 268k
    for m in re.finditer(r"(?:usd|u\$s|\$)\s*(\d{2,3}(?:[.,\s\u202f]\d{3})+|\d{5,7}|\d{2,4}\s*k)\b", texto, re.IGNORECASE):
        bruto = m.group(1).lower().strip()
        if bruto.endswith("k"):
            try:
                encontrados.append(float(bruto[:-1].strip().replace(",", ".")) * 1000.0)
            except ValueError:
                pass
            continue
        limpio = re.sub(r"[.,\s\u202f]", "", bruto)
        if limpio.isdigit():
            encontrados.append(float(limpio))
    return encontrados
