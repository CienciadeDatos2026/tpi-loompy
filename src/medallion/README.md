# `src/medallion`

Lógica del medallón y AWAP, separada del entrypoint.

| Módulo | Responsabilidad |
| --- | --- |
| `bronze.py` | Ingesta tal cual → `data/1-bronze/` |
| `silver.py` | Esquema común, tipado, unificación |
| `gold.py` | Tablas de la situación (captaciones, mercado, desenlace, …) |
| `awap.py` | Audit filas / staging / audit dataset / publish |
| `quality.py` | Informe de calidad JSON/MD |
| `helpers.py` | Utilidades compartidas |
| `run.py` | Orquestación `main` |

Entrypoint estable: `python -m src.pipeline` (reexporta `main` y `_lookup_tasador`).
