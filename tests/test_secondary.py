"""E08 — índice secundário persistente, SKS 14.3.5/14.4.2."""
import random
import pytest

from src.access.contracts import Campo
from src.access.secondary_bplus import BPlusIndex
from src.common.erros import ChaveDuplicadaError
from src.common.tipos import RID


def test_indice_multiplas_paginas_e_persistencia(bm):
    idx = BPlusIndex(bm, 'multi', Campo('k', 'int'), clustering=True)
    idx.open()
    refs = [RID(i // 11 + 1, i % 11) for i in range(1100)]
    ordem = refs[:]
    random.Random(42).shuffle(ordem)
    for ref in ordem:
        idx.insert(7, ref)
    assert idx.num_blocks() > 2
    assert idx._arvore.num_registros() == 1
    assert list(idx.search_eq(7)) == refs
    idx.check_invariants()
    idx.close()
    idx = BPlusIndex(bm, 'multi', Campo('k', 'int'), clustering=True)
    idx.open()
    assert list(idx.search_eq(7)) == refs
    for ref in refs:
        idx.delete(7, ref)
    assert list(idx.search_eq(7)) == []
    assert idx.num_blocks() == 1
    idx.check_invariants()
    idx.close()


def test_indice_chaves_e_faixas(bm):
    idx = BPlusIndex(bm, 'faixa', Campo('k', 'int'))
    idx.open()
    for k in range(400):
        idx.insert(k, RID(k + 1, 0))
    assert idx.altura() > 1
    assert list(idx.search_range(50, 53, False, True)) == [RID(k + 1, 0) for k in range(51, 54)]
    for k in range(400):
        idx.delete(k, RID(k + 1, 0))
    idx.check_invariants()
    assert idx.altura() == 1
    idx.close()


def test_indice_unique_e_chave_logica(bm):
    idx = BPlusIndex(bm, 'logical', Campo('k', 'varchar(10)'), unique=True, refs_por_chave=True)
    idx.open()
    idx.insert('x', 1234)
    with pytest.raises(ChaveDuplicadaError):
        idx.insert('x', 5678)
    assert list(idx.search_eq('x')) == [1234]
    with pytest.raises(KeyError):
        idx.delete('x', 5678)
    idx.check_invariants()
    idx.close()

from src.access.access_methods import REGISTRY, EspecMetodo, EspecIndice, montar, inserir, remover
from src.access.esquemas import ALUNO
from src.bench.datagen import gerar_tabela
from src.common.tipos import Predicado
from src.executor.selection import select


@pytest.mark.parametrize('rotulo', sorted(REGISTRY))
def test_registry(ctx, rotulo):
    espec = REGISTRY[rotulo]
    am = montar(ctx, ALUNO, espec, nr_estimado=30)
    regs = list(gerar_tabela(ctx.cfg, 'Aluno'))[:30]
    for rec in regs:
        inserir(am, rec)
    for campo, idx in am.indices.items():
        chave = regs[0][campo]
        caminho = 'HASH_SEC' if espec.org == 'heap' and idx.unique else 'A4'
        it, _ = select(ctx, am, Predicado(campo, '=', chave), caminho)
        assert sorted(r['DRE'] for r in it) == sorted(r['DRE'] for r in regs if r[campo] == chave)
        if not idx.unique:
            it, _ = select(ctx, am, Predicado(campo, '>=', chave), 'A6')
            assert sorted(r['DRE'] for r in it) == sorted(r['DRE'] for r in regs if r[campo] >= chave)
    rid = am.tabela.find('DRE', regs[0]['DRE'])
    remover(am, rid)
    assert am.tabela.num_registros() == 29
    assert am.ocupacao()['total'] == am.tabela.num_blocks() + sum(i.num_blocks() for i in am.indices.values())
    am.close()


def test_bplus_nonunique_com_indice_secundario(ctx):
    # Todas as tuplas compartilham chave de organização, mas possuem PK distinta.
    espec = EspecMetodo('bplus', 'cod_curso', False, (EspecIndice('CR', 'bplus', clustering=True),))
    am = montar(ctx, ALUNO, espec, nr_estimado=100)
    regs = list(gerar_tabela(ctx.cfg, 'Aluno'))[:100]
    for i, r in enumerate(regs):
        r.update(cod_curso=1, CR=float(i % 3))
        inserir(am, r)
    am.tabela.reorganize()
    for op, chave in [('=', 1.0), ('>=', 1.0)]:
        it, _ = select(ctx, am, Predicado('CR', op, chave), 'A4' if op == '=' else 'A6')
        assert sorted(r['DRE'] for r in it) == sorted(r['DRE'] for r in regs if Predicado('CR', op, chave).avaliar(r))
    remover(am, am.tabela.find('DRE', regs[0]['DRE']))
    it, _ = select(ctx, am, Predicado('CR', '=', 0.0), 'A4')
    assert sorted(r['DRE'] for r in it) == sorted(r['DRE'] for r in regs[1:] if r['CR'] == 0.0)
    am.close()


def test_area_indice_e_io_frio(bm):
    idx = BPlusIndex(bm, 'io', Campo('k', 'int'))
    idx.open()
    idx.insert(1, RID(1, 1))
    bm.drop_all()
    bm.reset_stats()
    assert list(idx.search_eq(1)) == [RID(1, 1)]
    stats = bm.stats()
    # E15: referência única fica embutida na folha → só a árvore é lida (antes: + 1 página de refs)
    assert stats['reads'] >= 1 and bm.num_blocks(idx._fid) == 0
    assert stats['por_area']['indice']['requests'] >= 1
    assert stats['por_area']['dados']['requests'] == 0
    idx.insert(1, RID(2, 3))                       # 2ª referência: materializa a cadeia
    bm.drop_all()
    bm.reset_stats()
    assert sorted(idx.search_eq(1)) == [RID(1, 1), RID(2, 3)]
    assert bm.stats()['reads'] >= 2 and bm.num_blocks(idx._fid) == 1
    idx.delete(1, RID(1, 1))
    idx.delete(1, RID(2, 3))
    assert list(idx.search_eq(1)) == []
    idx.insert(7, RID(5, 9))
    idx.delete(7, RID(5, 9))                       # remoção de referência embutida
    assert list(idx.search_eq(7)) == []
    idx.check_invariants()
    idx.close()


def test_unique_secundario_preserva_tabela_apos_falha(ctx):
    am = montar(ctx, ALUNO, REGISTRY['heap+hash(CPF)'])
    registros = gerar_tabela(ctx.cfg, 'Aluno')
    r, s = next(registros), next(registros)
    inserir(am, r)
    s['CPF'] = r['CPF']
    with pytest.raises(ChaveDuplicadaError):
        inserir(am, s)
    assert am.tabela.num_registros() == 1
    assert len(list(am.indices['CPF'].search_eq(r['CPF']))) == 1
    am.close()
