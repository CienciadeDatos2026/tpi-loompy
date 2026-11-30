import sys
from pathlib import Path

import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.estilo import aplicar, cargar_css, miles, plata
from src.config import PUBLISHED

aplicar(
    "Tasador",
    "Cargá el inmueble. El precio a publicar sale a la derecha. Lo que pide el dueño se compara, no entra en la cuenta.",
)
cargar_css(Path(__file__).with_suffix(".css"))

lookup = PUBLISHED / "lookup_tasador.parquet"
if not lookup.exists():
    st.warning("Todavía no hay precios publicados para tasar.")
    st.stop()

tabla = pd.read_parquet(lookup)
barrios = sorted(tabla["barrio"].dropna().unique())
tipos = ["Departamento", "PH", "Casa"]

formulario, resultado_col = st.columns([1.05, 0.95], gap="large")

with formulario:
    with st.form("captacion"):
        barrio = st.selectbox("Barrio", barrios, index=barrios.index("Palermo") if "Palermo" in barrios else 0)
        tipologia = st.selectbox("Tipo", tipos)
        metros = st.number_input("Metros totales", min_value=12.0, max_value=1000.0, value=75.0, step=1.0)
        c4, c5, c6 = st.columns(3)
        ambientes = c4.number_input("Ambientes", min_value=1, max_value=12, value=3)
        dormitorios = c5.number_input("Dormitorios", min_value=0, max_value=10, value=2)
        banos = c6.number_input("Baños", min_value=1, max_value=8, value=1)
        c7, c8 = st.columns(2)
        cubiertos = c7.number_input("Metros cubiertos", min_value=0.0, max_value=1000.0, value=0.0, step=1.0, help="Opcional")
        pedido = c8.number_input("Lo que pide el dueño", min_value=0.0, value=180000.0, step=1000.0, help="En dólares. Si no lo sabés, dejalo en cero.")
        descripcion = st.text_area("Descripción", placeholder="Luminoso, apto crédito, a estrenar…")
        tasando = st.session_state.get("tasando", False)
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            enviar = st.form_submit_button(
                "Sugerir precio",
                type="primary",
                disabled=tasando,
            )
            if tasando:
                st.html(
                    "<span class='tas-carga' role='status' aria-label='Calculando el precio'></span>",
                    width="content",
                )

if enviar:
    st.session_state["tasando"] = True
    st.rerun()

if st.session_state.get("tasando"):
    from src.predict import sugerir

    try:
        st.session_state["ultima"] = sugerir(
            barrio=barrio,
            tipologia=tipologia,
            metros=metros,
            metros_cubiertos=cubiertos or None,
            ambientes=ambientes,
            dormitorios=dormitorios,
            banos=banos,
            precio_dueno=pedido or None,
            descripcion=descripcion or None,
        )
    except Exception:
        st.session_state["tasando"] = False
        raise
    st.session_state["tasando"] = False
    st.rerun()

resultado = st.session_state.get("ultima")
with resultado_col:
    if not resultado:
        st.markdown("<div class='vacio'>El precio a publicar aparece acá.</div>", unsafe_allow_html=True)
    else:
        with st.container(border=True):
            st.markdown("<p class='kicker'>Precio a publicar</p>", unsafe_allow_html=True)
            st.markdown(f"<div class='precio'>{plata(resultado['precio_sugerido'])}</div>", unsafe_allow_html=True)
            st.markdown(
                f"<p class='sub'>{miles(resultado['usd_m2'])} USD/m² · entre {plata(resultado['piso'])} y {plata(resultado['techo'])}</p>",
                unsafe_allow_html=True,
            )
            if resultado["precio_dueno"]:
                desvio = resultado["desvio_vs_dueno"] or 0
                st.write(f"El dueño pide {plata(resultado['precio_dueno'])}. Está {desvio:+.0%} respecto de la sugerencia.")
            if resultado["alerta_sobreprecio"]:
                st.markdown(
                    "<div class='alerta'>El pedido se va más de un 15% arriba del rango. Conviene negociarlo antes de publicar.</div>",
                    unsafe_allow_html=True,
                )
                ident = st.session_state.get("alerta_id")
                if not ident:
                    if st.button("Dejar la alerta para aprobar", type="primary"):
                        from src.agent import proponer

                        fila = proponer(
                            barrio=resultado["barrio"],
                            tipologia=resultado["tipologia"],
                            precio_dueno=resultado["precio_dueno"],
                            precio_sugerido=resultado["precio_sugerido"],
                            techo=resultado["techo"],
                            motivo="Pedido del dueño más de 15% sobre el techo del rango",
                            metros=resultado["metros"],
                        )
                        st.session_state["alerta_id"] = fila["id"]
                        st.rerun()
                else:
                    st.caption("Quedó propuesta. Una persona tiene que aprobarla.")
                    if st.button("Aprobar alerta", type="primary"):
                        from src.agent import aprobar

                        ok = aprobar(ident)
                        if ok.get("ok"):
                            st.success("Alerta aprobada.")
                        else:
                            st.error(ok.get("motivo") or "No se pudo aprobar.")
            else:
                st.markdown("<div class='ok'>El pedido entra en el rango. Se puede publicar conversando detalles.</div>", unsafe_allow_html=True)

        with st.expander("De dónde sale este número"):
            a, b, c = st.columns(3)
            comparables = resultado["comparable_usd_m2"]
            a.metric(
                f"Mediana · {miles(resultado['comparable_n'] or 0)} avisos",
                f"{miles(comparables)} USD/m²" if comparables else "—",
            )
            b.metric("Subte", f"{miles(resultado['dist_subte_m'])} m" if resultado["dist_subte_m"] else "—")
            c.metric("Espacio verde", f"{miles(resultado['dist_verde_m'])} m" if resultado["dist_verde_m"] else "—")
            delito = resultado["indice_delito"]
            if delito is None:
                texto_delito = "Este barrio no está en el mapa oficial de delitos."
            elif delito == 0:
                texto_delito = "En la ventana no hay delitos cargados. El archivo abierto es el de 2025, así que una captación de 2026 puede quedar en cero."
            else:
                texto_delito = f"Índice de delitos del barrio: {miles(delito, 1)}."
            st.caption(texto_delito)
