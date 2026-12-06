"""Compara B0, Tabu Search e descascamento H1 no processamento sequencial do backlog.

Uso: python rodar_lotes.py <repo_desafio> <saida.csv> [conjuntos...]
"""
import csv
import sys
from pathlib import Path

from instancia import ler_instancia
from lotes import simular_lote


def main(repo: Path, saida: Path, conjuntos=("a", "b", "x")) -> None:
    campos = [
        "dataset", "instancia", "metodo", "status", "motivo", "pedidos_total",
        "pedidos_atendidos", "cobertura_pct", "ondas", "unidades_atendidas",
        "corredores_visitados", "unidades_por_corredor", "tempo_s",
    ]
    with open(saida, "w", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=campos)
        escritor.writeheader()
        for conjunto in conjuntos:
            for caminho in sorted(
                (repo / "datasets" / conjunto).glob("instance_*.txt")
            ):
                inst = ler_instancia(caminho)
                for metodo in ("B0", "TS", "H1"):
                    resultado = simular_lote(inst, metodo)
                    escritor.writerow({
                        "dataset": conjunto.upper(),
                        "instancia": caminho.stem[-4:],
                        "metodo": metodo,
                        "status": resultado.status,
                        "motivo": resultado.motivo,
                        "pedidos_total": resultado.pedidos_total,
                        "pedidos_atendidos": resultado.pedidos_atendidos,
                        "cobertura_pct": round(
                            100 * resultado.pedidos_atendidos
                            / resultado.pedidos_total, 2
                        ) if resultado.pedidos_total else 0.0,
                        "ondas": resultado.ondas,
                        "unidades_atendidas": resultado.unidades_atendidas,
                        "corredores_visitados": resultado.corredores_visitados,
                        "unidades_por_corredor": round(
                            resultado.unidades_por_corredor, 4
                        ),
                        "tempo_s": round(resultado.tempo_s, 2),
                    })
                arquivo.flush()
                print(conjunto, caminho.stem, flush=True)


if __name__ == "__main__":
    main(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        tuple(sys.argv[3:]) or ("a", "b", "x"),
    )
