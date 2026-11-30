"""Memoria conversacional de corto plazo (sesión) y largo plazo (persistente entre sesiones)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd

from src.config import ARTIFACTS

ACCIONES = ARTIFACTS / "acciones" / "acciones.csv"
MEMORIA_LP_PATH = ARTIFACTS / "agente" / "memoria_lp.json"
MAX_TURNOS_CORTO_PLAZO = 8
MAX_TASACIONES_LP = 50
MAX_DECISIONES_LP = 100

COLUMNAS_ACCIONES = [
    "id",
    "creada_en",
    "estado",
    "barrio",
    "tipologia",
    "metros",
    "precio_dueno",
    "precio_sugerido",
    "techo_rango",
    "motivo",
    "nota_revision",
    "revisada_en",
]


def _ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalizar_texto(texto: str | None) -> str:
    if not texto:
        return ""
    reemplazos = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
    return str(texto).strip().translate(reemplazos).lower()


# ---------------------------------------------------------------------------
# Acciones HITL (compartidas con 1_Tasador.py y fuente de precedentes de LP)
# ---------------------------------------------------------------------------


_COLUMNAS_TEXTO_ACCIONES = (
    "id",
    "creada_en",
    "estado",
    "barrio",
    "tipologia",
    "motivo",
    "nota_revision",
    "revisada_en",
)


def leer_acciones() -> pd.DataFrame:
    if not ACCIONES.exists():
        return pd.DataFrame(columns=COLUMNAS_ACCIONES)
    tabla = pd.read_csv(ACCIONES)
    for col in COLUMNAS_ACCIONES:
        if col not in tabla.columns:
            tabla[col] = ""
    for col in _COLUMNAS_TEXTO_ACCIONES:
        tabla[col] = tabla[col].fillna("").astype(str)
    return tabla[COLUMNAS_ACCIONES]


def proponer_alerta_hitl(
    barrio: str,
    tipologia: str,
    precio_dueno: float,
    precio_sugerido: float,
    techo: float,
    motivo: str,
    metros: float | None = None,
) -> dict:
    ACCIONES.parent.mkdir(parents=True, exist_ok=True)
    fila = {
        "id": uuid4().hex[:8],
        "creada_en": _ahora_iso(),
        "estado": "propuesta",
        "barrio": barrio,
        "tipologia": tipologia,
        "metros": metros,
        "precio_dueno": precio_dueno,
        "precio_sugerido": precio_sugerido,
        "techo_rango": techo,
        "motivo": motivo,
        "nota_revision": "",
        "revisada_en": "",
    }
    tabla = leer_acciones()
    tabla = pd.concat([tabla, pd.DataFrame([fila])], ignore_index=True)
    tabla.to_csv(ACCIONES, index=False)
    return fila


def aprobar_alerta_hitl(identificador: str, nota: str = "") -> dict:
    tabla = leer_acciones()
    if tabla.empty or identificador not in set(tabla["id"].astype(str)):
        return {"ok": False, "motivo": "No está esa alerta"}
    mascara = tabla["id"].astype(str) == str(identificador)
    ahora = _ahora_iso()
    tabla.loc[mascara, "estado"] = "aprobada"
    if nota:
        tabla.loc[mascara, "nota_revision"] = nota.strip()
    tabla.loc[mascara, "revisada_en"] = ahora
    tabla.to_csv(ACCIONES, index=False)

    fila = tabla.loc[mascara].iloc[0].to_dict()
    registrar_decision_hitl_lp(
        id_alerta=str(identificador),
        decision="aprobada",
        barrio=str(fila.get("barrio") or ""),
        tipologia=str(fila.get("tipologia") or ""),
        precio_dueno=_float_opcional(fila.get("precio_dueno")),
        precio_sugerido=_float_opcional(fila.get("precio_sugerido")),
        techo=_float_opcional(fila.get("techo_rango")),
        nota_humana=nota.strip() or str(fila.get("motivo") or "Aprobada por supervisor"),
    )
    return {"ok": True, "id": identificador, "estado": "aprobada", "nota_revision": nota.strip()}


def rechazar_alerta_hitl(identificador: str, motivo_rechazo: str) -> dict:
    tabla = leer_acciones()
    if tabla.empty or identificador not in set(tabla["id"].astype(str)):
        return {"ok": False, "motivo": "No está esa alerta"}
    nota = (motivo_rechazo or "").strip() or "Rechazada por supervisor sin detalle adicional"
    mascara = tabla["id"].astype(str) == str(identificador)
    ahora = _ahora_iso()
    tabla.loc[mascara, "estado"] = "rechazada"
    tabla.loc[mascara, "nota_revision"] = nota
    tabla.loc[mascara, "revisada_en"] = ahora
    tabla.to_csv(ACCIONES, index=False)

    fila = tabla.loc[mascara].iloc[0].to_dict()
    registrar_decision_hitl_lp(
        id_alerta=str(identificador),
        decision="rechazada",
        barrio=str(fila.get("barrio") or ""),
        tipologia=str(fila.get("tipologia") or ""),
        precio_dueno=_float_opcional(fila.get("precio_dueno")),
        precio_sugerido=_float_opcional(fila.get("precio_sugerido")),
        techo=_float_opcional(fila.get("techo_rango")),
        nota_humana=nota,
    )
    return {"ok": True, "id": identificador, "estado": "rechazada", "nota_revision": nota}


# ---------------------------------------------------------------------------
# Memoria de Corto Plazo (ventana conversacional + ficha del inmueble activo)
# ---------------------------------------------------------------------------


def construir_ventana_historial(
    historial: list[dict] | None,
    max_mensajes: int = MAX_TURNOS_CORTO_PLAZO,
) -> list[dict[str, str]]:
    """Normaliza los últimos N mensajes de la sesión a pares rol/contenido livianos."""
    if not historial:
        return []
    salida: list[dict[str, str]] = []
    for item in historial[-max_mensajes:]:
        rol_raw = str(item.get("rol") or item.get("role") or "").lower()
        texto = str(item.get("texto") or item.get("content") or "").strip()
        if not texto:
            continue
        rol = "user" if rol_raw in ("asesor", "user", "human", "usuario") else "assistant"
        salida.append({"role": rol, "content": texto[:1400]})
    return salida


def actualizar_contexto_inmueble(
    contexto_actual: dict | None,
    parametros: dict[str, Any],
    resultado_sugerencia: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Actualiza la ficha del inmueble activo en la sesión actual."""
    nuevo = dict(contexto_actual or {})
    for clave in (
        "barrio",
        "direccion",
        "tipologia",
        "metros",
        "ambientes",
        "banos",
        "precio_dueno",
        "descripcion",
        "lat",
        "lon",
    ):
        valor = parametros.get(clave)
        if valor not in (None, "", 0):
            nuevo[clave] = valor
    if resultado_sugerencia:
        nuevo["ultima_sugerencia"] = {
            "precio_sugerido": resultado_sugerencia.get("precio_sugerido"),
            "usd_m2": resultado_sugerencia.get("usd_m2"),
            "piso": resultado_sugerencia.get("piso"),
            "techo": resultado_sugerencia.get("techo"),
            "alerta_sobreprecio": resultado_sugerencia.get("alerta_sobreprecio"),
            "desvio_vs_dueno": resultado_sugerencia.get("desvio_vs_dueno"),
        }
        if resultado_sugerencia.get("lat") is not None:
            nuevo["lat"] = resultado_sugerencia["lat"]
            nuevo["lon"] = resultado_sugerencia["lon"]
        if resultado_sugerencia.get("direccion_normalizada"):
            nuevo["direccion"] = resultado_sugerencia["direccion_normalizada"]
    return nuevo


def etiqueta_inmueble_activo(contexto: dict | None) -> str:
    """Devuelve un texto breve para el pill de memoria activa en la UI."""
    if not contexto or not contexto.get("barrio"):
        return ""
    partes = []
    if contexto.get("tipologia"):
        partes.append(str(contexto["tipologia"]))
    if contexto.get("ambientes"):
        partes.append(f"{int(float(contexto['ambientes']))} amb")
    partes.append(str(contexto["barrio"]))
    if contexto.get("metros"):
        partes.append(f"{float(contexto['metros']):g} m²")
    if contexto.get("precio_dueno"):
        partes.append(f"dueño USD {float(contexto['precio_dueno']):,.0f}".replace(",", "."))
    return " · ".join(partes)


# ---------------------------------------------------------------------------
# Memoria de Largo Plazo (persistida entre sesiones en artifacts/agente/)
# ---------------------------------------------------------------------------


def _estructura_vacia() -> dict[str, Any]:
    return {
        "version": 1,
        "actualizada_en": _ahora_iso(),
        "tasaciones": [],
        "decisiones_hitl": [],
    }


def cargar_memoria_largo_plazo(ruta: Path = MEMORIA_LP_PATH) -> dict[str, Any]:
    if not ruta.exists():
        return _estructura_vacia()
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        if not isinstance(datos, dict):
            return _estructura_vacia()
        datos.setdefault("tasaciones", [])
        datos.setdefault("decisiones_hitl", [])
        return datos
    except Exception:
        return _estructura_vacia()


def guardar_memoria_largo_plazo(datos: dict[str, Any], ruta: Path = MEMORIA_LP_PATH) -> None:
    datos["actualizada_en"] = _ahora_iso()
    datos["tasaciones"] = (datos.get("tasaciones") or [])[-MAX_TASACIONES_LP:]
    datos["decisiones_hitl"] = (datos.get("decisiones_hitl") or [])[-MAX_DECISIONES_LP:]
    contenido = json.dumps(datos, ensure_ascii=False, indent=2)
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        try:
            ruta.parent.chmod(0o777)
        except OSError:
            pass
        ruta.write_text(contenido, encoding="utf-8")
        try:
            ruta.chmod(0o666)
        except OSError:
            pass
    except PermissionError:
        # Si el archivo fue creado por root en Docker, las decisiones HITL igual quedan persistidas en acciones.csv
        pass


def limpiar_memoria_largo_plazo(ruta: Path = MEMORIA_LP_PATH) -> dict[str, Any]:
    vacia = _estructura_vacia()
    guardar_memoria_largo_plazo(vacia, ruta=ruta)
    return vacia


def registrar_tasacion_lp(
    resultado: dict[str, Any],
    direccion: str | None = None,
    descripcion: str | None = None,
    ruta: Path = MEMORIA_LP_PATH,
) -> dict[str, Any]:
    datos = cargar_memoria_largo_plazo(ruta=ruta)
    direccion_limpia = direccion or resultado.get("direccion_normalizada") or ""
    registro = {
        "id": uuid4().hex[:8],
        "fecha": _ahora_iso(),
        "barrio": resultado.get("barrio"),
        "direccion": direccion_limpia,
        "tipologia": resultado.get("tipologia"),
        "metros": resultado.get("metros"),
        "precio_sugerido": resultado.get("precio_sugerido"),
        "usd_m2": resultado.get("usd_m2"),
        "piso": resultado.get("piso"),
        "techo": resultado.get("techo"),
        "precio_dueno": resultado.get("precio_dueno"),
        "desvio_vs_dueno": resultado.get("desvio_vs_dueno"),
        "alerta_sobreprecio": bool(resultado.get("alerta_sobreprecio")),
        "descripcion": (descripcion or "")[:160],
    }
    # Si la última tasación guardada es del mismo inmueble (mismo barrio, tipología y metros), actualizarla en vez de duplicarla
    tasaciones = datos.get("tasaciones") or []
    if tasaciones:
        ultima = tasaciones[-1]
        if (
            _normalizar_texto(ultima.get("barrio")) == _normalizar_texto(registro["barrio"])
            and _normalizar_texto(ultima.get("tipologia")) == _normalizar_texto(registro["tipologia"])
            and float(ultima.get("metros") or 0) == float(registro["metros"] or -1)
        ):
            tasaciones[-1] = registro
            guardar_memoria_largo_plazo(datos, ruta=ruta)
            return registro

    tasaciones.append(registro)
    datos["tasaciones"] = tasaciones
    guardar_memoria_largo_plazo(datos, ruta=ruta)
    return registro


def registrar_decision_hitl_lp(
    id_alerta: str,
    decision: str,
    barrio: str,
    tipologia: str,
    precio_dueno: float | None,
    precio_sugerido: float | None,
    techo: float | None,
    nota_humana: str,
    ruta: Path = MEMORIA_LP_PATH,
) -> dict[str, Any]:
    datos = cargar_memoria_largo_plazo(ruta=ruta)
    registro = {
        "id_alerta": id_alerta,
        "fecha": _ahora_iso(),
        "decision": decision,
        "barrio": barrio,
        "tipologia": tipologia,
        "precio_dueno": precio_dueno,
        "precio_sugerido": precio_sugerido,
        "techo_rango": techo,
        "nota_humana": nota_humana,
    }
    # Evita duplicados por id_alerta si se re-revisa
    datos["decisiones_hitl"] = [
        d for d in datos["decisiones_hitl"] if str(d.get("id_alerta")) != str(id_alerta)
    ]
    datos["decisiones_hitl"].append(registro)
    guardar_memoria_largo_plazo(datos, ruta=ruta)
    return registro


def consultar_precedentes_lp(
    barrio: str = "",
    tipologia: str = "",
    limite: int = 6,
    ruta: Path = MEMORIA_LP_PATH,
) -> dict[str, Any]:
    """Combina memoria_lp.json con acciones.csv para entregar precedentes HITL y tasaciones previas."""
    datos = cargar_memoria_largo_plazo(ruta=ruta)
    barrio_q = _normalizar_texto(barrio)
    tipo_q = _normalizar_texto(tipologia)

    def _coincide(item: dict[str, Any]) -> bool:
        if barrio_q and barrio_q not in _normalizar_texto(item.get("barrio")):
            return False
        if tipo_q and tipo_q not in _normalizar_texto(item.get("tipologia")):
            return False
        return True

    tasaciones = [t for t in reversed(datos.get("tasaciones") or []) if _coincide(t)][:limite]

    # Unificar decisiones HITL guardadas en memoria_lp.json y filas históricas de acciones.csv
    decisiones_por_id: dict[str, dict[str, Any]] = {}
    tabla_acc = leer_acciones()
    if not tabla_acc.empty:
        for row in tabla_acc.to_dict(orient="records"):
            ident = str(row.get("id") or "")
            if not ident:
                continue
            nota = row.get("nota_revision")
            nota_limpia = "" if pd.isna(nota) else str(nota).strip()
            motivo = row.get("motivo")
            motivo_limpio = "" if pd.isna(motivo) else str(motivo).strip()
            decisiones_por_id[ident] = {
                "id_alerta": ident,
                "fecha": str(row.get("revisada_en") or row.get("creada_en") or ""),
                "decision": str(row.get("estado") or "propuesta"),
                "barrio": str(row.get("barrio") or ""),
                "tipologia": str(row.get("tipologia") or ""),
                "precio_dueno": _float_opcional(row.get("precio_dueno")),
                "precio_sugerido": _float_opcional(row.get("precio_sugerido")),
                "techo_rango": _float_opcional(row.get("techo_rango")),
                "nota_humana": nota_limpia or motivo_limpio,
            }

    for dec in datos.get("decisiones_hitl") or []:
        ident = str(dec.get("id_alerta") or "")
        if ident:
            decisiones_por_id[ident] = dec

    decisiones = [d for d in reversed(list(decisiones_por_id.values())) if _coincide(d)][:limite]
    resumen_estados = {
        "aprobadas": sum(1 for d in decisiones if d.get("decision") == "aprobada"),
        "rechazadas": sum(1 for d in decisiones if d.get("decision") == "rechazada"),
        "propuestas": sum(1 for d in decisiones if d.get("decision") == "propuesta"),
    }
    return {
        "filtro": {"barrio": barrio or "todos", "tipologia": tipologia or "todas"},
        "tasaciones_previas": tasaciones,
        "precedentes_hitl": decisiones,
        "conteo": {
            "tasaciones": len(tasaciones),
            "alertas": len(decisiones),
            **resumen_estados,
        },
    }


def resumen_breve_lp(ruta: Path = MEMORIA_LP_PATH) -> str:
    """Resumen ultra corto del estado de la memoria de largo plazo para el prompt del sistema."""
    consulta = consultar_precedentes_lp(limite=5, ruta=ruta)
    n_tas = len(cargar_memoria_largo_plazo(ruta=ruta).get("tasaciones") or [])
    conteo = consulta["conteo"]
    if n_tas == 0 and conteo["alertas"] == 0:
        return ""
    lineas = [
        f"Hay {n_tas} tasación(es) guardadas de sesiones previas y "
        f"{conteo['alertas']} alerta(s) HITL recientes "
        f"({conteo['aprobadas']} aprobadas, {conteo['rechazadas']} rechazadas, {conteo['propuestas']} pendientes)."
    ]
    rechazadas_con_criterio = [
        d for d in consulta["precedentes_hitl"] if d.get("decision") == "rechazada" and d.get("nota_humana")
    ][:2]
    for dec in rechazadas_con_criterio:
        lineas.append(
            f"- Precedente rechazado en {dec['barrio']} ({dec['tipologia']}): \"{dec['nota_humana']}\""
        )
    return "\n".join(lineas)


def _float_opcional(valor: Any) -> float | None:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None
