# Informe de calidad · última corrida

**Corrida:** `2026-11-29T20:43:03.269648+00:00`  
**Fuente:** generado automáticamente por `python -m src.pipeline`  
**También en:** `artifacts/auditoria/informe_calidad.json`  
**Resultado:** `publicado: True`

## Embudo

| Etapa | Filas |
| --- | ---: |
| Captaciones CRM (total) | 476175 |
| Fuera de alcance | 372121 |
| En alcance CABA | 104054 |
| Pasan auditoría de filas → Gold | 74804 |
| Cuarentena (con motivo) | 29250 |
| Mercado deduplicado (avisos) | 95761 |

Tasa de cuarentena sobre alcance: **28.1%**. No se borran: quedan en `data/2-silver/cuarentena/`.

## Desglose de cuarentena por motivo

Los motivos pueden combinarse en una misma fila; la suma de menciones puede superar el total de filas en cuarentena.

| Motivo | Filas (menciones) | % sobre menciones |
| --- | ---: | ---: |
| `sin_superficie_usable` | 21.662 | 60.0% |
| `tasacion_invalida` | 6.248 | 17.3% |
| `barrio_vacio` | 6.214 | 17.2% |
| `usd_m2_fuera_de_rango` | 1.528 | 4.2% |
| `cubierta_mayor_que_total` | 465 | 1.3% |

## Gates de dataset (2.ª auditoría)

| Control | Valor | Umbral | ¿Pasa? |
| --- | ---: | ---: | --- |
| `sin_id_captacion_duplicado` | 0 | 0 | sí |
| `sin_filas_fuera_de_caba` | 0 | 0 | sí |
| `tipologia_en_alcance` | 0 | 0 | sí |
| `tasa_nulos_etiqueta` | 0.0 | 0.02 | sí |
| `tasa_duplicados_avisos` | 0.126045 | 0.45 | sí |
| `minimo_de_filas` | 74804 | 1000 | sí |

Umbrales de etiqueta (p01–p99) de esta corrida: **950 – 5731** USD/m².  
Tasa de duplicados de avisos (antes de dedup): **0.126**.

## Cobertura de comparables en Gold

| Métrica | Valor |
| --- | ---: |
| Filas Gold | 74804 |
| Sin `comparable_usd_m2` | 6702 |
| % sin comparable | **8.96%** |
| Mediana de `comparable_n` | 879 |

No se inventa mediana. Top barrios/tipologías sin comparable:

| Barrio | Tipología | Sin comparable |
| --- | --- | ---: |
| Palermo | Departamento | 1245 |
| Villa Crespo | Departamento | 626 |
| Barrio Norte | Departamento | 335 |
| Nuñez | Departamento | 218 |
| Balvanera | Departamento | 209 |
| Flores | Departamento | 196 |
| Almagro | Departamento | 156 |
| Belgrano | Departamento | 133 |

## Limitaciones

- Índice de delito: fuente abierta 2025; captaciones 2026 usan ventana parcial.
- Historial / `gold_ajustes`: ids de feed `FD-…`, no ids de catálogo.
- Lat/lon del catálogo pueden venir invertidos; Silver/Gold los reordenan cuando corresponde.

## Consumidores

Solo leen `data/3-gold/publicado/`: modelo, Text-to-SQL, Streamlit.
