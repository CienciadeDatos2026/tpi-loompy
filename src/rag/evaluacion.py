"""Recall y precisión del recuperador, y fidelidad de la respuesta si se genera."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from src.config import ARTIFACTS
from src.rag.buscar import _STOP, recuperar
from src.rag.constantes import EVAL_PATH
from src.rag.indice import indexar
from src.rag.responder import consultar
from src.rag.texto import sin_acentos

_ABSTENCION = (
    "no se encuentra",
    "no encontre",
    "no alcanza",
    "no hay una regla",
    "manual no",
    "no calcula",
    "no encontr",
)


def evaluar(generar: bool = False) -> list[dict]:
    """Mide recuperación siempre. La fidelidad de la respuesta solo si generar=True."""
    if not (ARTIFACTS / "rag" / "vectores.npy").exists():
        indexar()
    salida = []
    for caso in _cargar_casos():
        if generar:
            resultado = consultar(caso["pregunta"])
            citas = resultado["citas"]
            respuesta = resultado["respuesta"]
            invalidas = resultado["citas_invalidas"]
        else:
            resultado = recuperar(caso["pregunta"])
            citas = resultado["citas"]
            respuesta = ""
            invalidas = []
        recuperados = [cita["id"] for cita in citas]
        esperados = list(caso.get("ids_relevantes") or [])
        aciertos = [identificador for identificador in recuperados if identificador in esperados]
        if esperados:
            recall = round(len(set(aciertos)) / len(esperados), 3)
            precision = round(len(set(aciertos)) / len(recuperados), 3) if recuperados else 0.0
        else:
            recall = None
            precision = None
        debe_abstenerse = bool(caso.get("debe_decir_no_se_encuentra"))
        salida.append({
            "id": caso.get("id"),
            "tipo": caso.get("tipo"),
            "pregunta": caso["pregunta"],
            "responde": bool(respuesta.strip()) if generar else not resultado["sin_evidencia_suficiente"],
            "cita": bool(aciertos) if not generar else bool(resultado.get("citas_validas")),
            "fuente": recuperados[0] if recuperados else None,
            "recall_at_k": recall,
            "precision_at_k": precision,
            "ids_recuperados": recuperados,
            "ids_esperados": esperados,
            "citas_invalidas": invalidas,
            "sin_evidencia_suficiente": resultado["sin_evidencia_suficiente"],
            "fidelidad": _fidelidad(respuesta, citas, debe_abstenerse) if generar else None,
            "relevancia": _relevancia(respuesta, caso.get("frases_clave") or []) if generar else None,
            "abstencion_ok": _abstencion_ok(respuesta, debe_abstenerse) if generar else None,
        })
    _guardar(salida, generar)
    return salida


def _cargar_casos() -> list[dict]:
    if EVAL_PATH.exists():
        return json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    return [
        {"id": "legacy", "tipo": "directa", "pregunta": pregunta, "ids_relevantes": [], "frases_clave": []}
        for pregunta in (
            "¿Qué datos no se pueden usar al sugerir el precio de una captación?",
            "¿Qué error conviene evitar primero, el sobreprecio o el subprecio?",
            "¿Cómo se lee el rango que devuelve la herramienta?",
            "¿Cuándo se dispara una alerta y quién la aprueba?",
            "¿De qué ventana salen los comparables?",
        )
    ]


def _guardar(filas: list[dict], generar: bool) -> None:
    recalls = [fila["recall_at_k"] for fila in filas if fila["recall_at_k"] is not None]
    precisiones = [fila["precision_at_k"] for fila in filas if fila["precision_at_k"] is not None]
    resumen = {
        "en": datetime.now(timezone.utc).isoformat(),
        "generar": generar,
        "casos": len(filas),
        "recall_at_k": round(sum(recalls) / len(recalls), 3) if recalls else None,
        "precision_at_k": round(sum(precisiones) / len(precisiones), 3) if precisiones else None,
        "filas": filas,
    }
    carpeta = ARTIFACTS / "rag"
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "evaluacion_ultima.json").write_text(
        json.dumps(resumen, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _fidelidad(respuesta: str, citas: list[dict], debe_abstenerse: bool) -> float | None:
    if not respuesta.strip():
        return None
    if debe_abstenerse:
        return 1.0 if _pide_abstencion(respuesta) else 0.0
    contexto = sin_acentos(" ".join(cita.get("texto") or "" for cita in citas).lower())
    tokens = [
        token for token in re.findall(r"[a-z0-9%]+", sin_acentos(respuesta.lower()))
        if token not in _STOP and len(token) > 2
    ]
    if not tokens:
        return None
    presentes = sum(1 for token in tokens if token in contexto)
    return round(presentes / len(tokens), 3)


def _relevancia(respuesta: str, frases: list[str]) -> float | None:
    if not frases or not respuesta.strip():
        return None
    normal = sin_acentos(respuesta.lower())
    ok = sum(1 for frase in frases if sin_acentos(frase.lower()) in normal)
    return round(ok / len(frases), 3)


def _abstencion_ok(respuesta: str, debe_abstenerse: bool) -> bool | None:
    if not respuesta.strip():
        return None
    pidio = _pide_abstencion(respuesta)
    return pidio if debe_abstenerse else not pidio


def _pide_abstencion(respuesta: str) -> bool:
    normal = sin_acentos(respuesta.lower())
    return any(frase in normal for frase in _ABSTENCION)
