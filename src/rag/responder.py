"""Respuesta citada, abstención y traza de cada consulta."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone

from src.config import ARTIFACTS
from src.rag.buscar import recuperar
from src.rag.constantes import TOP_CONTEXTO

_SISTEMA = """Respondé en español, breve, solo con los fragmentos que te paso.
Esos fragmentos salen del manual de tasación o de la normativa de referencia: Ley 25.326, decreto 1558/2001, Código Civil y Comercial, Código Urbanístico y Código de Edificación.
No calcules precios, no completes datos que esos textos no dicen y no cites un id que no esté en los fragmentos.
Usá exactamente este formato:

Respuesta:
- ...

Fundamento:
- [id_fragmento] frase apoyada en ese fragmento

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
        respuesta, sintesis = _responder(pregunta, citas)
        ms_gen = int((time.perf_counter() - t_gen) * 1000)
    ids_enviados = [cita["id"] for cita in citas]
    validas, invalidas = _clasificar_citas(respuesta, set(ids_enviados))
    if invalidas:
        respuesta += (
            "\n\n[auditoría] Estas citas no estaban entre los fragmentos enviados: "
            + ", ".join(invalidas)
        )
    resultado = {
        "pregunta": pregunta,
        "pregunta_normalizada": " ".join(pregunta.split()).strip(),
        "respuesta": respuesta,
        "citas": citas,
        "modo": recuperado["modo"],
        "version_manual": recuperado["version_manual"],
        "coleccion": recuperado["coleccion"],
        "sin_evidencia_suficiente": recuperado["sin_evidencia_suficiente"] or not citas,
        "sintesis": sintesis,
        "citas_validas": validas,
        "citas_invalidas": invalidas,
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


def _responder(pregunta: str, citas: list[dict]) -> tuple[str, bool]:
    contexto = "\n\n".join(f"[{cita['id']}] {cita['texto']}" for cita in citas)
    try:
        from src.llm import completar
        return completar(_SISTEMA, f"Pregunta: {pregunta}\n\nFragmentos:\n{contexto}"), True
    except Exception:
        primero = citas[0]
        return (
            "No hubo síntesis del modelo. El fragmento más cercano del corpus vigente es:\n\n"
            f"[{primero['id']}] {primero['texto']}"
        ), False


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
        "sin_evidencia_suficiente": resultado["sin_evidencia_suficiente"],
        "sintesis": resultado["sintesis"],
        "tiempos_ms": resultado["tiempos_ms"],
    }
    with (carpeta / "trazas.jsonl").open("a", encoding="utf-8") as salida:
        salida.write(json.dumps(evento, ensure_ascii=False) + "\n")
