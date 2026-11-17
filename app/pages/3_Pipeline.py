import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.estilo import ROJO, aplicar, miles
from src.config import ARTIFACTS

aplicar(
    "Calidad de los datos",
    "Los precios que ves salen de captaciones que pasaron dos revisiones. Si la segunda falla, sigue vigente la versión anterior.",
)

CONTROLES = {
    "sin_id_captacion_duplicado": "Captaciones repetidas",
    "sin_filas_fuera_de_caba": "Fuera de CABA",
    "tipologia_en_alcance": "Tipo fuera de alcance",
    "tasa_nulos_etiqueta": "Tasaciones vacías",
    "tasa_duplicados_avisos": "Avisos repetidos",
    "minimo_de_filas": "Cantidad mínima",
}
MOTIVOS = {
    "sin_superficie_usable": "Sin metros usables",
    "tasacion_invalida": "Tasación vacía o inválida",
    "barrio_vacio": "Sin barrio",
    "usd_m2_fuera_de_rango": "Precio por m² fuera de rango",
    "cubierta_mayor_que_total": "Cubierta mayor que la total",
}

ruta = ARTIFACTS / "auditoria" / "latest.json"
if not ruta.exists():
    st.warning("Todavía no hay una revisión para mostrar.")
    st.stop()

reporte = json.loads(ruta.read_text(encoding="utf-8"))
if reporte.get("publicado"):
    st.markdown("<div class='ok'>Los datos pasaron la revisión y están en uso.</div>", unsafe_allow_html=True)
else:
    st.markdown(
        f"<div class='alerta'>{reporte.get('motivo_no_publica') or 'Esta corrida no se publicó.'}</div>",
        unsafe_allow_html=True,
    )

conteos = reporte.get("conteos") or {}
columnas = st.columns(4)
for columna, clave, etiqueta in zip(
    columnas,
    ("silver_avisos", "gold", "cuarentena", "mercado_dedup"),
    ("Avisos unificados", "Captaciones publicadas", "Rechazadas", "Mercado"),
):
    columna.metric(etiqueta, miles(conteos.get(clave, 0)))

st.subheader("Revisión")
controles = pd.DataFrame(reporte.get("auditoria_dataset") or [])
if not controles.empty:
    controles["Revisión"] = controles["control"].map(lambda nombre: CONTROLES.get(nombre, nombre))
    controles["Resultado"] = controles["pasa"].map(lambda ok: "Pasa" if ok else "Falla")
    controles["Valor"] = controles["valor"].map(lambda v: miles(v, 2) if isinstance(v, float) and v < 2 else miles(v))
    controles["Tope"] = controles["umbral"].map(lambda v: miles(v, 2) if isinstance(v, float) and v < 2 else miles(v))
    st.dataframe(controles[["Revisión", "Valor", "Tope", "Resultado"]], hide_index=True, width="stretch")

st.subheader("Por qué se rechazó una captación")
motivos = reporte.get("auditoria_filas", {}).get("por_motivo") or {}
if motivos:
    serie = pd.Series({MOTIVOS.get(k, k): v for k, v in motivos.items()}, name="Captaciones")
    st.bar_chart(serie, color=ROJO)
else:
    st.caption("Ninguna captación de este recorte fue rechazada.")

umbrales = reporte.get("umbrales_tasacion_usd_m2") or {}
if umbrales:
    st.caption(
        f"En esta corrida se aceptó una tasación de {miles(umbrales.get('p01', 0))} a {miles(umbrales.get('p99', 0))} USD/m². "
        f"Los avisos repetidos eran el {reporte.get('tasa_duplicados_avisos', 0):.0%}."
    )
