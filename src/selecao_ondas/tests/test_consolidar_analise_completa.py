import unittest

from consolidar_analise_completa import (
    _classical_paired_summary,
    _density_quartiles,
    _latex,
    _method_summary,
)


class ConsolidarAnaliseCompletaTest(unittest.TestCase):
    def test_density_quartiles_are_balanced_and_ordered(self):
        rows = [
            {
                "dataset": "A",
                "instancia": f"{index:04d}",
                "densidade_GOA": index / 10,
            }
            for index in range(1, 9)
        ]

        quartiles = _density_quartiles(rows)

        self.assertEqual(list(quartiles.values()).count("Q1"), 2)
        self.assertEqual(list(quartiles.values()).count("Q4"), 2)
        self.assertEqual(quartiles[("A", "0001")], "Q1")
        self.assertEqual(quartiles[("A", "0008")], "Q4")

    def test_summary_separates_bks_ties_from_surpassing_bks(self):
        rows = [
            {
                "dataset": "A",
                "instancia": "0001",
                "metodo": "baseline",
                "razao": "10",
                "gap_pct": "0",
                "tempo_s": "1",
            },
            {
                "dataset": "A",
                "instancia": "0001",
                "metodo": "search",
                "razao": "11",
                "gap_pct": "-10",
                "tempo_s": "2",
            },
        ]

        summary = {row["metodo"]: row for row in _method_summary(rows)}

        self.assertEqual(summary["baseline"]["BKS_atingida"], 1)
        self.assertEqual(summary["baseline"]["superou_BKS"], 0)
        self.assertEqual(summary["search"]["BKS_atingida"], 0)
        self.assertEqual(summary["search"]["superou_BKS"], 1)
        self.assertEqual(summary["search"]["melhor_razao"], 1)

    def test_paired_network_summary_counts_wins_ties_and_losses(self):
        rows = []
        for instance, baseline, guided in (
            ("small-0", 100, 90),
            ("small-1", 100, 100),
            ("small-2", 100, 110),
        ):
            for method, distance in (
                ("TS", baseline),
                ("TS-network", guided),
            ):
                rows.append(
                    {
                        "dataset": "small",
                        "instance": instance,
                        "seed": "0",
                        "method": method,
                        "total_distance": str(distance),
                    }
                )

        summary = _classical_paired_summary(rows)

        self.assertEqual(len(summary), 1)
        self.assertAlmostEqual(summary[0]["reducao_media_pct"], 0)
        self.assertEqual(
            (summary[0]["vitorias"], summary[0]["empates"], summary[0]["derrotas"]),
            (1, 1, 1),
        )

    def test_latex_keeps_full_method_rows_and_escapes_underscores(self):
        summary = [{
            "metodo": "H1",
            "gap_medio_pct": 1,
            "gap_mediano_pct": 1,
            "BKS_atingida": 1,
            "superou_BKS": 0,
            "melhor_razao": 1,
            "tempo_medio_s": 1,
        }]
        h3 = [{
            "metodo": "H3-forca_local",
            "gap_medio_pct": 1,
            "BKS_atingida": 1,
            "pagerank_percentil_medio_selecionado": 0.9,
            "pagerank_fracao_top10_selecionada": 0.5,
        }]
        tex = _latex(
            summary,
            [],
            [],
            h3,
            [],
            [],
            [{
                "caracteristica": "Modularidade",
                "quartil": "Q1",
                "instancias": 1,
                "melhor_metodo": "H3-forca_local",
                "gap_medio_pct": 1,
            }],
        )

        self.assertIn(r"H1 & 1{,}00", tex)
        self.assertIn(r"H3-forca\_local", tex)


if __name__ == "__main__":
    unittest.main()
