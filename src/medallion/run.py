"""Orquestación Bronze → Silver → Gold + AWAP.

Un comando: ``python -m src.pipeline`` (reexporta ``main`` desde aquí).
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

import duckdb
import pandas as pd

from src.config import ARTIFACTS, BRONZE, PUBLISHED, QUARANTINE, SILVER, STAGING
from src.external import preparar_externos
from src.medallion.awap import _auditar_dataset, _escribir_staging, _publicar_staging
from src.medallion.bronze import construir_bronze
from src.medallion.gold import (
    _agregar_distancias,
    _aplicar_rango_usd_m2,
    _armar_ajustes,
    _armar_candidatos,
    _armar_desenlace,
    _armar_mercado,
    _armar_mercado_gold,
    _pasar_con_features,
)
from src.medallion.helpers import _json
from src.medallion.quality import (
    _barrios_sin_delito,
    _cobertura_comparables,
    _contar_motivos,
    _exportar_informe_calidad,
)
from src.medallion.silver import _registrar_crm, _registrar_externos_sql, _silver_avisos
from src.rag.corpus import fragmentar

def main(rebuild_bronze: bool = False) -> dict:
    for carpeta in (BRONZE, SILVER, QUARANTINE, STAGING, ARTIFACTS, ARTIFACTS / "auditoria"):
        carpeta.mkdir(parents=True, exist_ok=True)
    print("Externos")
    externos = preparar_externos()
    for nombre, estado in externos.items():
        print(f"  {nombre}: {estado}")
    print("Bronze")
    construir_bronze(rebuild_bronze)
    print("Silver y Gold")
    reporte = construir_capas(externos)
    destino = ARTIFACTS / "auditoria" / "latest.json"
    destino.write_text(json.dumps(reporte, ensure_ascii=False, indent=2, default=_json), encoding="utf-8")
    print(f"Auditoría escrita en {destino}")
    rutas = _exportar_informe_calidad(reporte)
    for ruta in rutas:
        print(f"Informe de calidad: {ruta}")
    print("Publicado:" , reporte["publicado"])
    return reporte


def construir_capas(externos: dict) -> dict:
    con = duckdb.connect()
    con.execute("SET preserve_insertion_order=false")
    _silver_avisos(con)
    _registrar_crm(con)
    _registrar_externos_sql(con)

    mercado_info = _armar_mercado(con)
    alcance = _armar_candidatos(con)
    umbrales = _aplicar_rango_usd_m2(con)
    pasan = _pasar_con_features(con)
    pasan = _agregar_distancias(pasan)
    cuarentena = con.execute(
        """
        SELECT id_captacion, id_aviso, barrio, tipologia, fecha_captacion,
               superficie_usable, tasacion_usd, usd_m2_tasacion, motivos
        FROM candidatos
        WHERE motivos IS NOT NULL AND motivos <> ''
        """
    ).df()
    motivos = _contar_motivos(cuarentena["motivos"] if not cuarentena.empty else pd.Series(dtype="string"))

    desenlace = _armar_desenlace(con, pasan)
    mercado_barrio, mercado_mes = _armar_mercado_gold(con)
    ajustes = _armar_ajustes(con)
    documentos, fragmentos = fragmentar()

    controles, publica = _auditar_dataset(pasan, mercado_info)
    conteos = {
        "silver_avisos": int(con.execute("SELECT count(*) FROM silver_avisos").fetchone()[0]),
        "mercado_dedup": mercado_info["filas_dedup"],
        "captaciones": int(con.execute("SELECT count(*) FROM captaciones").fetchone()[0]),
        "gold": int(len(pasan)),
        "cuarentena": int(len(cuarentena)),
        "fuera_de_alcance": alcance["fuera_de_alcance"],
        "sin_aviso": alcance["sin_aviso"],
        "desenlace": int(len(desenlace)),
        "fragmentos": int(len(fragmentos)),
        "version_manual": None if fragmentos.empty else str(fragmentos["version_manual"].iloc[0]),
    }
    reporte = {
        "patron": "Audit-Write-Audit-Publish",
        "referencia": "Konieczny, Data Engineering Design Patterns, capítulo 9",
        "generado_en": datetime.now(timezone.utc).isoformat(),
        "externos": externos,
        "umbrales_tasacion_usd_m2": umbrales,
        "umbrales_mercado_usd_m2": mercado_info["umbrales"],
        "tasa_duplicados_avisos": mercado_info["tasa_duplicados"],
        "auditoria_filas": {
            "en_alcance": alcance["en_alcance"],
            "pasan": int(len(pasan)),
            "cuarentena": int(len(cuarentena)),
            "por_motivo": motivos,
        },
        "auditoria_dataset": controles,
        "barrios_sin_delito": _barrios_sin_delito(pasan),
        "cobertura_comparables": _cobertura_comparables(pasan),
        "conteos": conteos,
        "publicado": False,
        "motivo_no_publica": None,
    }
    _escribir_staging(pasan, cuarentena, desenlace, mercado_barrio, mercado_mes, ajustes, documentos, fragmentos, reporte)
    if publica:
        _publicar_staging()
        reporte["publicado"] = True
        (PUBLISHED / "auditoria.json").write_text(
            json.dumps(reporte, ensure_ascii=False, indent=2, default=_json), encoding="utf-8"
        )
    else:
        reporte["motivo_no_publica"] = "La auditoría del dataset no dejó publicar. El Gold anterior, si existía, sigue vigente."
        print(reporte["motivo_no_publica"])
    con.close()
    return reporte


def _cli() -> None:
    parser = argparse.ArgumentParser(description="Pipeline medallón Loompy")
    parser.add_argument("--rebuild-bronze", action="store_true")
    args = parser.parse_args()
    main(rebuild_bronze=args.rebuild_bronze)


if __name__ == "__main__":
    _cli()
