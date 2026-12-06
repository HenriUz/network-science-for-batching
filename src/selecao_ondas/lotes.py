"""Simulação sequencial de heurísticas para atender o backlog em ondas."""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp

from heuristicas import Nucleo, busca_tabu, crescimento_por_oferta, descascamento
from instancia import Instancia, avaliar


@dataclass
class ResultadoLote:
    metodo: str
    status: str
    motivo: str
    pedidos_total: int
    pedidos_atendidos: int
    ondas: int
    unidades_atendidas: int
    corredores_visitados: int
    unidades_por_corredor: float
    tempo_s: float


def _instancia_restante(
    original: Instancia,
    pedidos: list[int],
    oferta: sp.csr_matrix,
) -> Instancia:
    oferta = oferta.tocsr()
    corredores = [
        dict(zip(
            oferta.indices[oferta.indptr[a]:oferta.indptr[a + 1]].tolist(),
            oferta.data[oferta.indptr[a]:oferta.indptr[a + 1]].tolist(),
        ))
        for a in range(oferta.shape[0])
    ]
    demanda = original.D[pedidos].tocsr()
    return Instancia(
        nome=original.nome,
        n_pedidos=len(pedidos),
        n_itens=original.n_itens,
        n_corredores=original.n_corredores,
        pedidos=[original.pedidos[o] for o in pedidos],
        corredores=corredores,
        lb=1,
        ub=original.ub,
        D=demanda,
        S=oferta,
    )


def simular_lote(inst: Instancia, metodo: str) -> ResultadoLote:
    """Aplica repetidamente uma heurística até cobrir o backlog ou ficar sem solução.

    O estoque usado em cada onda é alocado e descontado dos corredores visitados,
    evitando reutilizar as mesmas unidades em ondas posteriores. Ao contrário do
    experimento SBPO de onda única, aplica-se apenas o limite superior de capacidade;
    o limite inferior LB do desafio não é imposto a cada lote.
    """
    executores = {
        "B0": crescimento_por_oferta,
        "TS": busca_tabu,
        "H1": descascamento,
    }
    if metodo not in executores:
        raise ValueError(f"método de lote desconhecido: {metodo}")

    inicio = time.time()
    restantes = list(range(inst.n_pedidos))
    oferta = inst.S.tocsr(copy=True)
    ondas = 0
    unidades_atendidas = 0
    corredores_visitados = 0
    motivo_incompleto = ""

    while restantes:
        subinst = _instancia_restante(inst, restantes, oferta)
        if subinst.n_pedidos == 0:
            break
        nucleo = Nucleo(subinst)
        solucao = executores[metodo](nucleo)
        if solucao is None or not solucao.pedidos:
            demanda_restante = np.asarray(subinst.D.sum(axis=0)).ravel()
            estoque_restante = np.asarray(oferta.sum(axis=0)).ravel()
            if np.any(demanda_restante > estoque_restante):
                motivo_incompleto = "estoque_insuficiente"
            elif np.any(subinst.unidades_pedido > subinst.ub):
                motivo_incompleto = "pedido_acima_UB"
            else:
                motivo_incompleto = "heuristica_sem_onda_viavel"
            break

        viavel, objetivo, unidades = avaliar(
            subinst, solucao.pedidos, solucao.corredores
        )
        if not viavel or abs(objetivo - solucao.razao) > 1e-9:
            raise AssertionError(f"{metodo} produziu uma onda inválida")

        demanda = np.asarray(subinst.D[solucao.pedidos].sum(axis=0)).ravel()
        oferta_atualizada = oferta.tolil(copy=True)
        for item in np.flatnonzero(demanda):
            falta = int(demanda[item])
            for corredor in sorted(solucao.corredores):
                disponivel = int(oferta_atualizada[corredor, item])
                usado = min(disponivel, falta)
                if usado:
                    oferta_atualizada[corredor, item] = disponivel - usado
                    falta -= usado
                if falta == 0:
                    break
            if falta:
                raise AssertionError(
                    f"{metodo}: oferta insuficiente para o item {item} na onda"
                )

        atendidos = {restantes[o] for o in solucao.pedidos}
        if len(atendidos) != len(solucao.pedidos):
            raise AssertionError(f"{metodo}: pedido repetido na onda")
        restantes = [o for o in restantes if o not in atendidos]
        oferta = oferta_atualizada.tocsr()
        ondas += 1
        unidades_atendidas += unidades
        corredores_visitados += len(solucao.corredores)

    return ResultadoLote(
        metodo=metodo,
        status="completo" if not restantes else "incompleto",
        motivo=motivo_incompleto,
        pedidos_total=inst.n_pedidos,
        pedidos_atendidos=inst.n_pedidos - len(restantes),
        ondas=ondas,
        unidades_atendidas=unidades_atendidas,
        corredores_visitados=corredores_visitados,
        unidades_por_corredor=(
            unidades_atendidas / corredores_visitados
            if corredores_visitados else 0.0
        ),
        tempo_s=time.time() - inicio,
    )
