import json
import tempfile
import unittest
from pathlib import Path

from classical_obp import ClassicalOBP, genetic_search, tabu_search
from gerar_instancias_sinteticas_obp import generate_instance


class ClassicalOBPTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name)
        (self.path / "parameters.json").write_text(json.dumps({
            "min_number_requested_items": 3,
            "max_orders_per_batch": 2,
            "max_container_volume": 10,
            "first_row": -50,
            "last_row": 50,
            "first_aisle": -50,
            "last_aisle": 50,
        }))
        (self.path / "articles.json").write_text(json.dumps([
            {"id": "a", "volume": 10},
            {"id": "b", "volume": 10},
        ]))
        (self.path / "orders.json").write_text(json.dumps([
            {"id": "o0", "positions": ["a"]},
            {"id": "o1", "positions": ["a"]},
            {"id": "o2", "positions": ["b"]},
        ]))
        (self.path / "warehouse_items.json").write_text(json.dumps([
            {"id": "w0", "article": "a", "zone": "z", "aisle": 1, "row": 1},
            {"id": "w1", "article": "a", "zone": "z", "aisle": 1, "row": 2},
            {"id": "w2", "article": "b", "zone": "z", "aisle": 2, "row": 1},
        ]))
        self.instance = ClassicalOBP(self.path)

    def tearDown(self):
        self.temporary.cleanup()

    def test_decodes_every_order_and_respects_batch_and_picklist_limits(self):
        solution = self.instance.decode([0, 1, 2])

        self.assertTrue(solution.feasible)
        self.assertEqual(solution.picked_items, 3)
        self.assertEqual([len(batch.orders) for batch in solution.batches], [2, 1])
        self.assertEqual(solution.total_distance, 16)

    def test_network_graph_links_orders_with_shared_articles(self):
        affinity = self.instance.affinity_graph()

        self.assertEqual(affinity.density, 1 / 3)
        self.assertEqual(affinity.adjacency[0][0][0], 1)
        self.assertGreater(sum(affinity.pagerank), 0.99)
        self.assertLess(sum(affinity.pagerank), 1.01)

    def test_tabu_and_genetic_search_return_feasible_permutations(self):
        affinity = self.instance.affinity_graph()
        for search in (tabu_search, genetic_search):
            with self.subTest(search=search.__name__):
                result = search(
                    self.instance,
                    [0, 1, 2],
                    affinity=affinity,
                    seed=7,
                    **(
                        {"iterations": 2, "candidates_per_iteration": 2}
                        if search is tabu_search
                        else {"population_size": 4, "generations": 2}
                    ),
                )
                self.assertTrue(result.solution.feasible)
                self.assertEqual(sorted(result.solution.order_sequence), [0, 1, 2])
                self.assertGreaterEqual(result.evaluations, 1)

    def test_synthetic_profiles_have_distinct_network_structures(self):
        metrics = {}
        for profile in ("sparse", "dense", "hub"):
            path = self.path / profile
            generate_instance(path, profile, seed=3, n_orders=20)
            instance = ClassicalOBP(path)
            solution = instance.decode(list(range(len(instance.orders))))
            self.assertTrue(solution.feasible)
            affinity = instance.affinity_graph()
            metrics[profile] = affinity

        self.assertEqual(metrics["sparse"].density, 0)
        self.assertGreater(metrics["dense"].density, 0.5)
        self.assertGreater(metrics["hub"].pagerank_cv, 0.1)


if __name__ == "__main__":
    unittest.main()
