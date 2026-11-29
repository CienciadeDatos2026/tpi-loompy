"""Audit-Write-Audit-Publish sobre el Gold candidato."""

from __future__ import annotations

import json
import shutil

import duckdb
import pandas as pd

from src.config import (
    CIUDAD,
    DUPLICATE_RATE_MAX,
    GOLD,
    MIN_FILAS_GOLD,
    NULL_RATE_MAX,
    PUBLISHED,
    QUARANTINE,
    SILVER,
    STAGING,
    TIPOS_HABITACIONALES,
)
from src.medallion.gold import COLUMNAS_GOLD, _lookup_tasador, _ordenar_gold
from src.medallion.helpers import _json

def _auditar_dataset(pasan: pd.DataFrame, mercado_info: dict) -> tuple[list[dict], bool]:
    n = len(pasan)
    duplicados = 0 if n == 0 else int(n - pasan["id_captacion"].nunique())
    fuera = 0 if n == 0 else int((pasan["provincia"] != CIUDAD).sum())
    tipos_ok = set(TIPOS_HABITACIONALES)
    tipo_mal = 0 if n == 0 else int((~pasan["tipologia"].isin(tipos_ok)).sum())
    nulos = 1.0 if n == 0 else float(pasan["usd_m2_tasacion"].isna().mean())
    tasa_dup = float(mercado_info["tasa_duplicados"])
    controles = [
        _control("sin_id_captacion_duplicado", duplicados, 0, duplicados == 0),
        _control("sin_filas_fuera_de_caba", fuera, 0, fuera == 0),
        _control("tipologia_en_alcance", tipo_mal, 0, tipo_mal == 0),
        _control("tasa_nulos_etiqueta", round(nulos, 6), NULL_RATE_MAX, nulos <= NULL_RATE_MAX),
        _control("tasa_duplicados_avisos", round(tasa_dup, 6), DUPLICATE_RATE_MAX, tasa_dup <= DUPLICATE_RATE_MAX),
        _control("minimo_de_filas", n, MIN_FILAS_GOLD, n >= MIN_FILAS_GOLD),
    ]
    for control in controles:
        estado = "pasa" if control["pasa"] else "FALLA"
        print(f"  audit dataset {control['control']}: {control['valor']} ({estado})")
    return controles, all(c["pasa"] for c in controles)


def _control(nombre: str, valor, umbral, pasa: bool) -> dict:
    return {"control": nombre, "valor": valor, "umbral": umbral, "pasa": bool(pasa)}


def _escribir_staging(pasan, cuarentena, desenlace, mercado_barrio, mercado_mes, ajustes, documentos, fragmentos, reporte) -> None:
    if STAGING.exists():
        shutil.rmtree(STAGING)
    STAGING.mkdir(parents=True)
    QUARANTINE.mkdir(parents=True, exist_ok=True)
    gold = _ordenar_gold(pasan)
    gold.to_parquet(STAGING / "gold_captaciones.parquet", index=False)
    cuarentena.to_parquet(QUARANTINE / "captaciones.parquet", index=False)
    cuarentena.to_parquet(STAGING / "cuarentena.parquet", index=False)
    desenlace.to_parquet(STAGING / "gold_desenlace.parquet", index=False)
    mercado_barrio.to_parquet(STAGING / "gold_mercado_barrio.parquet", index=False)
    mercado_mes.to_parquet(STAGING / "gold_mercado_mes.parquet", index=False)
    ajustes.to_parquet(STAGING / "gold_ajustes.parquet", index=False)
    documentos.to_parquet(SILVER / "documentos.parquet", index=False)
    fragmentos.to_parquet(STAGING / "gold_fragmentos.parquet", index=False)
    lookup = _lookup_tasador(gold)
    lookup.to_parquet(STAGING / "lookup_tasador.parquet", index=False)
    (STAGING / "auditoria.json").write_text(
        json.dumps(reporte, ensure_ascii=False, indent=2, default=_json), encoding="utf-8"
    )
    _escribir_duckdb(STAGING)


def _escribir_duckdb(carpeta) -> None:
    ruta = carpeta / "gold.duckdb"
    if ruta.exists():
        ruta.unlink()
    con = duckdb.connect(str(ruta))
    for nombre in (
        "gold_captaciones",
        "gold_desenlace",
        "gold_mercado_barrio",
        "gold_mercado_mes",
        "gold_ajustes",
        "gold_fragmentos",
    ):
        parquet = carpeta / f"{nombre}.parquet"
        con.execute(
            f"CREATE TABLE {nombre} AS SELECT * FROM read_parquet('{parquet.as_posix()}')"
        )
    con.close()


def _publicar_staging() -> None:
    temporal = GOLD / "_publicado_swap"
    viejo = GOLD / "_publicado_viejo"
    if temporal.exists():
        shutil.rmtree(temporal)
    if viejo.exists():
        shutil.rmtree(viejo)
    shutil.copytree(STAGING, temporal)
    if PUBLISHED.exists():
        PUBLISHED.rename(viejo)
    temporal.rename(PUBLISHED)
    if viejo.exists():
        shutil.rmtree(viejo, ignore_errors=True)
    print(f"  publicado en {PUBLISHED}")
