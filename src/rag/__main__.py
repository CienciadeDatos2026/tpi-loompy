"""python -m src.rag"""

from src.rag.evaluacion import evaluar
from src.rag.indice import indexar


def main() -> None:
    info = indexar()
    print(info)
    filas = evaluar(generar=False)
    recalls = [fila["recall_at_k"] for fila in filas if fila["recall_at_k"] is not None]
    precisiones = [fila["precision_at_k"] for fila in filas if fila["precision_at_k"] is not None]
    print({
        "casos": len(filas),
        "recall_at_4": round(sum(recalls) / len(recalls), 3) if recalls else None,
        "precision_at_4": round(sum(precisiones) / len(precisiones), 3) if precisiones else None,
    })


if __name__ == "__main__":
    main()
