# Datos · capas medallion

| Carpeta | Rol | ¿En Git? |
| --- | --- | --- |
| `0-raw/` | Paquete de la cátedra + cache de externos (subte, verdes, delitos, FX) | No lo pesado |
| `1-bronze/` | Ingesta cruda en Parquet (catálogo, feed, NEA, CRM, historial) | Local; no versionar dumps grandes |
| `2-silver/` | Avisos unificados + documentos; cuarentena de captaciones | Local |
| `3-gold/_staging/` | Candidato AWAP (nadie lo consume) | Local |
| `3-gold/publicado/` | Única capa que leen modelo, SQL y app | Local + contrato en `docs/contrato_gold.md` |

## Paquete en `0-raw/`

Seguir el `LEEME.md` de la cátedra. Fuentes que usa este proyecto:

- `catalogo_avisos.csv`, `feed_inmobiliarias/`, `red_nea/`, `historial_publicacion.csv`
- `crm_properati.sqlite` (captaciones, inmobiliarias, publicaciones, visitas, reservas, operaciones)
- `externos/` (cache de BA Data / BCRA tras la primera corrida)

`entrenamiento.csv` es de labs anteriores y **no** entra al medallón.

## Cómo regenerar

```bash
python -m src.pipeline
```

Si la auditoría de dataset pasa, reemplaza `3-gold/publicado`. Detalle en `docs/memoria_tecnica.md`.
