import unittest

import pandas as pd

from gerar_tabelas import (
    tab_heuristicas_completa,
    tab_heuristicas_por_esparsidade,
    tab_lotes,
)


class GerarTabelasTest(unittest.TestCase):
    def test_tabela_por_esparsidade_compara_b0_tabu_e_h1(self):
        redes = pd.DataFrame({
            "dataset": ["A"] * 4,
            "instancia": [f"{i:04d}" for i in range(1, 5)],
            "arestas_GOA": [1, 2, 3, 4],
            "O_corredores_vertices": [10] * 4,
            "A_vertices": [10] * 4,
        })
        heuristicas = pd.DataFrame([
            {
                "dataset": "A",
                "instancia": f"{i:04d}",
                "metodo": metodo,
                "gap_pct": 5.0,
                "tempo_s": 1.0,
            }
            for i in range(1, 5)
            for metodo in ("B0", "TS", "H1")
        ])

        tabela = tab_heuristicas_por_esparsidade(heuristicas, redes)

        self.assertIn("Q1 (mais esparso)", tabela)
        self.assertIn("Q4 (mais denso)", tabela)
        self.assertIn("TS", tabela)

    def test_apendice_inclui_metodos_dinamicos_e_tabela_de_lotes(self):
        heuristicas = pd.DataFrame([
            {
                "dataset": "A",
                "instancia": "0001",
                "metodo": metodo,
                "gap_pct": gap,
                "BKS": 10.0,
            }
            for metodo, gap in (("B0", 10.0), ("TS", 5.0), ("H1", 0.0))
        ])
        lotes = pd.DataFrame([{
            "dataset": "A",
            "metodo": "TS",
            "status": "completo",
            "cobertura_pct": 100.0,
            "ondas": 2,
            "corredores_visitados": 4,
            "unidades_por_corredor": 3.0,
            "tempo_s": 0.5,
        }])

        apendice = tab_heuristicas_completa(heuristicas)
        tabela_lotes = tab_lotes(lotes)

        self.assertIn(r"\textbf{TS}", apendice)
        self.assertIn("Simulação sequencial do backlog", tabela_lotes)
        self.assertIn("Backlogs completos", tabela_lotes)
        self.assertIn("100,0", tabela_lotes)


if __name__ == "__main__":
    unittest.main()
