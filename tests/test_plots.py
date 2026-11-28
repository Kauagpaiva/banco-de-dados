"""Testes do M12 (E17): gráficos e RESUMO.md a partir de CSVs no formato do runner."""
from __future__ import annotations

import csv
from types import SimpleNamespace as NS

import pandas as pd
import pytest

from src.bench import plots
from src.bench.runner import COLUNAS, COLUNAS_OCUPACAO


def _linha(**kw):
    base = {c: "" for c in COLUNAS}
    base.update(exp="x", operacao="selecao", algoritmo="A1_linear", caminho="A1_linear",
                org_r="heap", idx_r="-", tam_r=1000, seletividade=0.01, politica="LRU", M=10,
                block_size=4096, rep=1, leituras=50, gravacoes=0, seq=49, seeks=1, requests=50,
                hits=0, misses=50, hit_rate=0.0, dirty_evictions=0, forced_writes=0,
                est_transf=52, est_seeks=1, dif_rel=-0.04, tuplas_saida=10, tempo_s=0.01,
                ok_sqlite=True)
    base.update(kw)
    return base


def _gravar(caminho, linhas, colunas=COLUNAS):
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(colunas))
        w.writeheader()
        w.writerows(linhas)
    return caminho


def _juncao(alg, caso, tam, rep=1, transf=100, politica="LRU"):
    org = {"a": ("heap", "-", "heap", "-"), "b": ("bplus(codigo)", "-", "heap", "-"),
           "c": ("bplus(codigo)", "-", "bplus(cod_curso,NU)", "-"),
           "d": ("bplus(codigo)", "-", "heap", "bplus(cod_curso,NU)"),
           "e": ("heap", "hash(codigo)", "heap", "bplus(cod_curso,NU)")}[caso]
    org_r, idx_r, org_s, idx_s = org
    tam_r, tam_s = tam
    if alg == "inl":  # externa = detalhe
        org_r, idx_r, org_s, idx_s = org_s, idx_s, org_r, idx_r
        tam_r, tam_s = tam_s, tam_r
    return _linha(exp="j", operacao="juncao", algoritmo=alg, caminho="", org_r=org_r,
                  idx_r=idx_r, org_s=org_s, idx_s=idx_s, tam_r=tam_r, tam_s=tam_s,
                  seletividade="", rep=rep, leituras=transf, gravacoes=transf // 10,
                  est_transf=transf, politica=politica)


@pytest.mark.parametrize("caso", list("abcde"))
@pytest.mark.parametrize("alg", ["bnl", "inl"])
def test_caso_juncao_reconhece_a_e(caso, alg):
    li = _juncao(alg, caso, (10, 100))
    r = NS(**{k: str(v) for k, v in li.items()})
    assert plots.caso_juncao(r) == caso


def test_caso_vazio_fora_de_juncao():
    assert plots.caso_juncao(NS(**{k: str(v) for k, v in _linha().items()})) == ""


def test_agregar_media_e_ok(tmp_path):
    p = _gravar(tmp_path / "x.csv", [_linha(rep=1, leituras=10), _linha(rep=2, leituras=20),
                                     _linha(rep=1, leituras=7, caminho="A2", algoritmo="A2",
                                            ok_sqlite=False)])
    ag = plots.agregar(plots.carregar(p))
    assert len(ag) == 2
    a1 = ag[ag["caminho"] == "A1_linear"].iloc[0]
    assert a1["transf"] == 15 and a1["reps"] == 2 and a1["ok_sqlite"]
    assert not ag[ag["caminho"] == "A2"].iloc[0]["ok_sqlite"]


def test_ok_vazio_nao_conta_como_validado(tmp_path):
    p = _gravar(tmp_path / "x.csv", [_linha(ok_sqlite="")])
    assert not plots.agregar(plots.carregar(p)).iloc[0]["ok_sqlite"]


def test_rotulos_so_com_colunas_que_variam(tmp_path):
    p = _gravar(tmp_path / "x.csv", [_linha(block_size=2048), _linha(block_size=8192)])
    assert plots.rotulos(plots.agregar(plots.carregar(p))) == ["B=2048", "B=8192"]


def test_selecao_gera_so_medido_estimado(tmp_path):
    p = _gravar(tmp_path / "sel.csv", [_linha(rep=k) for k in (1, 2, 3)])
    feitos = plots.gerar_graficos(p, tmp_path / "plots")
    assert [f.name for f in feitos] == ["sel_medido_estimado.png"]
    assert feitos[0].stat().st_size > 0


def test_juncao_politicas_e_ocupacao(tmp_path):
    linhas = [_juncao(alg, c, tam, rep=k, transf=100 * (1 + i))
              for i, tam in enumerate([(10, 100), (100, 1000)])
              for c in "abcde" for alg in ("bnl", "smj", "hash", "inl") for k in (1, 2, 3)]
    linhas += [_juncao("bnl", "a", (10, 100), politica=p) for p in ("MRU", "FIFO", "CLOCK")]
    p = _gravar(tmp_path / "j.csv", linhas)
    _gravar(tmp_path / "j_ocupacao.csv",
            [{"exp": "j", "tabela": "Aluno", "metodo": "heap", "estrutura": "organizacao",
              "momento": "carga", "dados": 5, "overflow": 0, "indice": 0, "total": 5,
              "registros": 80}], COLUNAS_OCUPACAO)
    nomes = {f.name for f in plots.gerar_graficos(p, tmp_path / "plots")}
    assert nomes == {"j_medido_estimado.png", "j_hit_rate.png", "j_juncao.png",
                     "j_ocupacao.png"}


def test_manutencao_sem_estimativa_nao_quebra(tmp_path):
    p = _gravar(tmp_path / "m.csv", [_linha(operacao="manutencao", algoritmo="", caminho="",
                                            est_transf="", est_seeks="", dif_rel="")])
    assert plots.gerar_graficos(p, tmp_path / "plots") == []


def test_resumo_md(tmp_path):
    _gravar(tmp_path / "sel.csv", [_linha(rep=k) for k in (1, 2, 3)])
    _gravar(tmp_path / "j.csv", [_juncao("bnl", "a", (10, 100))])
    plots.main([str(tmp_path), "--nota", "perfil teste"])
    md = (tmp_path / "RESUMO.md").read_text(encoding="utf-8")
    assert "perfil teste" in md and "## sel" in md and "## j" in md
    assert "| sel | 1 | 3 | 1/1 |" in md
    assert "plots/sel_medido_estimado.png" in md
    assert (tmp_path / "plots" / "j_juncao.png").exists()


def test_tabela_md_escapa_barra():
    md = plots.tabela_md(pd.DataFrame({"a": ["x|y"], "b": [0.5]}))
    assert md.splitlines() == ["| a | b |", "|---|---|", "| x\\|y | 0.5 |"]


def test_rotulo_nao_repete_algoritmo_igual_ao_caminho(tmp_path):
    p = _gravar(tmp_path / "x.csv", [_linha(), _linha(algoritmo="A2", caminho="A2",
                                                     org_r="bplus(DRE)")])
    assert plots.rotulos(plots.agregar(plots.carregar(p))) == ["A1_linear heap", "A2 bplus(DRE)"]


def test_tabela_md_escapa_barra_no_cabecalho():
    assert plots.tabela_md(pd.DataFrame({"|x|": [1]})).splitlines()[0] == r"| \|x\| |"


def test_resumo_fora_da_pasta_aponta_para_plots(tmp_path):
    pasta = tmp_path / "completo"
    pasta.mkdir()
    _gravar(pasta / "sel.csv", [_linha(rep=k) for k in (1, 2, 3)])
    plots.main([str(pasta), "--resumo", str(tmp_path / "RESUMO.md")])
    md = (tmp_path / "RESUMO.md").read_text(encoding="utf-8")
    assert "](completo/plots/sel_medido_estimado.png)" in md


def test_pontos_com_mesma_config_nao_se_fundem(tmp_path):
    linhas = [_linha(rep=k, leituras=10) for k in (1, 2, 3)]
    linhas += [_linha(rep=k, leituras=30) for k in (1, 2, 3)]  # mesmo rótulo, outro predicado
    ag = plots.agregar(plots.carregar(_gravar(tmp_path / "x.csv", linhas)))
    assert list(ag["transf"]) == [10, 30] and list(ag["reps"]) == [3, 3]
    assert plots.rotulos(ag) == ["selecao", "selecao #2"]


def test_caso_lido_do_caminho_do_runner():
    li = _juncao("smj", "a", (10, 100))
    li.update(caminho="caso_d")
    assert plots.caso_juncao(NS(**{k: str(v) for k, v in li.items()})) == "d"


def test_sem_hit_rate_quando_politica_acompanha_algoritmo(tmp_path):
    linhas = [_juncao("bnl", "a", (10, 100), politica="MRU"), _juncao("smj", "a", (10, 100))]
    nomes = {f.name for f in plots.gerar_graficos(_gravar(tmp_path / "j.csv", linhas),
                                                  tmp_path / "plots")}
    assert "j_hit_rate.png" not in nomes and "j_juncao.png" in nomes


def test_juncao_nao_faz_media_entre_block_sizes(tmp_path, monkeypatch):
    linhas = [dict(_juncao("bnl", "a", (10, 100), transf=t), block_size=b)
              for b, t in ((2048, 400), (8192, 100))]
    capturado = {}
    original = plots._barras

    def espiao(ax, xs, alturas, *a, **k):
        capturado.setdefault("alturas", []).extend(list(alturas))
        return original(ax, xs, alturas, *a, **k)

    monkeypatch.setattr(plots, "_barras", espiao)
    plots.grafico_juncao(plots.agregar(plots.carregar(_gravar(tmp_path / "j.csv", linhas))),
                         tmp_path, "j")
    assert sorted(capturado["alturas"]) == [110.0, 440.0]


def test_tabela_md_inteiros_e_nan():
    md = plots.tabela_md(pd.DataFrame({"a": [100000.0, float("nan"), 1234.5]}))
    assert md.splitlines()[2:] == ["| 100 000 |", "| - |", "| 1 234.5 |"]
