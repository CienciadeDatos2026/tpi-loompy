"""python -m src.rag"""

from src.rag.indice import indexar


def main() -> None:
    info = indexar()
    print({
        "fragmentos": info.get("fragmentos"),
        "motor": info.get("motor"),
        "version_manual": info.get("version_manual"),
        "gate": info.get("gate"),
        "motivos": info.get("motivos"),
        "metricas": info.get("metricas"),
    })


if __name__ == "__main__":
    main()
