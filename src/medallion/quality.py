"""Reportes de calidad e informe de corrida."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import ARTIFACTS, ROOT
from src.medallion.helpers import _json

def _contar_motivos(serie: pd.Series) -> dict:
    conteo: dict[str, int] = {}
    for valor in serie.dropna():
        for motivo in str(valor).split(";"):
            if motivo:
                conteo[motivo] = conteo.get(motivo, 0) + 1
    return dict(sorted(conteo.items(), key=lambda kv: -kv[1]))


def _cobertura_comparables(frame: pd.DataFrame) -> dict:
    if frame.empty or "comparable_usd_m2" not in frame.columns:
        return {"filas": 0, "sin_comparable": 0, "pct_sin_comparable": 0.0, "mediana_comparable_n": None, "top_sin_comparable": []}
    n = int(len(frame))
    sin = int(frame["comparable_usd_m2"].isna().sum())
    pct = round(100.0 * sin / n, 2) if n else 0.0
    med_n = None
    if "comparable_n" in frame.columns and frame["comparable_n"].notna().any():
        med_n = float(frame["comparable_n"].median())
    top: list[dict] = []
    if {"barrio", "tipologia"}.issubset(frame.columns) and sin:
        agrupado = (
            frame.loc[frame["comparable_usd_m2"].isna()]
            .groupby(["barrio", "tipologia"], dropna=False)
            .size()
            .reset_index(name="sin_comparable")
            .sort_values("sin_comparable", ascending=False)
            .head(8)
        )
        top = [
            {
                "barrio": str(fila.barrio),
                "tipologia": str(fila.tipologia),
                "sin_comparable": int(fila.sin_comparable),
            }
            for fila in agrupado.itertuples(index=False)
        ]
    return {
        "filas": n,
        "sin_comparable": sin,
        "pct_sin_comparable": pct,
        "mediana_comparable_n": med_n,
        "top_sin_comparable": top,
    }


def _exportar_informe_calidad(reporte: dict) -> list[Path]:
    """Escribe JSON + Markdown legibles al final de cada corrida."""
    carpeta = ARTIFACTS / "auditoria"
    carpeta.mkdir(parents=True, exist_ok=True)
    json_path = carpeta / "informe_calidad.json"
    md_path = carpeta / "informe_calidad.md"
    docs_path = ROOT / "docs" / "informe_calidad_ultima_corrida.md"

    filas = reporte.get("auditoria_filas", {})
    conteos = reporte.get("conteos", {})
    cob = reporte.get("cobertura_comparables", {})
    motivos = filas.get("por_motivo") or {}
    total_motivos = sum(int(v) for v in motivos.values()) or 1
    umbrales = reporte.get("umbrales_tasacion_usd_m2") or {}
    en_alcance = int(filas.get("en_alcance") or 0)
    cuarentena = int(filas.get("cuarentena") or 0)
    pasan = int(filas.get("pasan") or 0)
    tasa_c = round(100.0 * cuarentena / en_alcance, 1) if en_alcance else 0.0

    payload = {
        "generado_en": reporte.get("generado_en"),
        "publicado": reporte.get("publicado"),
        "motivo_no_publica": reporte.get("motivo_no_publica"),
        "embudo": {
            "captaciones": conteos.get("captaciones"),
            "fuera_de_alcance": conteos.get("fuera_de_alcance"),
            "en_alcance": en_alcance,
            "pasan_gold": pasan,
            "cuarentena": cuarentena,
            "tasa_cuarentena_pct": tasa_c,
            "mercado_dedup": conteos.get("mercado_dedup"),
        },
        "cuarentena_por_motivo": motivos,
        "auditoria_dataset": reporte.get("auditoria_dataset"),
        "umbrales_tasacion_usd_m2": umbrales,
        "tasa_duplicados_avisos": reporte.get("tasa_duplicados_avisos"),
        "cobertura_comparables": cob,
        "barrios_sin_delito": reporte.get("barrios_sin_delito"),
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=_json), encoding="utf-8")

    lineas_motivos = []
    for motivo, n in motivos.items():
        pct = 100.0 * int(n) / total_motivos
        lineas_motivos.append(f"| `{motivo}` | {int(n):,} | {pct:.1f}% |".replace(",", "."))

    lineas_gates = []
    for control in reporte.get("auditoria_dataset") or []:
        pasa = "sí" if control.get("pasa") else "no"
        lineas_gates.append(
            f"| `{control.get('control')}` | {control.get('valor')} | {control.get('umbral')} | {pasa} |"
        )

    lineas_top = []
    for fila in cob.get("top_sin_comparable") or []:
        lineas_top.append(
            f"| {fila['barrio']} | {fila['tipologia']} | {fila['sin_comparable']} |"
        )
    if not lineas_top:
        lineas_top.append("| — | — | 0 |")

    p01 = umbrales.get("p01")
    p99 = umbrales.get("p99")
    p01_txt = f"{p01:.0f}" if isinstance(p01, (int, float)) else "—"
    p99_txt = f"{p99:.0f}" if isinstance(p99, (int, float)) else "—"
    med_n = cob.get("mediana_comparable_n")
    med_txt = f"{med_n:.0f}" if isinstance(med_n, (int, float)) else "—"

    md = f"""# Informe de calidad · última corrida

**Corrida:** `{reporte.get('generado_en')}`  
**Fuente:** generado automáticamente por `python -m src.pipeline`  
**También en:** `artifacts/auditoria/informe_calidad.json`  
**Resultado:** `publicado: {reporte.get('publicado')}`

## Embudo

| Etapa | Filas |
| --- | ---: |
| Captaciones CRM (total) | {conteos.get('captaciones', '—')} |
| Fuera de alcance | {conteos.get('fuera_de_alcance', '—')} |
| En alcance CABA | {en_alcance} |
| Pasan auditoría de filas → Gold | {pasan} |
| Cuarentena (con motivo) | {cuarentena} |
| Mercado deduplicado (avisos) | {conteos.get('mercado_dedup', '—')} |

Tasa de cuarentena sobre alcance: **{tasa_c}%**. No se borran: quedan en `data/2-silver/cuarentena/`.

## Desglose de cuarentena por motivo

Los motivos pueden combinarse en una misma fila; la suma de menciones puede superar el total de filas en cuarentena.

| Motivo | Filas (menciones) | % sobre menciones |
| --- | ---: | ---: |
{chr(10).join(lineas_motivos) if lineas_motivos else "| — | 0 | — |"}

## Gates de dataset (2.ª auditoría)

| Control | Valor | Umbral | ¿Pasa? |
| --- | ---: | ---: | --- |
{chr(10).join(lineas_gates) if lineas_gates else "| — | — | — | — |"}

Umbrales de etiqueta (p01–p99) de esta corrida: **{p01_txt} – {p99_txt}** USD/m².  
Tasa de duplicados de avisos (antes de dedup): **{float(reporte.get('tasa_duplicados_avisos') or 0):.3f}**.

## Cobertura de comparables en Gold

| Métrica | Valor |
| --- | ---: |
| Filas Gold | {cob.get('filas', 0)} |
| Sin `comparable_usd_m2` | {cob.get('sin_comparable', 0)} |
| % sin comparable | **{cob.get('pct_sin_comparable', 0)}%** |
| Mediana de `comparable_n` | {med_txt} |

No se inventa mediana. Top barrios/tipologías sin comparable:

| Barrio | Tipología | Sin comparable |
| --- | --- | ---: |
{chr(10).join(lineas_top)}

## Limitaciones

- Índice de delito: fuente abierta 2025; captaciones 2026 usan ventana parcial.
- Historial / `gold_ajustes`: ids de feed `FD-…`, no ids de catálogo.
- Lat/lon del catálogo pueden venir invertidos; Silver/Gold los reordenan cuando corresponde.

## Consumidores

Solo leen `data/3-gold/publicado/`: modelo, Text-to-SQL, Streamlit.
"""
    md_path.write_text(md, encoding="utf-8")
    docs_path.write_text(md, encoding="utf-8")
    return [json_path, md_path, docs_path]


def _barrios_sin_delito(frame: pd.DataFrame) -> list[str]:
    if frame.empty or "indice_delito" not in frame.columns:
        return []
    sin = frame.loc[frame["indice_delito"].isna(), "barrio"].dropna().drop_duplicates()
    return sorted(sin.astype(str).tolist())[:40]
