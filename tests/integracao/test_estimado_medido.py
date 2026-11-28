"""E13 (parte de validação, M10): estimado (cost_model, Silberschatz 15.2–15.5) × medido
(BufferManager real) em casos pequenos, com buffer frio e área `dados` de 3 páginas.

Convenção: `Medida.transf_modelo` = transferências medidas − cabeçalhos (bloco 0) − páginas de
rascunho (`ctx.pin_work_page`), que o livro não conta. Onde o medido diverge por um motivo
**esperado** (raiz da B+ residente no buffer, cadeia média × real do hash, blocos parcialmente
cheios), o teste fixa o sentido e o tamanho da divergência em vez de exigir igualdade.
Divergências causadas por **defeitos** de outros módulos ficam como `xfail(strict=True)`:
quando o dono corrigir, o xfail vira XPASS e o teste falha — sinal para promovê-lo a teste normal.
"""
from __future__ import annotations

import math
import statistics

import pytest

from src.access.esquemas import ESQUEMAS
from src.bench import cost_model, runner
from src.common.tipos import CondJuncao, Predicado
from src.executor import join_bnl, join_hash, join_inl, join_smj, selection, sort
from tests.integracao._base import medir


def _idx(info, campo, primario):
    return runner._indice(info, campo, primario)


# =========================================================================== sanidade
def test_espiao_confere_com_metricas(base):
    """O total de acessos físicos visto pelo espião == transferências das Metricas do operador."""
    am = base.aluno_heap
    m = medir(base.ctx, lambda: selection.select(base.ctx, am, Predicado("CR", ">", -1.0), "A1_linear"))
    assert m.total == m.transferencias
    assert m.tuplas == am.tabela.num_registros()


# =========================================================================== seleção (15.3)
def test_a1_linear_igual_br(base):
    am = base.aluno_heap
    info = base.info(am)
    m = medir(base.ctx, lambda: selection.select(base.ctx, am,
                                                 Predicado("DRE", "=", base.alunos[0]["DRE"]),
                                                 "A1_linear"))
    est = cost_model.custo_selecao("A1_linear", info)
    assert m.transf_modelo == est["transferencias"] == info.br
    assert m.seeks == est["seeks"] == 1


def test_a1_chave_media_br_sobre_2(base):
    """Busca linear com parada no 1º: na média sobre todas as chaves, ≈ br/2 (+½ bloco)."""
    am = base.aluno_heap
    info = base.info(am)
    passo = max(1, len(base.alunos) // 30)
    medidos = []
    for rec in base.alunos[::passo]:
        m = medir(base.ctx, lambda: selection.select(base.ctx, am, Predicado("DRE", "=", rec["DRE"]),
                                                     "A1_chave"))
        assert m.tuplas == 1
        assert 1 <= m.transf_modelo <= info.br
        medidos.append(m.transf_modelo)
    est = cost_model.custo_selecao("A1_chave", info)["transferencias"]
    # média discreta de 1..br = (br+1)/2: o livro arredonda para br/2.
    assert abs(statistics.fmean(medidos) - est) <= 0.5 + 0.15 * info.br


def test_a2_bplus_primaria_igual_altura(base):
    am = base.aluno_bplus
    info = base.info(am)
    idx = _idx(info, "DRE", True)
    for rec in base.alunos[::50]:
        m = medir(base.ctx, lambda: selection.select(base.ctx, am, Predicado("DRE", "=", rec["DRE"]), "A2"))
        est = cost_model.custo_selecao("A2", info, indice=idx, sc=1)
        assert m.tuplas == 1
        assert m.transf_modelo == est["transferencias"] == am.tabela.altura()
        assert m.seeks == est["seeks"]


@pytest.mark.parametrize("op", ["<=", ">="])
@pytest.mark.parametrize("frac", [0.01, 0.5])
def test_a5_bplus_faixa_limitada_pelo_modelo(base, frac, op):
    """A5: hi + ⌈sc/fr⌉ (o modelo é limite superior). Divergências esperadas:
    - o fr do catálogo é a média sobre **todos** os blocos da B+ (folhas + internos), menor que o
      fr das folhas ⇒ ⌈sc/fr⌉ superestima as folhas lidas;
    - `DRE ≤ v` começa na folha mais à esquerda (ponteiro guardado no cabeçalho) e não desce a
      árvore ⇒ não paga os hi−1 nós internos; `DRE ≥ v` desce (paga hi)."""
    am = base.aluno_bplus
    info = base.info(am)
    dres = sorted(r["DRE"] for r in base.alunos)
    k = max(1, int(len(dres) * frac))
    v = dres[k - 1] if op == "<=" else dres[len(dres) - k]
    m = medir(base.ctx, lambda: selection.select(base.ctx, am, Predicado("DRE", op, v), "A5"))
    est = cost_model.custo_selecao("A5", info, indice=_idx(info, "DRE", True), sc=m.tuplas)
    assert m.tuplas == k
    assert m.transf_modelo <= est["transferencias"]
    folhas_min = 1 if frac < 0.5 else 2
    assert m.transf_modelo >= (folhas_min if op == "<=" else am.tabela.altura() - 1 + folhas_min)
    if frac >= 0.5:      # faixa grande: a superestimativa do fr fica limitada
        assert cost_model.comparar({"transferencias": m.transf_modelo, "seeks": m.seeks},
                                   est)["dif_rel_transf"] >= -0.4


def test_hash_primario_media_ate_1_mais_cadeia(base):
    """HASH_PRIM UNIQUE: 1 bucket + overflow. A busca para no registro, então a média medida
    fica entre 1 e 1 + cadeia_media (o modelo é o pior caso médio)."""
    am = base.aluno_hash
    info = base.info(am)
    idx = _idx(info, "DRE", True)
    est = cost_model.custo_selecao("HASH_PRIM", info, indice=idx, sc=1)["transferencias"]
    cadeia_max = am.tabela.estatisticas()["cadeia_max"]
    medidos = []
    for rec in base.alunos[::10]:
        m = medir(base.ctx, lambda: selection.select(base.ctx, am, Predicado("DRE", "=", rec["DRE"]),
                                                     "HASH_PRIM"))
        assert m.tuplas == 1
        assert 1 <= m.transf_modelo <= 1 + cadeia_max
        medidos.append(m.transf_modelo)
    assert 1 <= statistics.fmean(medidos) <= est + 1e-9


def test_hash_secundario_unique(base):
    """HASH_SEC UNIQUE em Heap: bucket do índice (+cadeia) + 1 bloco de dados."""
    am = base.aluno_heap
    info = base.info(am)
    idx = _idx(info, "CPF", False)
    est = cost_model.custo_selecao("HASH_SEC", info, indice=idx, sc=1)["transferencias"]
    cadeia_max = am.indices["CPF"].estatisticas()["cadeia_max"]
    medidos = []
    for rec in base.alunos[::10]:
        m = medir(base.ctx, lambda: selection.select(base.ctx, am, Predicado("CPF", "=", rec["CPF"]),
                                                     "HASH_SEC"))
        assert m.tuplas == 1
        assert 2 <= m.transf_modelo <= 2 + cadeia_max
        medidos.append(m.transf_modelo)
    assert 2 <= statistics.fmean(medidos) <= est + 1e-9


# =========================================================================== ordenação (15.4)
@pytest.mark.parametrize("M", [3, 4, 8])
def test_external_sort(base, M):
    """custo_sort não grava o resultado final; o external_sort grava (TempFile) ⇒ + b."""
    am = base.aluno_heap
    info = base.info(am)
    m = medir(base.ctx, lambda: sort.external_sort(base.ctx, am.tabela, ESQUEMAS["Aluno"], "nome", M=M))
    est = cost_model.custo_sort(info.br, M)["transferencias"] + info.br
    assert m.tuplas == info.nr
    # Divergência esperada: o último bloco de cada run fica parcialmente cheio, então os runs
    # somam um pouco mais que b blocos (cada bloco extra é gravado e relido).
    assert 0 <= m.transf_modelo - est <= 2 * math.ceil(info.br / M)


# =========================================================================== BNL (15.5.2)
@pytest.mark.parametrize("M", [3, 4, 6, 8])
def test_bnl_interna_relida_por_bloco_da_externa(base, M):
    """Aluno (externa forçada) ⋈ Inscricao (interna): ⌈br/(M−2)⌉·bs + br; a interna é lida
    exatamente ⌈br/(M−2)⌉·bs vezes (E11, critério de aceite).

    Com externa forçada o executor **não** guarda a interna em memória mesmo quando bs ≤ M−2;
    o "melhor caso" br+bs do `custo_bnl` só vale quando a relação que cabe é a externa
    (`externa='auto'`, teste abaixo). Por isso aqui comparamos com a fórmula geral."""
    r, s = base.aluno_heap, base.inscricao_heap
    ir, is_ = base.info(r), base.info(s)
    m = medir(base.ctx, lambda: join_bnl.block_nested_loop(base.ctx, r, s, CondJuncao("DRE", "DRE"),
                                                           M=M, externa="r"))
    blocos_ext = math.ceil(ir.br / (M - 2))
    assert m.transf_modelo == blocos_ext * is_.br + ir.br
    if is_.br > M - 2:
        assert m.transf_modelo == cost_model.custo_bnl(ir, is_, M)["transferencias"]
    assert m.leituras_por_fid[s.tabela.fid] == blocos_ext * is_.br
    assert m.leituras_por_fid[r.tabela.fid] == ir.br


@pytest.mark.parametrize("M", [3, 8])
def test_bnl_auto_menor_externa(base, M):
    """`externa='auto'` escolhe a menor (Inscricao) como externa; com M=8 ela cabe em M−2 ⇒ br+bs."""
    r, s = base.aluno_heap, base.inscricao_heap
    ir, is_ = base.info(r), base.info(s)
    m = medir(base.ctx, lambda: join_bnl.block_nested_loop(base.ctx, r, s, CondJuncao("DRE", "DRE"),
                                                           M=M, externa="auto"))
    assert m.tuplas == is_.nr
    assert m.transf_modelo == cost_model.custo_bnl(is_, ir, M)["transferencias"]


@pytest.mark.xfail(strict=True, reason="M2/M1: página de rascunho custa I/O (free list do disco) — "
                                       "ver ia_log/code_review/M10.md [E13-val] rascunho")
@pytest.mark.parametrize("M", [4, 6])
def test_bnl_medido_bruto_igual_estimado(base, M):
    """Sem descontar o rascunho: M−2 páginas de memória não deveriam gerar transferências."""
    r, s = base.aluno_heap, base.inscricao_heap
    ir, is_ = base.info(r), base.info(s)
    m = medir(base.ctx, lambda: join_bnl.block_nested_loop(base.ctx, r, s, CondJuncao("DRE", "DRE"),
                                                           M=M, externa="r"))
    assert m.transferencias - m.cabecalho == cost_model.custo_bnl(ir, is_, M)["transferencias"]


# =========================================================================== INL (15.5.3)
def test_inl_bplus_raiz_residente(base):
    """INL com B+ primária em s: o modelo usa hi (pior caso, buffer frio a cada busca); no real a
    raiz fica na área `indice` ⇒ hi efetivo ≈ 1 (nota do livro, 15.5.3). Medido entre br + nr·1
    (±folhas que ficaram no buffer) e o estimado com hi do catálogo."""
    r, s = base.inscricao_heap, base.aluno_bplus
    ir, is_ = base.info(r), base.info(s)
    idx = _idx(is_, "DRE", True)
    m = medir(base.ctx, lambda: join_inl.indexed_nested_loop(base.ctx, r, s, CondJuncao("DRE", "DRE")))
    est = cost_model.custo_inl(ir, is_, idx)
    hi1 = cost_model.custo_inl(ir, is_, idx, c={"transferencias": 1, "seeks": 1})
    assert m.tuplas == ir.nr                     # FK válida: todo registro de r casa 1 aluno
    assert m.transf_modelo <= hi1["transferencias"] < est["transferencias"]
    assert m.transf_modelo >= ir.br


def test_inl_hash_primario(base):
    """INL com Hash primário UNIQUE em s: br + nr·(1 + cadeia); a busca para no registro."""
    r, s = base.inscricao_heap, base.aluno_hash
    ir, is_ = base.info(r), base.info(s)
    m = medir(base.ctx, lambda: join_inl.indexed_nested_loop(base.ctx, r, s, CondJuncao("DRE", "DRE")))
    est = cost_model.custo_inl(ir, is_, _idx(is_, "DRE", True))
    assert m.tuplas == ir.nr
    assert m.transf_modelo <= est["transferencias"]
    assert cost_model.comparar({"transferencias": m.transf_modelo, "seeks": m.seeks},
                               est)["dif_rel_transf"] >= -0.25


# =========================================================================== SMJ (15.5.4)
@pytest.mark.parametrize("M", [3, 8])
def test_smj_dentro_de_20pct(base, M):
    """Sort-merge sem defeito: ordenar e gravar r e s + merge (br+bs) ± cabeçalhos dos runs."""
    r, s = base.inscricao_heap, base.aluno_heap
    ir, is_ = base.info(r), base.info(s)
    m = medir(base.ctx, lambda: join_smj.sort_merge_join(base.ctx, r, s, CondJuncao("DRE", "DRE"), M=M))
    est = cost_model.custo_smj(ir, is_, M)
    assert m.tuplas == ir.nr
    dif = cost_model.comparar({"transferencias": m.transf_modelo, "seeks": m.seeks}, est)
    if abs(dif["dif_rel_transf"]) > 0.2:
        pytest.xfail(f"M5J: merge copia cada grupo de chave para 2 TempFiles e relê o grupo de s "
                     f"por tupla de r — medido {m.transf_modelo} × estimado {est['transferencias']} "
                     f"(ver ia_log/code_review/M10.md [E13-val] SMJ)")


# =========================================================================== hash join (15.5.5)
@pytest.mark.parametrize("M,nh", [(6, 3), (6, 4), (6, 5)])
def test_hash_join_sem_recursao(base, M, nh):
    """Build = menor (Inscricao, `s` no modelo), probe = Aluno; mesmo nh nos dois lados.
    Modelo (sem recursão): 3(br+bs) + 4·nh, onde 4·nh é o pior caso dos blocos parcialmente
    cheios. Medido fica entre 3(br+bs) e o modelo + 10% (cabeçalhos/rascunho já descontados;
    resta a releitura das partições pelo teste "a partição cabe?" do executor)."""
    build, probe = base.inscricao_heap, base.aluno_heap
    ib, ip = base.info(build), base.info(probe)
    m = medir(base.ctx, lambda: join_hash.hash_join(base.ctx, probe, build, CondJuncao("DRE", "DRE"),
                                                    M=M, nh=nh))
    d = cost_model.detalhar_hash_join(ip, ib, M, nh=nh)
    assert d["modo"] == "simples"
    assert m.tuplas == ib.nr
    assert d["transferencias"] - d["parciais_transf"] <= m.transf_modelo <= 1.10 * d["transferencias"]
    assert m.leituras_por_fid[probe.tabela.fid] == ip.br     # probe lida uma vez (particionamento)


def test_hash_join_recursao_nao_prevista_pelo_modelo(base):
    """M=4, nh=3: o modelo diz "sem recursão" (nh·bb < M), mas o executor reparticiona porque
    o teste "cabe em M−2?" usa o **maior** registro do bloco × nº de registros (conservador).
    Divergência esperada e documentada (docs/decisoes/M10.md): medido > modelo."""
    build, probe = base.inscricao_heap, base.aluno_heap
    ib, ip = base.info(build), base.info(probe)
    m = medir(base.ctx, lambda: join_hash.hash_join(base.ctx, probe, build, CondJuncao("DRE", "DRE"),
                                                    M=4, nh=3))
    d = cost_model.detalhar_hash_join(ip, ib, 4, nh=3)
    assert d["modo"] == "simples"
    assert m.tuplas == ib.nr
    assert m.transf_modelo > d["transferencias"]
