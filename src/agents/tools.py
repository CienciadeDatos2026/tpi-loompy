"""Definición de herramientas del agente autónomo (ML, SQL, RAG, Memoria LP, HITL e Informe para el dueño)."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from src.config import ARTIFACTS

from src.agents.geocoding import geocodificar_caba
from src.agents.map_builder import spec_mapa_barrios_sql, spec_mapa_inmueble
from src.agents.memory import (
    actualizar_contexto_inmueble,
    consultar_precedentes_lp,
    proponer_alerta_hitl,
    registrar_tasacion_lp,
)

INFORMES_DIR = ARTIFACTS / "informes"


def generar_dossier_propietario(
    barrio: str,
    tipologia: str,
    metros: float,
    precio_sugerido: float,
    piso: float,
    techo: float,
    usd_m2: float,
    precio_dueno: float = 0.0,
    direccion: str = "",
    argumentos_mercado: str = "",
    recomendacion_estrategia: str = "",
    ambientes: int | None = None,
    comparable_usd_m2: float | None = None,
    dist_subte_m: float | None = None,
    dist_verde_m: float | None = None,
) -> dict[str, Any]:
    """Genera y guarda el Informe Ejecutivo para el Propietario en Markdown y HTML (estética LoomPy)."""
    INFORMES_DIR.mkdir(parents=True, exist_ok=True)
    ident = uuid4().hex[:8]
    fecha_str = datetime.now(timezone.utc).strftime("%d/%m/%Y")
    ubicacion = direccion.strip() if direccion and direccion.strip() else f"{barrio}, CABA"
    desvio_pct = ((precio_dueno - precio_sugerido) / precio_sugerido * 100.0) if (precio_dueno and precio_sugerido) else None
    sobre_techo_pct = ((precio_dueno - techo) / techo * 100.0) if (precio_dueno and techo) else None

    if desvio_pct is None:
        diagnostico = "Precio de referencia calculado para definir estrategia inicial de publicación."
        semaforo = "neutral"
    elif precio_dueno > techo * 1.15:
        diagnostico = (
            f"Riesgo alto de sobreprecio (+{desvio_pct:.1f}% sobre sugerido y +{sobre_techo_pct:.1f}% sobre el techo). "
            "Se recomienda negociar el valor antes de publicar para evitar estancamiento del aviso."
        )
        semaforo = "alerta"
    elif precio_dueno > techo:
        diagnostico = (
            f"Pedido levemente por encima del techo del rango (+{desvio_pct:.1f}% sobre sugerido). "
            "Conviene acordar una instancia de revisión a los 30–45 días."
        )
        semaforo = "alerta"
    elif precio_dueno < piso:
        diagnostico = (
            f"Pedido por debajo del piso del mercado ({desvio_pct:.1f}%). "
            "Hay margen para publicar más cerca de la sugerencia y proteger el patrimonio del propietario."
        )
        semaforo = "ok"
    else:
        diagnostico = (
            f"El pedido del propietario ({desvio_pct:+.1f}%) se ubica dentro del rango competitivo del mercado."
        )
        semaforo = "ok"

    arg_mercado = (argumentos_mercado or "").strip() or (
        f"La estimación se apoya en comparables recientes de {tipologia.lower()}s en {barrio} "
        "y en el modelo de tasación de LoomPy entrenado sobre operaciones históricas de CABA."
    )
    estrategia = (recomendacion_estrategia or "").strip() or (
        f"Publicar dentro de la banda USD {piso:,.0f} – USD {techo:,.0f} (ancla USD {precio_sugerido:,.0f}), "
        "destacando atributos diferenciales del inmueble y evaluando aptitud para crédito hipotecario."
    )

    detalles_inmueble = f"{tipologia} · {metros:g} m²" + (f" · {ambientes} ambientes" if ambientes else "")
    bloque_entorno = []
    if comparable_usd_m2:
        bloque_entorno.append(f"- Mediana de comparables del barrio: **USD {comparable_usd_m2:,.0f}/m²**")
    if dist_subte_m is not None:
        bloque_entorno.append(f"- Distancia a estación de subte más cercana: **{dist_subte_m:,.0f} m**")
    if dist_verde_m is not None:
        bloque_entorno.append(f"- Distancia a espacio verde público (>10.000 m²): **{dist_verde_m:,.0f} m**")

    md_lineas = [
        f"# Informe de Tasación y Estrategia de Publicación · LoomPy",
        f"**Fecha:** {fecha_str} · **Alcance:** Capital Federal (CABA) · Venta",
        "",
        f"## Inmueble evaluado",
        f"- **Ubicación:** {ubicacion}",
        f"- **Características:** {detalles_inmueble}",
        "",
        "## Valor sugerido de publicación",
        f"- **Precio sugerido:** USD {precio_sugerido:,.0f} (**USD {usd_m2:,.0f}/m²**)",
        f"- **Rango competitivo de mercado:** USD {piso:,.0f} – USD {techo:,.0f}",
    ]
    if precio_dueno:
        md_lineas.append(f"- **Expectativa del propietario:** USD {precio_dueno:,.0f} ({desvio_pct:+.1f}% vs. sugerencia)")
    md_lineas.extend([
        "",
        "## Diagnóstico comercial",
        diagnostico,
        "",
        "## Evidencia de mercado",
        arg_mercado,
    ])
    if bloque_entorno:
        md_lineas.extend(["", "### Indicadores de entorno y comparables", *bloque_entorno])
    md_lineas.extend([
        "",
        "## Estrategia recomendada",
        estrategia,
        "",
        "---",
        "*Documento generado por el Agente de Tasación LoomPy. Las sugerencias actúan como ancla cuantitativa y requieren validación del tasador.*",
    ])
    markdown_txt = "\n".join(md_lineas)

    # Versión HTML imprimible alineada a la estética de LoomPy
    esc = html.escape
    borde_diag = "#a72424" if semaforo == "alerta" else ("#27583b" if semaforo == "ok" else "#6b675f")
    bg_diag = "#f9ecea" if semaforo == "alerta" else ("#eff7f1" if semaforo == "ok" else "#f3f1ea")
    entorno_html = ""
    if bloque_entorno:
        items = "".join(
            f"<li>{esc(b.lstrip('- ').replace('**', ''))}</li>" for b in bloque_entorno
        )
        entorno_html = f"<div class='sec'><h3>Indicadores de entorno</h3><ul>{items}</ul></div>"

    fila_dueno_html = (
        f"<div class='kpi'><div class='lbl'>Pedido del propietario</div>"
        f"<div class='val dark'>USD {precio_dueno:,.0f}</div>"
        f"<div class='sub'>{desvio_pct:+.1f}% frente a la sugerencia</div></div>"
        if precio_dueno
        else ""
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8" />
<title>Informe de Tasación · {esc(ubicacion)} · LoomPy</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Newsreader:wght@400;500&family=Manrope:wght@400;500;600;700&display=swap" />
<style>
  body {{ font-family: 'Manrope', sans-serif; background: #ffffff; color: #1f1e1d; margin: 0; padding: 36px; line-height: 1.6; }}
  .sheet {{ max-width: 760px; margin: 0 auto; border: 1px solid #e5e1d8; border-radius: 18px; padding: 32px 36px; }}
  .kicker {{ font-size: 11px; font-weight: 700; letter-spacing: 0.09em; text-transform: uppercase; color: #a72424; }}
  h1 {{ font-family: 'Newsreader', Georgia, serif; font-weight: 400; font-size: 30px; margin: 6px 0 4px; color: #1f1e1d; }}
  .meta {{ font-size: 13px; color: #6b675f; margin-bottom: 22px; padding-bottom: 14px; border-bottom: 1px solid #e5e1d8; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin: 18px 0 22px; }}
  .kpi {{ background: #f3f1ea; border: 1px solid #e5e1d8; border-radius: 14px; padding: 14px 16px; }}
  .kpi .lbl {{ font-size: 11px; font-weight: 600; color: #6b675f; text-transform: uppercase; letter-spacing: 0.05em; }}
  .kpi .val {{ font-size: 24px; font-weight: 700; color: #a72424; margin: 4px 0 2px; }}
  .kpi .val.dark {{ color: #1f1e1d; }}
  .kpi .sub {{ font-size: 12px; color: #6b675f; }}
  .diag {{ background: {bg_diag}; border: 1px solid #e5e1d8; border-left: 4px solid {borde_diag}; border-radius: 12px; padding: 14px 16px; margin: 18px 0; font-size: 14px; }}
  .sec {{ margin-top: 20px; }}
  .sec h3 {{ font-size: 14px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: #333333; margin: 0 0 6px; }}
  .sec p, .sec li {{ font-size: 14px; color: #1f1e1d; margin: 4px 0; }}
  .foot {{ margin-top: 28px; padding-top: 14px; border-top: 1px solid #e5e1d8; font-size: 11.5px; color: #6b675f; }}
  @media print {{ body {{ padding: 0; }} .sheet {{ border: none; }} }}
</style>
</head>
<body>
  <div class="sheet">
    <div class="kicker">LoomPy · Informe de Captación (CABA · Venta)</div>
    <h1>{esc(ubicacion)}</h1>
    <div class="meta">{esc(detalles_inmueble)} · Fecha: {esc(fecha_str)}</div>
    <div class="grid">
      <div class="kpi">
        <div class="lbl">Precio sugerido de publicación</div>
        <div class="val">USD {precio_sugerido:,.0f}</div>
        <div class="sub">USD {usd_m2:,.0f} por m²</div>
      </div>
      <div class="kpi">
        <div class="lbl">Rango competitivo</div>
        <div class="val dark">USD {piso:,.0f} – {techo:,.0f}</div>
        <div class="sub">Calibrado por barrio en CABA</div>
      </div>
      {fila_dueno_html}
    </div>
    <div class="diag"><strong>Diagnóstico comercial:</strong> {esc(diagnostico)}</div>
    <div class="sec"><h3>Evidencia de mercado</h3><p>{esc(arg_mercado)}</p></div>
    {entorno_html}
    <div class="sec"><h3>Estrategia recomendada para la captación</h3><p>{esc(estrategia)}</p></div>
    <div class="foot">Generado por el Agente Autónomo de Tasación LoomPy. Este informe es una referencia cuantitativa de apoyo para la conversación con el propietario.</div>
  </div>
</body>
</html>"""

    slug = "".join(c if c.isalnum() else "_" for c in barrio.lower()).strip("_") or "caba"
    ruta_md = INFORMES_DIR / f"informe_{slug}_{ident}.md"
    ruta_html = INFORMES_DIR / f"informe_{slug}_{ident}.html"
    try:
        INFORMES_DIR.mkdir(parents=True, exist_ok=True)
        try:
            INFORMES_DIR.chmod(0o777)
        except OSError:
            pass
        ruta_md.write_text(markdown_txt, encoding="utf-8")
        ruta_html.write_text(html_doc, encoding="utf-8")
        try:
            ruta_md.chmod(0o666)
            ruta_html.chmod(0o666)
        except OSError:
            pass
    except PermissionError:
        pass

    return {
        "id": ident,
        "titulo": f"Informe de Captación · {ubicacion}",
        "barrio": barrio,
        "ubicacion": ubicacion,
        "ruta_md": str(ruta_md),
        "ruta_html": str(ruta_html),
        "archivo_html": ruta_html.name,
        "archivo_md": ruta_md.name,
        "markdown": markdown_txt,
        "html": html_doc,
        "semaforo": semaforo,
    }


def construir_herramientas(estado_corrida: dict[str, Any]) -> list:
    """Construye las herramientas LangChain enlazadas al estado compartido de la corrida actual."""
    from langchain_core.tools import tool

    @tool
    def sugerir_precio(
        barrio: str,
        tipologia: str,
        metros: float,
        ambientes: int = 3,
        banos: int = 1,
        precio_dueno: float = 0,
        descripcion: str = "",
        direccion: str = "",
    ) -> str:
        """Sugiere precio de publicación para una captación en CABA. Tipología: Departamento, PH o Casa. Metros totales. Precio del dueño en USD (0 si no se conoce). Pasá `direccion` si el usuario dio calle/altura o esquina en CABA."""
        from src.predict import sugerir

        geo = geocodificar_caba(barrio=barrio, direccion=direccion, tipologia=tipologia)
        lat_geo = geo["lat"] if geo["precision"] == "exacta" else None
        lon_geo = geo["lon"] if geo["precision"] == "exacta" else None

        resultado = sugerir(
            barrio=barrio,
            tipologia=tipologia,
            metros=metros,
            ambientes=ambientes,
            banos=banos,
            precio_dueno=precio_dueno or None,
            descripcion=descripcion or None,
            lat=lat_geo,
            lon=lon_geo,
        )
        resultado["lat"] = geo["lat"]
        resultado["lon"] = geo["lon"]
        resultado["precision_geo"] = geo["precision"]
        resultado["direccion_normalizada"] = geo["direccion_normalizada"]

        # Actualizar memoria de corto plazo y persistir en largo plazo
        estado_corrida["contexto_sesion"] = actualizar_contexto_inmueble(
            estado_corrida.get("contexto_sesion"),
            {
                "barrio": barrio,
                "direccion": direccion or geo.get("direccion_normalizada"),
                "tipologia": tipologia,
                "metros": metros,
                "ambientes": ambientes,
                "banos": banos,
                "precio_dueno": precio_dueno or None,
                "descripcion": descripcion or None,
                "lat": geo["lat"],
                "lon": geo["lon"],
            },
            resultado_sugerencia=resultado,
        )
        registrar_tasacion_lp(
            resultado,
            direccion=direccion or geo.get("direccion_normalizada"),
            descripcion=descripcion,
        )
        estado_corrida["ultima_sugerencia"] = resultado

        # Construir especificación del mapa animado centrado en este inmueble/barrio
        mapa = spec_mapa_inmueble(
            sugerencia=resultado,
            lat=geo["lat"],
            lon=geo["lon"],
            direccion_normalizada=geo["direccion_normalizada"],
            precision=geo["precision"],
        )
        if mapa is not None:
            estado_corrida["mapa_spec"] = mapa

        return json.dumps(resultado, ensure_ascii=False)

    @tool
    def consultar_sql(pregunta_sql: str) -> str:
        """Responde una pregunta analítica o histórica sobre CABA consultando la capa Gold. IMPORTANTE: `pregunta_sql` debe ser la pregunta en español en lenguaje natural (NUNCA pases una sentencia SELECT/SQL)."""
        import re
        from src.text2sql import responder as sql

        texto_consulta = (pregunta_sql or "").strip()
        pregunta_original = str(estado_corrida.get("pregunta_usuario") or "").strip()
        es_sql_crudo = bool(re.match(r"^\s*(select|with)\b", texto_consulta, re.IGNORECASE))

        # Si el modelo pasó SQL crudo en vez de una pregunta en español, usar la pregunta original del usuario
        consulta_efectiva = pregunta_original if (es_sql_crudo and pregunta_original) else texto_consulta
        salida = sql(consulta_efectiva)

        # Si falló o dio 0 filas y la consulta era distinta de la pregunta del usuario, reintentar con la pregunta del usuario
        if (salida.get("error") or not salida.get("filas")) and pregunta_original and consulta_efectiva != pregunta_original:
            salida_orig = sql(pregunta_original)
            if not salida_orig.get("error") and salida_orig.get("filas"):
                salida = salida_orig
                consulta_efectiva = pregunta_original

        subtitulo_mapa = pregunta_original if es_sql_crudo else consulta_efectiva
        if estado_corrida.get("mapa_spec") is None and salida.get("filas"):
            mapa_sql = spec_mapa_barrios_sql(subtitulo_mapa, salida["filas"])
            if mapa_sql is not None:
                estado_corrida["mapa_spec"] = mapa_sql
        return json.dumps(salida, ensure_ascii=False, default=str)

    @tool
    def consultar_manual(pregunta_manual: str) -> str:
        """Busca en el manual de tasación de LoomPy y devuelve fragmentos con sus IDs para citar."""
        from src.rag import consultar

        return json.dumps(consultar(pregunta_manual), ensure_ascii=False, default=str)

    @tool
    def consultar_memoria_largo_plazo(barrio: str = "", tipologia: str = "") -> str:
        """Consulta precedentes históricos entre sesiones: alertas HITL aprobadas o rechazadas con motivo humano y tasaciones guardadas previamente."""
        datos = consultar_precedentes_lp(barrio=barrio, tipologia=tipologia, limite=6)
        return json.dumps(datos, ensure_ascii=False, default=str)

    @tool
    def proponer_alerta(
        barrio: str,
        tipologia: str,
        precio_dueno: float,
        precio_sugerido: float,
        techo: float,
        motivo: str,
        metros: float = 0,
    ) -> str:
        """Registra una alerta HITL en estado 'propuesta' cuando el pedido del dueño supera +15% el techo del rango. Nunca la aprueba automáticamente."""
        metros_val = float(metros) if metros else (estado_corrida.get("contexto_sesion") or {}).get("metros")
        fila = proponer_alerta_hitl(
            barrio=barrio,
            tipologia=tipologia,
            precio_dueno=precio_dueno,
            precio_sugerido=precio_sugerido,
            techo=techo,
            motivo=motivo,
            metros=metros_val,
        )
        estado_corrida.setdefault("alertas_propuestas", []).append(fila)
        return json.dumps(fila, ensure_ascii=False)

    @tool
    def generar_informe_propietario(
        barrio: str,
        tipologia: str,
        metros: float,
        precio_sugerido: float,
        piso: float,
        techo: float,
        usd_m2: float,
        precio_dueno: float = 0,
        direccion: str = "",
        argumentos_mercado: str = "",
        recomendacion_estrategia: str = "",
    ) -> str:
        """Genera un Informe Ejecutivo de Captación (HTML/Markdown descargable) para presentarle al propietario con datos del modelo y del mercado."""
        ultima = estado_corrida.get("ultima_sugerencia") or {}
        ctx = estado_corrida.get("contexto_sesion") or {}
        informe = generar_dossier_propietario(
            barrio=barrio,
            tipologia=tipologia,
            metros=metros,
            precio_sugerido=precio_sugerido,
            piso=piso,
            techo=techo,
            usd_m2=usd_m2,
            precio_dueno=precio_dueno,
            direccion=direccion or ctx.get("direccion") or "",
            argumentos_mercado=argumentos_mercado,
            recomendacion_estrategia=recomendacion_estrategia,
            ambientes=ctx.get("ambientes"),
            comparable_usd_m2=ultima.get("comparable_usd_m2"),
            dist_subte_m=ultima.get("dist_subte_m"),
            dist_verde_m=ultima.get("dist_verde_m"),
        )
        estado_corrida["informe"] = informe
        # Devolver metadatos compactos al LLM (sin el HTML entero para ahorrar tokens)
        resumen_llm = {
            "id": informe["id"],
            "titulo": informe["titulo"],
            "archivo_html": informe["archivo_html"],
            "archivo_md": informe["archivo_md"],
            "semaforo": informe["semaforo"],
            "listo_para_descarga": True,
        }
        return json.dumps(resumen_llm, ensure_ascii=False)

    return [
        sugerir_precio,
        consultar_sql,
        consultar_manual,
        consultar_memoria_largo_plazo,
        proponer_alerta,
        generar_informe_propietario,
    ]
