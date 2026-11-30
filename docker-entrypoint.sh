#!/usr/bin/env sh
set -e

if [ "${RUN_PIPELINE:-0}" = "1" ]; then
    echo "==> Ejecutando pipeline completo (pipeline -> train -> nlp -> rag)..."
    python -m src.pipeline
    python -m src.train
    python -m src.nlp
    python -m src.rag
elif [ ! -f "data/3-gold/publicado/gold.duckdb" ] && [ -f "data/0-raw/catalogo_avisos.csv" ]; then
    echo "==> No se encontró gold.duckdb pero existen datos crudos en data/0-raw/. Ejecutando pipeline..."
    python -m src.pipeline
    python -m src.train
    python -m src.nlp
    python -m src.rag
elif [ -f "data/3-gold/publicado/gold.duckdb" ] && [ ! -f "data/3-gold/publicado/lookup_tasador.parquet" ]; then
    echo "==> Hidratando archivos Parquet desde gold.duckdb..."
    python - <<'PY'
import duckdb
import pandas as pd
from src.config import ARTIFACTS, PUBLISHED
from src.pipeline import _lookup_tasador
from src.external import _cachear_subte, _cachear_verdes

con = duckdb.connect(str(PUBLISHED / "gold.duckdb"), read_only=True)
tablas = (
    "gold_captaciones",
    "gold_desenlace",
    "gold_mercado_barrio",
    "gold_mercado_mes",
    "gold_ajustes",
    "gold_fragmentos",
)
for nombre in tablas:
    destino = PUBLISHED / f"{nombre}.parquet"
    if not destino.exists():
        con.execute(f"COPY {nombre} TO '{destino.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")
con.close()

lookup_path = PUBLISHED / "lookup_tasador.parquet"
if not lookup_path.exists():
    gold = pd.read_parquet(PUBLISHED / "gold_captaciones.parquet")
    _lookup_tasador(gold).to_parquet(lookup_path, index=False)

rag_frag = ARTIFACTS / "rag" / "fragmentos.parquet"
if not rag_frag.exists() and (PUBLISHED / "gold_fragmentos.parquet").exists():
    rag_frag.parent.mkdir(parents=True, exist_ok=True)
    pd.read_parquet(PUBLISHED / "gold_fragmentos.parquet").to_parquet(rag_frag, index=False)

try:
    from src.config import EXTERNOS
    EXTERNOS.mkdir(parents=True, exist_ok=True)
    _cachear_subte()
    _cachear_verdes()
except Exception as exc:
    print(f"Aviso: no se pudieron cachear externos ({exc})")
PY
fi

echo "==> Iniciando Streamlit en http://0.0.0.0:8501 ..."
exec streamlit run app/Inicio.py --server.port=8501 --server.address=0.0.0.0
