"""Respuesta citada, abstención y traza de cada consulta."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone

from src.config import ARTIFACTS
from src.rag.buscar import recuperar, tokenizar
from src.rag.constantes import TEMAS_NORMA, TOP_CONTEXTO

_SISTEMA = """Respondé en español, breve, solo con los fragmentos que te paso.
Esos fragmentos salen del manual de tasación o de la normativa de referencia: Ley 25.326, decreto 1558/2001, Código Civil y Comercial, Código Urbanístico y Código de Edificación.
No calcules precios y no completes datos que esos textos no dicen.
No uses una norma para justificar una regla interna de Loompy, ni el manual para afirmar lo que dice una ley.
No escribas el id interno del fragmento ni corchetes con códigos (nada de manual_tasacion-008 ni 【】).
Citá con el documento y el apartado, así:
Fuente: Manual de tasación, apartado "Qué datos no se pueden usar".
Usá exactamente este formato y omití la sección que no tenga fragmentos:

Respuesta:
- ...

Regla interna:
- Fuente: Manual de tasación, apartado "título". Frase apoyada en ese fragmento.

Normativa:
- Fuente: nombre del código o de la ley, apartado "título". Frase apoyada en ese fragmento.

Si ninguno alcanza para la pregunta, la Respuesta tiene que ser:
- No se encuentra una regla explícita en el manual ni en la normativa de referencia para esta consulta.
"""


def consultar(
    pregunta: str,
    k: int = TOP_CONTEXTO,
    tema: str | None = None,
    solo_vigentes: bool = True,
) -> dict:
    inicio = time.perf_counter()
    recuperado = recuperar(pregunta, k=k, tema=tema, solo_vigentes=solo_vigentes)
    citas = recuperado["citas"]
    if recuperado["sin_evidencia_suficiente"] or not citas:
        respuesta = _sin_evidencia(citas)
        sintesis = False
        ms_gen = 0
    else:
        t_gen = time.perf_counter()
        respuesta, sintesis = _responder(pregunta, citas, bool(recuperado.get("conflicto_potencial")))
        ms_gen = int((time.perf_counter() - t_gen) * 1000)
    ids_enviados = [cita["id"] for cita in citas]
    validas, invalidas = _clasificar_citas(respuesta, set(ids_enviados))
    afirmaciones = _afirmaciones(respuesta, citas) if sintesis else []
    sin_respaldo = [fila["texto"] for fila in afirmaciones if not fila["respaldo"]]
    if invalidas:
        respuesta += (
            "\n\n[auditoría] Estas citas no estaban entre los fragmentos enviados: "
            + ", ".join(invalidas)
        )
    if sin_respaldo:
        respuesta += (
            "\n\n[auditoría] Afirmaciones cuyo fragmento citado no las respalda: "
            + " | ".join(sin_respaldo)
        )
    resultado = {
        "pregunta": pregunta,
        "pregunta_normalizada": " ".join(pregunta.split()).strip(),
        "respuesta": _quitar_ids_fragmento(respuesta),
        "citas": citas,
        "modo": recuperado["modo"],
        "version_manual": recuperado["version_manual"],
        "coleccion": recuperado["coleccion"],
        "sin_evidencia_suficiente": recuperado["sin_evidencia_suficiente"] or not citas,
        "sintesis": sintesis,
        "citas_validas": validas,
        "citas_invalidas": invalidas,
        "afirmaciones": afirmaciones,
        "afirmaciones_sin_respaldo": sin_respaldo,
        "temas": recuperado.get("temas") or [],
        "conflicto_potencial": bool(recuperado.get("conflicto_potencial")),
        "fragmentos_enviados": ids_enviados,
        "tiempos_ms": {
            "embedding": recuperado["tiempos_ms"]["embedding"],
            "recuperacion": recuperado["tiempos_ms"]["recuperacion"],
            "generacion": ms_gen,
            "total": int((time.perf_counter() - inicio) * 1000),
        },
    }
    _trazar(resultado)
    return resultado


def _responder(pregunta: str, citas: list[dict], conflicto: bool = False) -> tuple[str, bool]:
    contexto = _contexto(citas)
    aviso = ""
    if conflicto:
        aviso = (
            "\n\nHay fragmentos de regla interna y de normativa. "
            "Citalos en secciones distintas. Si parecen contradecirse, decilo y no elijas uno."
        )
    try:
        from src.llm import completar
        return completar(_SISTEMA, f"Pregunta: {pregunta}\n\nFragmentos:\n{contexto}{aviso}"), True
    except Exception:
        primero = citas[0]
        return (
            "No hubo síntesis del modelo. El fragmento más cercano del corpus vigente es:\n\n"
            f"[{primero['id']}] {primero['texto']}"
        ), False


def _contexto(citas: list[dict]) -> str:
    manual = [cita for cita in citas if cita.get("tema") not in TEMAS_NORMA]
    norma = [cita for cita in citas if cita.get("tema") in TEMAS_NORMA]
    partes = []
    if manual:
        partes.append("Regla interna Loompy:\n" + _bloque(manual))
    if norma:
        partes.append("Normativa de referencia:\n" + _bloque(norma))
    if not partes:
        return _bloque(citas)
    return "\n\n".join(partes)


def _bloque(citas: list[dict]) -> str:
    return "\n\n".join(
        f"[id interno {cita['id']}, no lo copies] {cita['texto']}" for cita in citas
    )


def _quitar_ids_fragmento(texto: str) -> str:
    """Saca el código del fragmento. Deja el documento y el apartado."""
    limpio = re.sub(
        r"[ \t]*[\[【(]\s*[A-Za-z][A-Za-z0-9_]*-\d{2,}\s*[\]】)]"
        r"|[ \t]*\b(?:manual_tasacion|ley_25326|decreto_1558|codigo_civil|codigo_urbanistico|codigo_edificacion)-\d{3}\b",
        "",
        texto or "",
    )
    return re.sub(r"[ \t]+\n", "\n", limpio)


def _afirmaciones(respuesta: str, citas: list[dict]) -> list[dict]:
    por_id = {cita["id"]: str(cita.get("texto") or "") for cita in citas}
    salida = []
    for identificador, texto in re.findall(r"(?m)^[-*]\s*\[([A-Za-z0-9_\-]+)\]\s*(.+)$", respuesta):
        fragmento = por_id.get(identificador)
        salida.append({
            "texto": texto.strip(),
            "citas": [identificador],
            "respaldo": fragmento is not None and _solapa(texto, fragmento),
        })
    return salida


def _solapa(afirmacion: str, fragmento: str) -> bool:
    tokens = [token for token in tokenizar(afirmacion) if len(token) > 3]
    if len(tokens) < 2:
        return True
    base = set(tokenizar(fragmento))
    presentes = sum(1 for token in tokens if token in base)
    return presentes >= 2


def _pide_abstencion(respuesta: str) -> bool:
    normal = respuesta.lower()
    return "no se encuentra" in normal or "no encontr" in normal


def _sin_evidencia(citas: list[dict]) -> str:
    lineas = [
        "No encontré una regla suficiente en el manual ni en la normativa de referencia.",
        "",
        "Fragmentos más cercanos, solo como contexto:",
    ]
    if not citas:
        lineas.append("- No se encuentra una regla explícita en el manual ni en la normativa de referencia para esta consulta.")
        return "\n".join(lineas)
    for cita in citas:
        lineas.append(f"- [{cita['id']}] {cita.get('titulo') or cita['id']}")
    return "\n".join(lineas)


def _clasificar_citas(respuesta: str, enviados: set[str]) -> tuple[list[str], list[str]]:
    validas = []
    invalidas = []
    vistos = set()
    for cita in re.findall(r"\[([A-Za-z0-9_\-]+)\]", respuesta):
        if cita in vistos:
            continue
        vistos.add(cita)
        if cita in enviados:
            validas.append(cita)
        else:
            invalidas.append(cita)
    return validas, invalidas


def _trazar(resultado: dict) -> None:
    carpeta = ARTIFACTS / "rag"
    carpeta.mkdir(parents=True, exist_ok=True)
    evento = {
        "en": datetime.now(timezone.utc).isoformat(),
        "pregunta_normalizada": resultado["pregunta_normalizada"],
        "modo": resultado["modo"],
        "version_manual": resultado["version_manual"],
        "coleccion": resultado["coleccion"],
        "ids": [
            {
                "id": cita["id"],
                "score_denso": cita.get("score_denso"),
                "score_lexico": cita.get("score_lexico"),
                "score_rrf": cita.get("score_rrf"),
            }
            for cita in resultado["citas"]
        ],
        "fragmentos_enviados": resultado["fragmentos_enviados"],
        "respuesta": resultado["respuesta"],
        "citas_validas": resultado["citas_validas"],
        "citas_invalidas": resultado["citas_invalidas"],
        "afirmaciones_sin_respaldo": resultado["afirmaciones_sin_respaldo"],
        "temas": resultado["temas"],
        "conflicto_potencial": resultado["conflicto_potencial"],
        "sin_evidencia_suficiente": resultado["sin_evidencia_suficiente"],
        "sintesis": resultado["sintesis"],
        "tiempos_ms": resultado["tiempos_ms"],
    }
    with (carpeta / "trazas.jsonl").open("a", encoding="utf-8") as salida:
        salida.write(json.dumps(evento, ensure_ascii=False) + "\n")
