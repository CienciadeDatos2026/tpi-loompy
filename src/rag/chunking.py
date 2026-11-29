"""Corte del manual: una regla por fragmento, sin partir listas ni oraciones."""

from __future__ import annotations

import re

from src.rag.constantes import LIMITE_FRAGMENTO, SOLAPE_FRAGMENTO
from src.rag.texto import sin_acentos

# Taxonomía fija del manual. El orden importa: la primera coincidencia gana.
_TEMAS_MANUAL = (
    ("datos no se pueden", "datos_prohibidos"),
    ("datos si se usan", "datos_permitidos"),
    ("alerta", "alerta"),
    ("comparables", "comparables"),
    ("leer el rango", "rango"),
    ("calidad", "calidad"),
    ("se aprendio", "modelo"),
    ("cuando se usa", "alcance"),
    ("para que sirve", "alcance"),
    ("alcance", "alcance"),
    ("manual de tasacion", "alcance"),
)


def bloques(texto: str, limite: int = LIMITE_FRAGMENTO, tema_fijo: str | None = None) -> list[dict]:
    """Parte por títulos. Si una sección no entra, sigue por párrafos, ítems u oraciones."""
    partes = [parte.strip() for parte in re.split(r"\n(?=#)", texto) if parte.strip()]
    salida = []
    for parte in partes:
        lineas = parte.splitlines()
        if lineas[0].startswith("#"):
            encabezado = lineas[0].strip()
            titulo = encabezado.lstrip("# ").strip()
            cuerpo = "\n".join(lineas[1:]).strip()
        else:
            encabezado = ""
            titulo = ""
            cuerpo = parte.strip()
        seccion = _normalizar_seccion(titulo) or "intro"
        tema = tema_fijo or _tema_de_seccion(seccion)
        for numero, pedazo in enumerate(_partir_seccion(encabezado, cuerpo, limite), start=1):
            salida.append({
                "titulo": titulo,
                "seccion": seccion,
                "tema": tema,
                "n_fragmento": numero,
                "texto": pedazo,
            })
    return salida


def _partir_seccion(encabezado: str, cuerpo: str, limite: int) -> list[str]:
    completo = f"{encabezado}\n\n{cuerpo}".strip() if encabezado and cuerpo else (encabezado or cuerpo)
    if len(completo) <= limite:
        return [completo]
    presupuesto = limite - (len(encabezado) + 2 if encabezado else 0)
    presupuesto = max(presupuesto, 240)
    pedazos = _empaquetar(_unidades(cuerpo), presupuesto)
    if not pedazos:
        return [completo[:limite].strip()]
    if not encabezado:
        return pedazos
    return [f"{encabezado}\n\n{pedazo}".strip() for pedazo in pedazos]


def _unidades(cuerpo: str) -> list[str]:
    unidades: list[str] = []
    parrafo: list[str] = []
    item: list[str] = []

    def cerrar_parrafo() -> None:
        if parrafo:
            unidades.append("\n".join(parrafo).strip())
            parrafo.clear()

    def cerrar_item() -> None:
        if item:
            unidades.append("\n".join(item).strip())
            item.clear()

    for linea in cuerpo.splitlines():
        if not linea.strip():
            cerrar_item()
            cerrar_parrafo()
            continue
        if re.match(r"^\s*(?:[-*]|\d+\.)\s+", linea):
            cerrar_parrafo()
            cerrar_item()
            item.append(linea)
            continue
        if item and (linea.startswith(" ") or linea.startswith("\t")):
            item.append(linea)
            continue
        cerrar_item()
        parrafo.append(linea)
    cerrar_item()
    cerrar_parrafo()
    return [unidad for unidad in unidades if unidad]


def _empaquetar(unidades: list[str], presupuesto: int) -> list[str]:
    grupos: list[list[str]] = []
    actual: list[str] = []
    largo = 0
    for unidad in unidades:
        if len(unidad) > presupuesto:
            if actual:
                grupos.append(actual)
                actual = []
                largo = 0
            for pedazo in _partir_con_solape(unidad, presupuesto):
                grupos.append([pedazo])
            continue
        extra = len(unidad) if not actual else len(unidad) + _separador(actual[-1], unidad)
        if actual and largo + extra > presupuesto:
            grupos.append(actual)
            actual = [unidad]
            largo = len(unidad)
        else:
            actual.append(unidad)
            largo += extra
    if actual:
        grupos.append(actual)
    return [_juntar(grupo) for grupo in grupos if grupo]


def _separador(anterior: str, siguiente: str) -> int:
    if _es_item(anterior) and _es_item(siguiente):
        return 1
    return 2


def _juntar(grupo: list[str]) -> str:
    texto = grupo[0]
    for anterior, unidad in zip(grupo, grupo[1:]):
        separador = "\n" if _es_item(anterior) and _es_item(unidad) else "\n\n"
        texto += separador + unidad
    return texto


def _es_item(texto: str) -> bool:
    return bool(re.match(r"^\s*(?:[-*]|\d+\.)\s+", texto))


def _partir_con_solape(texto: str, presupuesto: int, solape: int = SOLAPE_FRAGMENTO) -> list[str]:
    oraciones = [oracion.strip() for oracion in re.split(r"(?<=[.!?])\s+", texto) if oracion.strip()]
    if len(oraciones) <= 1:
        return _partir_palabras(texto, presupuesto, solape)
    return _agrupar_con_solape(oraciones, presupuesto, solape, " ")


def _partir_palabras(texto: str, presupuesto: int, solape: int) -> list[str]:
    palabras = [palabra for palabra in texto.split() if palabra]
    if not palabras:
        return []
    return _agrupar_con_solape(palabras, presupuesto, solape, " ")


def _agrupar_con_solape(piezas: list[str], presupuesto: int, solape: int, separador: str) -> list[str]:
    pedazos: list[str] = []
    actual = ""
    for pieza in piezas:
        if len(pieza) > presupuesto:
            if actual:
                pedazos.append(actual)
                actual = ""
            for inicio in range(0, len(pieza), presupuesto):
                pedazos.append(pieza[inicio:inicio + presupuesto])
            continue
        candidato = pieza if not actual else f"{actual}{separador}{pieza}"
        if len(candidato) <= presupuesto:
            actual = candidato
            continue
        if actual:
            pedazos.append(actual)
            cola = _cola(actual, min(solape, max(presupuesto // 5, 40)))
            actual = f"{cola}{separador}{pieza}" if cola else pieza
            if len(actual) > presupuesto:
                actual = pieza
        else:
            actual = pieza
    if actual:
        pedazos.append(actual)
    return pedazos


def _cola(texto: str, largo: int) -> str:
    if len(texto) <= largo:
        return texto
    recorte = texto[-largo:]
    espacio = recorte.find(" ")
    if 0 < espacio < len(recorte) - 15:
        recorte = recorte[espacio + 1:]
    return recorte.strip()


def _tema_de_seccion(seccion: str) -> str:
    for aguja, tema in _TEMAS_MANUAL:
        if aguja in seccion:
            return tema
    return "general"


def _normalizar_seccion(titulo: str) -> str:
    texto = re.sub(r"^\d+\.\s*", "", titulo).strip().lower()
    return sin_acentos(texto)
