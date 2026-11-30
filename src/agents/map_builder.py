"""Constructor de mapa animado interactivo exclusivo de CABA (Leaflet.js + flyTo) alineado al diseño de LoomPy."""

from __future__ import annotations

import json
from typing import Any

from src.agents.geocoding import (
    CABA_BOUNDS,
    CABA_CENTER,
    buscar_comparables_cercanos,
    en_caba,
    poi_cercanos,
    resolver_barrios_sql,
)


def spec_mapa_inmueble(
    sugerencia: dict[str, Any],
    lat: float,
    lon: float,
    direccion_normalizada: str = "",
    precision: str = "barrio",
) -> dict[str, Any] | None:
    """Genera el payload estructurado del mapa animado para una tasación puntual en CABA."""
    if not en_caba(lat, lon):
        return None
    barrio = str(sugerencia.get("barrio") or "")
    tipologia = str(sugerencia.get("tipologia") or "")
    comparables = buscar_comparables_cercanos(
        lat=lat, lon=lon, barrio=barrio, tipologia=tipologia, radio_m=850.0, limite=14
    )
    pois = poi_cercanos(lat, lon)
    return {
        "modo": "inmueble",
        "titulo": direccion_normalizada or f"{barrio}, CABA",
        "subtitulo": f"{tipologia} · {sugerencia.get('metros', 0):g} m² · {barrio}",
        "precision": precision,
        "lat": round(float(lat), 6),
        "lon": round(float(lon), 6),
        "zoom_destino": 16.0 if precision == "exacta" else 14.6,
        "precio_sugerido": sugerencia.get("precio_sugerido"),
        "usd_m2": sugerencia.get("usd_m2"),
        "piso": sugerencia.get("piso"),
        "techo": sugerencia.get("techo"),
        "precio_dueno": sugerencia.get("precio_dueno"),
        "alerta_sobreprecio": bool(sugerencia.get("alerta_sobreprecio")),
        "dist_subte_m": sugerencia.get("dist_subte_m"),
        "dist_verde_m": sugerencia.get("dist_verde_m"),
        "comparables": comparables,
        "subte": pois.get("subte"),
        "verde": pois.get("verde"),
    }


def spec_mapa_barrios_sql(
    pregunta: str,
    filas: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Genera el payload del mapa animado multi-barrio en CABA a partir de una consulta Text-to-SQL."""
    import re

    puntos = resolver_barrios_sql(filas, limite=18)
    if not puntos:
        return None
    texto = (pregunta or "").strip()
    if not texto or re.search(r"\b(select|from|where|group\s+by|avg\(|median\()\b", texto, re.IGNORECASE):
        subtitulo = f"Comparativa histórica en {len(puntos)} barrio(s) de CABA"
    else:
        subtitulo = texto[:88]
    return {
        "modo": "barrios",
        "titulo": "Distribución por barrio en CABA",
        "subtitulo": subtitulo,
        "precision": "barrios",
        "barrios": puntos,
    }


def construir_html_mapa(spec: dict[str, Any], altura_px: int = 380) -> str:
    """Devuelve HTML autocontenido con Leaflet.js, OpenStreetMap (sin API key), animación flyTo y estética LoomPy."""
    datos_json = json.dumps(spec, ensure_ascii=False).replace("</", "<\\/")
    bounds_json = json.dumps([list(CABA_BOUNDS[0]), list(CABA_BOUNDS[1])])
    center_json = json.dumps(list(CABA_CENTER))

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700&display=swap" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%;
    height: {altura_px}px;
    overflow: hidden;
    font-family: 'Manrope', -apple-system, BlinkMacSystemFont, sans-serif;
    background: transparent;
    color: #333333;
  }}
  #wrap {{
    position: relative;
    width: 100%;
    height: {altura_px - 4}px;
    border-radius: 16px;
    overflow: hidden;
    border: 1px solid #333333;
    box-shadow: 0 2px 0 0 #333333;
    background: #f0f0f0;
  }}
  #map {{
    width: 100%;
    height: 100%;
    z-index: 1;
    background: #f0f0f0;
  }}
  /* Filtro suave LoomPy sobre tiles de OpenStreetMap (tono neutro/crema sin necesitar API key) */
  .leaflet-tile-pane {{
    filter: saturate(0.22) brightness(1.03) contrast(0.96);
  }}
  .lp-card {{
    position: absolute;
    top: 10px;
    left: 10px;
    z-index: 500;
    background: rgba(255, 255, 255, 0.96);
    border: 1px solid #333333;
    box-shadow: 0 2px 0 0 #333333;
    border-radius: 10px;
    padding: 7px 10px;
    max-width: 235px;
  }}
  .lp-kicker {{
    font-size: 9.5px;
    font-weight: 700;
    letter-spacing: 0.07em;
    text-transform: uppercase;
    color: #a72424;
    margin-bottom: 1px;
  }}
  .lp-title {{
    font-size: 12px;
    font-weight: 700;
    color: #333333;
    line-height: 1.2;
  }}
  .lp-sub {{
    font-size: 10.5px;
    color: #5a5a5a;
    margin-top: 1px;
    line-height: 1.25;
  }}
  .lp-price {{
    margin-top: 4px;
    padding-top: 4px;
    border-top: 1px solid #e0e0e0;
    font-size: 12.5px;
    font-weight: 700;
    color: #a72424;
  }}
  .lp-price span {{
    display: block;
    font-size: 10px;
    font-weight: 500;
    color: #5a5a5a;
    margin-top: 1px;
  }}
  .lp-btn {{
    position: absolute;
    top: 12px;
    right: 12px;
    z-index: 500;
    background: #ffffff;
    border: 1px solid #333333;
    box-shadow: 0 2px 0 0 #333333;
    color: #333333;
    border-radius: 10px;
    padding: 6px 12px;
    font-family: inherit;
    font-size: 11.5px;
    font-weight: 600;
    cursor: pointer;
    transition: transform 0.08s ease, background 0.12s ease;
  }}
  .lp-btn:hover {{
    background: #a72424;
    color: #ffffff;
  }}
  .lp-btn:active {{
    transform: translateY(1px);
    box-shadow: 0 1px 0 0 #333333;
  }}
  .lp-legend {{
    position: absolute;
    bottom: 10px;
    left: 12px;
    z-index: 500;
    display: flex;
    flex-wrap: wrap;
    gap: 9px;
    background: #ffffff;
    border: 1px solid #333333;
    box-shadow: 0 1px 0 0 #333333;
    border-radius: 999px;
    padding: 4px 11px;
    font-size: 10.5px;
    font-weight: 600;
    color: #333333;
  }}
  .lp-leg-item {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }}
  .lp-dot {{
    width: 8px;
    height: 8px;
    border-radius: 999px;
    display: inline-block;
  }}
  /* Marcador pulsante rojo LoomPy */
  .lp-pulse-wrap {{
    position: relative;
    width: 24px;
    height: 24px;
  }}
  .lp-pulse-ring {{
    position: absolute;
    inset: 0;
    border-radius: 999px;
    background: rgba(167, 36, 36, 0.3);
    animation: lpPulse 2s ease-out infinite;
  }}
  .lp-pulse-core {{
    position: absolute;
    top: 5px;
    left: 5px;
    width: 14px;
    height: 14px;
    border-radius: 999px;
    background: #a72424;
    border: 2.5px solid #ffffff;
    box-shadow: 0 2px 6px rgba(51, 51, 51, 0.45);
  }}
  @keyframes lpPulse {{
    0% {{ transform: scale(0.75); opacity: 0.95; }}
    70% {{ transform: scale(2.15); opacity: 0; }}
    100% {{ transform: scale(2.15); opacity: 0; }}
  }}
  .leaflet-popup-content-wrapper {{
    border-radius: 12px !important;
    border: 1px solid #333333 !important;
    box-shadow: 0 2px 0 0 #333333 !important;
    font-family: 'Manrope', sans-serif !important;
  }}
  .leaflet-popup-content {{
    margin: 9px 12px !important;
    font-size: 12px !important;
    line-height: 1.45 !important;
    color: #333333 !important;
  }}
  .leaflet-control-attribution {{
    font-size: 9px !important;
    background: rgba(255, 255, 255, 0.8) !important;
  }}
</style>
</head>
<body>
<div id="wrap">
  <div id="map"></div>
  <div id="card" class="lp-card"></div>
  <button id="replay" class="lp-btn" type="button">↻ Reproducir zoom</button>
  <div id="legend" class="lp-legend"></div>
</div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
(function() {{
  const SPEC = {datos_json};
  const CABA_BOUNDS = {bounds_json};
  const CABA_CENTER = {center_json};

  function fmtUSD(n) {{
    if (n === null || n === undefined || isNaN(n)) return '—';
    return 'USD ' + Math.round(Number(n)).toLocaleString('es-AR');
  }}

  function esc(s) {{
    return String(s ?? '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
  }}

  const map = L.map('map', {{
    center: CABA_CENTER,
    zoom: 11.4,
    minZoom: 11,
    maxZoom: 18,
    maxBounds: CABA_BOUNDS,
    maxBoundsViscosity: 1.0,
    zoomControl: false,
    preferCanvas: true
  }});

  L.control.zoom({{ position: 'bottomright' }}).addTo(map);

  // Servidor oficial abierto de OpenStreetMap (no requiere API key ni Referer en iframes srcdoc)
  const osmLayer = L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
    maxZoom: 19,
    attribution: '&copy; OpenStreetMap · Alcance CABA'
  }}).addTo(map);

  // Respaldo automático a Esri World Gray Canvas si algún tile de OSM falla
  let fallbackActivo = false;
  osmLayer.on('tileerror', function() {{
    if (!fallbackActivo) {{
      fallbackActivo = true;
      L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
        maxZoom: 16,
        attribution: '&copy; Esri · Alcance CABA'
      }}).addTo(map);
    }}
  }});

  // Polígono del perímetro de CABA (Av. Gral. Paz, Riachuelo y Río de la Plata)
  const CABA_POLYGON = [
    [-34.5350, -58.4670], [-34.5445, -58.4875], [-34.5555, -58.5045],
    [-34.5680, -58.5150], [-34.5855, -58.5260], [-34.6020, -58.5295],
    [-34.6155, -58.5310], [-34.6370, -58.5290], [-34.6540, -58.5285],
    [-34.6695, -58.5110], [-34.6870, -58.4930], [-34.6995, -58.4770],
    [-34.7052, -58.4605], [-34.6975, -58.4465], [-34.6635, -58.4215],
    [-34.6590, -58.4040], [-34.6565, -58.3875], [-34.6455, -58.3740],
    [-34.6390, -58.3535], [-34.6245, -58.3485], [-34.5975, -58.3610],
    [-34.5810, -58.3720], [-34.5680, -58.3930], [-34.5530, -58.4190],
    [-34.5400, -58.4420], [-34.5350, -58.4670]
  ];
  const OUTER_WORLD = [[-35.2, -59.2], [-35.2, -57.8], [-34.0, -57.8], [-34.0, -59.2]];

  // Máscara exterior que atenúa el Conurbano (GBA) y deja CABA nítida
  L.polygon([OUTER_WORLD, CABA_POLYGON], {{
    stroke: false,
    fillColor: '#f3f1ea',
    fillOpacity: 0.72,
    interactive: false
  }}).addTo(map);

  // Contorno punteado sutil del límite oficial de CABA
  L.polygon(CABA_POLYGON, {{
    color: '#a72424',
    weight: 1.8,
    opacity: 0.55,
    dashArray: '5 4',
    fill: false,
    interactive: false
  }}).addTo(map);

  // Recalcular tamaño cuando Streamlit termina de montar el iframe
  const mapDiv = document.getElementById('map');
  if (window.ResizeObserver && mapDiv) {{
    new ResizeObserver(() => map.invalidateSize(false)).observe(mapDiv);
  }}
  [120, 400, 950].forEach(ms => setTimeout(() => map.invalidateSize(false), ms));

  const cardEl = document.getElementById('card');
  const legendEl = document.getElementById('legend');
  let targetAction = function() {{}};

  if (SPEC.modo === 'inmueble') {{
    const badge = SPEC.precision === 'exacta' ? 'Ubicación exacta · CABA' : 'Barrio en CABA';
    let priceHtml = '';
    if (SPEC.precio_sugerido) {{
      priceHtml = `<div class="lp-price">${{fmtUSD(SPEC.precio_sugerido)}}` +
        `<span>${{Math.round(SPEC.usd_m2 || 0).toLocaleString('es-AR')}} USD/m² · Rango ${{fmtUSD(SPEC.piso)}} – ${{fmtUSD(SPEC.techo)}}</span></div>`;
    }}
    cardEl.innerHTML =
      `<div class="lp-kicker">${{esc(badge)}}</div>` +
      `<div class="lp-title">${{esc(SPEC.titulo)}}</div>` +
      `<div class="lp-sub">${{esc(SPEC.subtitulo)}}</div>` +
      priceHtml;

    // Radio caminable 500m
    L.circle([SPEC.lat, SPEC.lon], {{
      radius: 500,
      color: '#a72424',
      weight: 1.3,
      dashArray: '4 4',
      fillColor: '#a72424',
      fillOpacity: 0.06
    }}).addTo(map);

    // Comparables cercanos de Gold
    (SPEC.comparables || []).forEach(comp => {{
      const m = L.circleMarker([comp.lat, comp.lon], {{
        radius: 5.5,
        color: '#ffffff',
        weight: 1.5,
        fillColor: '#1f4b82',
        fillOpacity: 0.88
      }}).addTo(map);
      const amb = comp.ambientes ? `${{comp.ambientes}} amb · ` : '';
      const m2 = comp.metros ? `${{Math.round(comp.metros)}} m²` : '';
      m.bindPopup(
        `<strong>Comparable · ${{esc(comp.barrio)}}</strong><br/>` +
        `${{esc(comp.tipologia)}} · ${{amb}}${{m2}}<br/>` +
        `Tasación: <strong>${{fmtUSD(comp.precio_usd)}}</strong> (${{Math.round(comp.usd_m2 || 0).toLocaleString('es-AR')}} USD/m²)<br/>` +
        `<span style="color:#5a5a5a">A ${{comp.dist_m}} m del inmueble</span>`
      );
    }});

    // POI: Subte más cercano
    if (SPEC.subte && SPEC.subte.lat && SPEC.subte.lon) {{
      L.polyline([[SPEC.lat, SPEC.lon], [SPEC.subte.lat, SPEC.subte.lon]], {{
        color: '#8f4b00',
        weight: 1.6,
        dashArray: '3 5',
        opacity: 0.8
      }}).addTo(map);
      L.circleMarker([SPEC.subte.lat, SPEC.subte.lon], {{
        radius: 6,
        color: '#ffffff',
        weight: 1.5,
        fillColor: '#d97706',
        fillOpacity: 0.95
      }}).addTo(map).bindPopup(
        `<strong>Subte ${{esc(SPEC.subte.nombre)}}</strong><br/>A ${{SPEC.subte.dist_m}} m`
      );
    }}

    // POI: Espacio verde más cercano
    if (SPEC.verde && SPEC.verde.lat && SPEC.verde.lon) {{
      L.circleMarker([SPEC.verde.lat, SPEC.verde.lon], {{
        radius: 6,
        color: '#ffffff',
        weight: 1.5,
        fillColor: '#2f6b45',
        fillOpacity: 0.92
      }}).addTo(map).bindPopup(
        `<strong>${{esc(SPEC.verde.nombre)}}</strong><br/>A ${{SPEC.verde.dist_m}} m`
      );
    }}

    // Pin principal pulsante LoomPy
    const pulseIcon = L.divIcon({{
      className: '',
      html: '<div class="lp-pulse-wrap"><div class="lp-pulse-ring"></div><div class="lp-pulse-core"></div></div>',
      iconSize: [24, 24],
      iconAnchor: [12, 12]
    }});
    const mainMarker = L.marker([SPEC.lat, SPEC.lon], {{ icon: pulseIcon, zIndexOffset: 1000 }}).addTo(map);
    mainMarker.bindPopup(
      `<strong>${{esc(SPEC.titulo)}}</strong><br/>` +
      `${{esc(SPEC.subtitulo)}}<br/>` +
      (SPEC.precio_sugerido ? `Sugerido: <strong style="color:#a72424">${{fmtUSD(SPEC.precio_sugerido)}}</strong>` : '') +
      (SPEC.precio_dueno ? `<br/>Pedido dueño: ${{fmtUSD(SPEC.precio_dueno)}}` : '')
    );

    const legItems = [
      '<span class="lp-leg-item"><span class="lp-dot" style="background:#a72424"></span>Inmueble</span>',
      `<span class="lp-leg-item"><span class="lp-dot" style="background:#1f4b82"></span>Comparables (${{(SPEC.comparables || []).length}})</span>`
    ];
    if (SPEC.subte) legItems.push('<span class="lp-leg-item"><span class="lp-dot" style="background:#d97706"></span>Subte</span>');
    if (SPEC.verde) legItems.push('<span class="lp-leg-item"><span class="lp-dot" style="background:#2f6b45"></span>Espacio verde</span>');
    legendEl.innerHTML = legItems.join('');

    targetAction = function() {{
      map.invalidateSize(false);
      map.flyTo([SPEC.lat, SPEC.lon], SPEC.zoom_destino || 15.2, {{
        duration: 1.85,
        easeLinearity: 0.25
      }});
      setTimeout(() => mainMarker.openPopup(), 1950);
    }};
  }} else {{
    const barrios = SPEC.barrios || [];
    cardEl.innerHTML =
      `<div class="lp-kicker">Mapa CABA · Histórico Gold</div>` +
      `<div class="lp-title">${{esc(SPEC.titulo)}}</div>` +
      `<div class="lp-sub">${{esc(SPEC.subtitulo)}}</div>`;

    const valores = barrios.map(b => b.valor).filter(v => v !== null && !isNaN(v));
    const vmax = valores.length ? Math.max(...valores) : 1;
    const vmin = valores.length ? Math.min(...valores) : 0;
    const latlngs = [];

    barrios.forEach(b => {{
      latlngs.push([b.lat, b.lon]);
      let radio = 10;
      if (b.valor !== null && vmax > vmin) {{
        radio = 8 + ((b.valor - vmin) / (vmax - vmin)) * 12;
      }}
      const filasDetalle = Object.entries(b.detalle || {{}})
        .slice(0, 4)
        .map(([k, v]) => `${{esc(k)}}: <strong>${{esc(typeof v === 'number' ? Number(v).toLocaleString('es-AR', {{maximumFractionDigits: 2}}) : v)}}</strong>`)
        .join('<br/>');
      L.circleMarker([b.lat, b.lon], {{
        radius: radio,
        color: '#a72424',
        weight: 1.6,
        fillColor: '#a72424',
        fillOpacity: 0.36
      }}).addTo(map).bindPopup(`<strong>${{esc(b.barrio)}}</strong><br/>${{filasDetalle}}`);
    }});

    legendEl.innerHTML =
      `<span class="lp-leg-item"><span class="lp-dot" style="background:#a72424"></span>${{barrios.length}} barrio(s) de CABA</span>`;

    targetAction = function() {{
      map.invalidateSize(false);
      if (latlngs.length === 1) {{
        map.flyTo(latlngs[0], 14.3, {{ duration: 1.7, easeLinearity: 0.25 }});
      }} else if (latlngs.length > 1) {{
        map.flyToBounds(L.latLngBounds(latlngs), {{
          duration: 1.7,
          maxZoom: 14.0,
          paddingTopLeft: [245, 75],
          paddingBottomRight: [35, 45]
        }});
      }}
    }};
  }}

  setTimeout(targetAction, 420);

  document.getElementById('replay').addEventListener('click', function() {{
    map.closePopup();
    map.invalidateSize(false);
    map.setView(CABA_CENTER, 11.4, {{ animate: false }});
    setTimeout(targetAction, 240);
  }});
}})();
</script>
</body>
</html>"""
