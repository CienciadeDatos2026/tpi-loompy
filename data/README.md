# Datos · capas medallion

| Carpeta | Rol | ¿En Git? |
| --- | --- | --- |
| `0-raw/` | Fuentes tal como llegan (CSV, SQL dumps, JSON, …) | No lo pesado |
| `1-bronze/` | Ingesta cruda / casi cruda | Preferir Parquet local; no versionar dumps grandes |
| `2-silver/` | Limpio, tipado, unificado, recorte CABA | Artefactos locales |
| `3-gold/` | Tablas de la situación (pricing al captar) | Artefactos locales + contrato documentado en v1 |

## Estado actual (pre-entrega)

Colocar el catálogo Properati de labs 1/2 como:

```text
data/0-raw/entrenamiento.csv
```

Descarga: [Properati Argentina Dataset](https://www.kaggle.com/datasets/alejandroczernikier/properati-argentina-dataset).

Cuando llegue el paquete TPI, sumar el resto de fuentes en `0-raw/` siguiendo el `LEEME.md` de la cátedra.
