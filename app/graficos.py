"""Gráficos interactivos con Apache ECharts integrados al sistema visual de LoomPy."""

from __future__ import annotations

import json
import uuid
from typing import Any

import streamlit.components.v1 as components

from app.estilo import NEGRO, ROJO

ECHARTS_CDN = "https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"


def render_echarts(
    option: dict[str, Any],
    *,
    height: int = 420,
    tooltip_formatter_js: str | None = None,
    label_formatter_js: str | None = None,
) -> None:
    """Renderiza una configuración de Apache ECharts en un contenedor HTML/SVG responsive.

    Permite inyectar funciones JS personalizadas para `tooltip.formatter` y
    `series[0].label.formatter` sin depender de wrappers externos.
    """
    chart_id = f"loompy-chart-{uuid.uuid4().hex[:10]}"
    option_json = json.dumps(option, ensure_ascii=False).replace("</", "<\\/")

    extras_js: list[str] = []
    if tooltip_formatter_js:
        extras_js.append(
            "option.tooltip = option.tooltip || {};\n"
            f"option.tooltip.formatter = {tooltip_formatter_js};"
        )
    if label_formatter_js:
        extras_js.append(
            "if (option.series && option.series.length > 0) {\n"
            "  option.series[0].label = option.series[0].label || {};\n"
            f"  option.series[0].label.formatter = {label_formatter_js};\n"
            "}"
        )

    extras_block = "\n".join(extras_js)

    html_doc = f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <style>
    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }}
    html, body {{
      width: 100%;
      height: 100%;
      background: transparent;
      font-family: 'Manrope', -apple-system, BlinkMacSystemFont, sans-serif;
      color: {NEGRO};
      overflow: hidden;
    }}
    .chart-card {{
      width: 100%;
      height: {height}px;
      background: #ffffff;
      border: 1.5px solid #f0f0f0;
      border-radius: 20px;
      padding: 16px 18px 12px 14px;
      box-shadow: 0 2px 12px rgba(51, 51, 51, 0.04);
    }}
    #{chart_id} {{
      width: 100%;
      height: 100%;
    }}
    .chart-fallback {{
      display: none;
      width: 100%;
      height: 100%;
      align-items: center;
      justify-content: center;
      color: #5a5a5a;
      font-size: 14px;
      text-align: center;
      padding: 24px;
    }}
  </style>
</head>
<body>
  <div class="chart-card">
    <div id="{chart_id}"></div>
    <div id="{chart_id}-fallback" class="chart-fallback">
      No se pudo cargar Apache ECharts. Verificá tu conexión a internet.
    </div>
  </div>

  <script src="{ECHARTS_CDN}"></script>
  <script>
    (function () {{
      var el = document.getElementById("{chart_id}");
      var fallback = document.getElementById("{chart_id}-fallback");
      if (typeof window.echarts === "undefined") {{
        el.style.display = "none";
        fallback.style.display = "flex";
        return;
      }}

      var chart = window.echarts.init(el, null, {{ renderer: "svg" }});
      var option = {option_json};
      {extras_block}

      chart.setOption(option);

      if (typeof ResizeObserver !== "undefined") {{
        var ro = new ResizeObserver(function () {{
          chart.resize();
        }});
        ro.observe(el);
      }} else {{
        window.addEventListener("resize", function () {{
          chart.resize();
        }});
      }}
    }})();
  </script>
</body>
</html>
"""
    components.html(html_doc, height=height + 6, scrolling=False)


def grafico_mercado_barrios(filas: list[dict[str, Any]], tipologia: str) -> None:
    """Gráfico de barras horizontales interactivo de USD/m² por barrio."""
    barrios = [f["barrio"] for f in filas]
    datos_serie = [
        {
            "value": round(float(f["usd_m2_mediana"]), 1),
            "p25": round(float(f["usd_m2_p25"]), 1),
            "p75": round(float(f["usd_m2_p75"]), 1),
            "n_avisos": int(f["n_avisos"]),
        }
        for f in filas
    ]

    max_val = max((d["value"] for d in datos_serie), default=1000)
    altura = max(420, 30 * len(filas) + 76)

    option: dict[str, Any] = {
        "animationDuration": 650,
        "animationEasing": "cubicOut",
        "textStyle": {
            "fontFamily": "Manrope, -apple-system, BlinkMacSystemFont, sans-serif",
            "color": NEGRO,
        },
        "tooltip": {
            "trigger": "axis",
            "axisPointer": {
                "type": "shadow",
                "shadowStyle": {"color": "rgba(167, 36, 36, 0.05)"},
            },
            "backgroundColor": "#ffffff",
            "borderColor": "#ececec",
            "borderWidth": 1,
            "padding": [12, 14],
            "extraCssText": (
                "border-radius: 14px; "
                "box-shadow: 0 8px 24px rgba(51, 51, 51, 0.12); "
                "font-family: Manrope, sans-serif;"
            ),
        },
        "grid": {
            "left": 14,
            "right": 78,
            "top": 12,
            "bottom": 34,
            "containLabel": True,
        },
        "xAxis": {
            "type": "value",
            "max": round(max_val * 1.14),
            "name": "USD / m²",
            "nameLocation": "middle",
            "nameGap": 24,
            "nameTextStyle": {
                "color": "#5a5a5a",
                "fontSize": 12,
                "fontWeight": 600,
            },
            "axisLine": {"show": False},
            "axisTick": {"show": False},
            "axisLabel": {
                "color": "#5a5a5a",
                "fontSize": 11,
            },
            "splitLine": {
                "lineStyle": {
                    "color": "#f0f0f0",
                    "type": "dashed",
                }
            },
        },
        "yAxis": {
            "type": "category",
            "data": barrios,
            "axisLine": {"show": False},
            "axisTick": {"show": False},
            "axisLabel": {
                "color": NEGRO,
                "fontSize": 12,
                "fontWeight": 500,
                "margin": 12,
            },
        },
        "series": [
            {
                "name": tipologia,
                "type": "bar",
                "data": datos_serie,
                "barMaxWidth": 20,
                "showBackground": True,
                "backgroundStyle": {
                    "color": "#f7f7f7",
                    "borderRadius": [0, 8, 8, 0],
                },
                "itemStyle": {
                    "borderRadius": [0, 8, 8, 0],
                    "color": {
                        "type": "linear",
                        "x": 0,
                        "y": 0,
                        "x2": 1,
                        "y2": 0,
                        "colorStops": [
                            {"offset": 0, "color": "#c93b3b"},
                            {"offset": 1, "color": ROJO},
                        ],
                    },
                },
                "emphasis": {
                    "itemStyle": {
                        "color": "#8a1c1c",
                    }
                },
                "label": {
                    "show": True,
                    "position": "right",
                    "distance": 8,
                    "color": "#5a5a5a",
                    "fontSize": 11,
                    "fontWeight": 600,
                },
            }
        ],
    }

    tooltip_js = """function (params) {
      var p = params[0];
      var d = p.data;
      var fmt = function (v) { return Math.round(v).toLocaleString("es-AR"); };
      return (
        '<div style="min-width:190px;">' +
        '  <div style="font-weight:700;font-size:13px;color:#333333;margin-bottom:6px;">' + p.name + '</div>' +
        '  <div style="display:flex;justify-content:space-between;gap:16px;font-size:12px;margin-bottom:4px;">' +
        '    <span style="color:#5a5a5a;">Mediana</span>' +
        '    <span style="font-weight:700;color:#a72424;">USD ' + fmt(d.value) + ' / m²</span>' +
        '  </div>' +
        '  <div style="display:flex;justify-content:space-between;gap:16px;font-size:12px;margin-bottom:4px;">' +
        '    <span style="color:#5a5a5a;">Piso – Techo</span>' +
        '    <span style="font-weight:600;color:#333333;">USD ' + fmt(d.p25) + ' – ' + fmt(d.p75) + '</span>' +
        '  </div>' +
        '  <div style="display:flex;justify-content:space-between;gap:16px;font-size:11px;color:#8e8e8e;border-top:1px solid #f0f0f0;padding-top:5px;margin-top:5px;">' +
        '    <span>Avisos publicados</span>' +
        '    <span style="font-weight:600;color:#5a5a5a;">' + fmt(d.n_avisos) + '</span>' +
        '  </div>' +
        '</div>'
      );
    }"""

    label_js = """function (p) {
      return "USD " + Math.round(p.value).toLocaleString("es-AR");
    }"""

    render_echarts(
        option,
        height=altura,
        tooltip_formatter_js=tooltip_js,
        label_formatter_js=label_js,
    )


def grafico_motivos_rechazo(motivos: dict[str, int]) -> None:
    """Gráfico de barras horizontales interactivo con los motivos de rechazo."""
    ordenados = sorted(motivos.items(), key=lambda kv: kv[1])
    total = sum(v for _, v in ordenados) or 1

    etiquetas = [k for k, _ in ordenados]
    datos_serie = [
        {
            "value": int(v),
            "pct": round(100.0 * v / total, 1),
        }
        for _, v in ordenados
    ]
    max_val = max((d["value"] for d in datos_serie), default=10)
    altura = max(240, 48 * len(ordenados) + 64)

    option: dict[str, Any] = {
        "animationDuration": 650,
        "animationEasing": "cubicOut",
        "textStyle": {
            "fontFamily": "Manrope, -apple-system, BlinkMacSystemFont, sans-serif",
            "color": NEGRO,
        },
        "tooltip": {
            "trigger": "axis",
            "axisPointer": {
                "type": "shadow",
                "shadowStyle": {"color": "rgba(167, 36, 36, 0.05)"},
            },
            "backgroundColor": "#ffffff",
            "borderColor": "#ececec",
            "borderWidth": 1,
            "padding": [10, 14],
            "extraCssText": (
                "border-radius: 14px; "
                "box-shadow: 0 8px 24px rgba(51, 51, 51, 0.12); "
                "font-family: Manrope, sans-serif;"
            ),
        },
        "grid": {
            "left": 14,
            "right": 110,
            "top": 12,
            "bottom": 28,
            "containLabel": True,
        },
        "xAxis": {
            "type": "value",
            "max": round(max_val * 1.18),
            "axisLine": {"show": False},
            "axisTick": {"show": False},
            "axisLabel": {
                "color": "#5a5a5a",
                "fontSize": 11,
            },
            "splitLine": {
                "lineStyle": {
                    "color": "#f0f0f0",
                    "type": "dashed",
                }
            },
        },
        "yAxis": {
            "type": "category",
            "data": etiquetas,
            "axisLine": {"show": False},
            "axisTick": {"show": False},
            "axisLabel": {
                "color": NEGRO,
                "fontSize": 12,
                "fontWeight": 500,
                "margin": 12,
            },
        },
        "series": [
            {
                "name": "Captaciones rechazadas",
                "type": "bar",
                "data": datos_serie,
                "barMaxWidth": 26,
                "showBackground": True,
                "backgroundStyle": {
                    "color": "#f7f7f7",
                    "borderRadius": [0, 10, 10, 0],
                },
                "itemStyle": {
                    "borderRadius": [0, 10, 10, 0],
                    "color": {
                        "type": "linear",
                        "x": 0,
                        "y": 0,
                        "x2": 1,
                        "y2": 0,
                        "colorStops": [
                            {"offset": 0, "color": "#c93b3b"},
                            {"offset": 1, "color": ROJO},
                        ],
                    },
                },
                "emphasis": {
                    "itemStyle": {
                        "color": "#8a1c1c",
                    }
                },
                "label": {
                    "show": True,
                    "position": "right",
                    "distance": 10,
                    "color": "#5a5a5a",
                    "fontSize": 12,
                    "fontWeight": 600,
                },
            }
        ],
    }

    tooltip_js = """function (params) {
      var p = params[0];
      var d = p.data;
      return (
        '<div style="min-width:170px;">' +
        '  <div style="font-weight:700;font-size:13px;color:#333333;margin-bottom:5px;">' + p.name + '</div>' +
        '  <div style="display:flex;justify-content:space-between;gap:14px;font-size:12px;">' +
        '    <span style="color:#5a5a5a;">Rechazadas</span>' +
        '    <span style="font-weight:700;color:#a72424;">' + d.value.toLocaleString("es-AR") + ' (' + d.pct.toLocaleString("es-AR") + '%)</span>' +
        '  </div>' +
        '</div>'
      );
    }"""

    label_js = """function (p) {
      return p.value.toLocaleString("es-AR") + " (" + p.data.pct.toLocaleString("es-AR") + "%)";
    }"""

    render_echarts(
        option,
        height=altura,
        tooltip_formatter_js=tooltip_js,
        label_formatter_js=label_js,
    )
