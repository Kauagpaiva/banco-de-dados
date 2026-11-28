"""E09-loader — carga, índices e catálogo."""
import pytest

from src.access.access_methods import REGISTRY, EspecMetodo, EspecIndice, montar
from src.access.esquemas import ALUNO
from src.bench.datagen import gerar_tabela, limiares_cr
from src.bench.loader import carregar
from src.common.tipos import Predicado
from src.executor.selection import select


@pytest.mark.parametrize('rotulo', sorted(REGISTRY))
def test_carregar_configuracoes(ctx, rotulo):
    espec = REGISTRY[rotulo]
    regs = list(gerar_tabela(ctx.cfg, 'Aluno'))[:75]
    am = carregar(ctx, 'Aluno', espec, iter(regs))
    assert sorted(r['DRE'] for _, r in am.tabela.scan()) == sorted(r['DRE'] for r in regs)
    info = ctx.catalog.tabela('Aluno')
    assert info.nr == 75 and info.br == am.tabela.num_blocks()
    assert info.V['DRE'] == 75 and info.V['cod_curso'] == len({r['cod_curso'] for r in regs})
    assert info.fr == info.nr / info.br and info.tam_registro > 0
    for campo, idx in am.indices.items():
        assert info.indice(campo).num_blocks == idx.num_blocks()
        it, _ = select(ctx, am, Predicado(campo, '=', regs[0][campo]), 'HASH_SEC' if idx.unique else 'A4')
        assert sorted(r['DRE'] for r in it) == sorted(r['DRE'] for r in regs if r[campo] == regs[0][campo])
    am.close()
    am = montar(ctx, ALUNO, espec)
    assert am.tabela.num_registros() == 75 and ctx.catalog.tabela('Aluno').nr == 75
    am.close()


def test_carregar_gerador_e_limiares(ctx):
    am = carregar(ctx, 'Aluno', EspecMetodo('heap'))
    assert am.tabela.num_registros() == ctx.cfg.volumes['Aluno']
    assert ctx.catalog.obter('limiares_cr') == limiares_cr(ctx.cfg)
    am.close()


def test_carregar_bplus_nao_unica_com_secundario(ctx):
    espec = EspecMetodo('bplus', 'cod_curso', False, (EspecIndice('CR', 'bplus', clustering=True),))
    regs = list(gerar_tabela(ctx.cfg, 'Aluno'))[:80]
    for i, rec in enumerate(regs):
        rec.update(cod_curso=1, CR=float(i % 4))
    am = carregar(ctx, 'Aluno', espec, regs)
    it, _ = select(ctx, am, Predicado('CR', '>=', 1.0), 'A6')
    assert sorted(r['DRE'] for r in it) == sorted(r['DRE'] for r in regs if r['CR'] >= 1.0)
    am.close()


def test_bulk_load_identidade_repetida_limpa_configuracao(ctx):
    from src.common.erros import ChaveDuplicadaError
    espec = EspecMetodo('bplus', 'cod_curso', False, (EspecIndice('CR', 'bplus', clustering=True),))
    r = next(gerar_tabela(ctx.cfg, 'Aluno'))
    with pytest.raises(ChaveDuplicadaError):
        carregar(ctx, 'Aluno', espec, [r, dict(r)])
    am = carregar(ctx, 'Aluno', espec, [r])
    assert am.tabela.num_registros() == 1
    am.close()


@pytest.mark.parametrize('espec,campo,caminho', [
    (EspecMetodo('heap', indices=(EspecIndice('DRE', 'bplus', True),)), 'DRE', 'A4'),
    (EspecMetodo('bplus', 'DRE', indices=(EspecIndice('prof_orientador', 'bplus'),)), 'prof_orientador', 'A4'),
    (EspecMetodo('bplus', 'DRE', indices=(EspecIndice('CPF', 'hash', True),)), 'CPF', 'HASH_SEC'),
])
def test_configuracoes_opcionais_m9(ctx, espec, campo, caminho):
    from src.access.access_methods import inserir, remover
    regs = list(gerar_tabela(ctx.cfg, 'Aluno'))[:100]
    am = carregar(ctx, 'Aluno', espec, regs)
    alvo = next(r for r in regs if r[campo] is not None)
    idx = am.indices[campo]
    assert idx.unique == espec.indices[0].unique
    def verificar(esperados):
        it, _ = select(ctx, am, Predicado(campo, '=', alvo[campo]), caminho)
        assert sorted(r['DRE'] for r in it) == sorted(r['DRE'] for r in esperados if r[campo] == alvo[campo])
    verificar(regs)
    if espec.org == 'bplus':
        am.tabela.reorganize()
        verificar(regs)
    remover(am, am.tabela.find('DRE', alvo['DRE']))
    verificar([r for r in regs if r != alvo])
    inserir(am, alvo)
    verificar(regs)
    if espec.org == 'heap':
        it, _ = select(ctx, am, Predicado(campo, '>=', alvo[campo]), 'A6')
        assert sorted(r['DRE'] for r in it) == sorted(r['DRE'] for r in regs if r[campo] >= alvo[campo])
    am.close()
