import unittest

import numpy as np
import scipy.sparse as sp

from instancia import Instancia
from lotes import simular_lote


class LotesTest(unittest.TestCase):
    def setUp(self):
        self.inst = Instancia(
            nome="toy",
            n_pedidos=3,
            n_itens=2,
            n_corredores=3,
            pedidos=[{0: 1}, {1: 1}, {0: 1, 1: 1}],
            corredores=[{0: 1}, {1: 1}, {0: 1, 1: 1}],
            lb=3,
            ub=3,
            D=sp.csr_matrix([[1, 0], [0, 1], [1, 1]], dtype=np.int64),
            S=sp.csr_matrix([[1, 0], [0, 1], [1, 1]], dtype=np.int64),
        )

    def test_heuristicas_completam_o_lote_sem_reutilizar_estoque(self):
        for metodo in ("B0", "TS", "H1"):
            with self.subTest(metodo=metodo):
                resultado = simular_lote(self.inst, metodo)
                self.assertEqual(resultado.status, "completo")
                self.assertEqual(resultado.pedidos_atendidos, 3)
                self.assertEqual(resultado.unidades_atendidas, 4)
                self.assertGreaterEqual(resultado.ondas, 1)
                self.assertGreater(resultado.corredores_visitados, 0)

    def test_rejeita_metodo_nao_suportado(self):
        with self.assertRaises(ValueError):
            simular_lote(self.inst, "H2")

    def test_registra_lote_incompleto_quando_estoque_nao_cobre_pedidos(self):
        inst = Instancia(
            nome="sem-estoque",
            n_pedidos=1,
            n_itens=1,
            n_corredores=1,
            pedidos=[{0: 1}],
            corredores=[{}],
            lb=1,
            ub=1,
            D=sp.csr_matrix([[1]], dtype=np.int64),
            S=sp.csr_matrix((1, 1), dtype=np.int64),
        )

        resultado = simular_lote(inst, "B0")

        self.assertEqual(resultado.status, "incompleto")
        self.assertEqual(resultado.motivo, "estoque_insuficiente")
        self.assertEqual(resultado.pedidos_atendidos, 0)
        self.assertEqual(resultado.pedidos_total, 1)

    def test_identifica_pedido_acima_do_limite_ub(self):
        inst = Instancia(
            nome="acima-ub",
            n_pedidos=1,
            n_itens=1,
            n_corredores=1,
            pedidos=[{0: 2}],
            corredores=[{0: 2}],
            lb=1,
            ub=1,
            D=sp.csr_matrix([[2]], dtype=np.int64),
            S=sp.csr_matrix([[2]], dtype=np.int64),
        )

        resultado = simular_lote(inst, "B0")

        self.assertEqual(resultado.status, "incompleto")
        self.assertEqual(resultado.motivo, "pedido_acima_UB")
        self.assertEqual(resultado.pedidos_atendidos, 0)


if __name__ == "__main__":
    unittest.main()
