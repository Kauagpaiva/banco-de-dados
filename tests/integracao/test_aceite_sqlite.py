"""Aceite de E10–E12 no sistema real (M10): resultado do executor == SQLite (multiconjunto).

Diferente dos testes unitários de M5/M5J (que rodam contra fakes), aqui tudo é real:
`loader.carregar` (M8) monta as configurações do `REGISTRY` sobre o BufferManager/FileManager
(M1), Heap/B+/Hash/índices (M2–M4, M8), e o oráculo é o banco de `sqlite_ref.exportar` (M7)
gerado com a **mesma** Config (mesma semente e volumes reduzidos de `_base.VOLUMES`).

- E10 (15.2–15.3): cada caminho válido × campo sem índice / da organização primária / com índice
  secundário × seletividade {1%, 50%} (CR usa `limiares_cr`; DRE/cod_curso usam quantis).
- E11 (15.4, 15.5.2–15.5.3): external_sort, BNL (externa r/s/auto, toss) e INL com M=3 e M=64.
- E12 (15.5.4–15.5.5): SMJ e hash join, nos 3 tamanhos × PK–FK, UNIQUE (CPF), NOT UNIQUE
  (professor), M=3 e M=64, materializado ou não; skew (90% da FK num valor).
Toda execução termina sem páginas pinadas (`assert_no_pins`) e sem `MemoryBudgetError`.
"""
from __future__ import annotations

import sqlite3
from collections import Counter
from dataclasses import dataclass

import pytest

from src.access.access_methods import REGISTRY, EspecIndice, EspecMetodo
from src.access.context import criar_contexto
from src.access.esquemas import ESQUEMAS
from src.bench import datagen, loader, sqlite_ref
from src.common.tipos import CondJuncao, Predicado
from src.executor import join_bnl, join_hash, join_inl, join_smj, selection, sort
from tests.integracao._base import configurar

M_GRANDE = 64
MS = (3, M_GRANDE)

#: Configurações extras (fora do REGISTRY) para ter CR com índice secundário / organização.
ESPEC_EXTRA = {
    "heap+bplus(CR)": EspecMetodo("heap", indices=(EspecIndice("CR", "bplus"),), nome="heap+bplus(CR)"),
    "bplus(CR)": EspecMetodo("bplus", "CR", False, nome="bplus(CR)"),
}
#: Aluno é carregado em todas as configurações; as demais tabelas só como heap.
CONFIGS_ALUNO = [*REGISTRY, *ESPEC_EXTRA]


def _espec(nome: str) -> EspecMetodo:
    return REGISTRY.get(nome) or ESPEC_EXTRA[nome]


# =========================================================================== infraestrutura
def _tupla(esquema, rec: dict, prefixo: str = "") -> tuple:
    return tuple(sqlite_ref.para_sqlite(rec[prefixo + n]) for n in esquema.nomes())


def _consultar(ref, sql: str, params=()) -> list[tuple]:
    if isinstance(ref, sqlite3.Connection):
        return ref.execute(sql, tuple(params)).fetchall()
    return sqlite_ref.consultar(ref, sql, params)


def _sql_juncao(r: str, s: str, cond: CondJuncao) -> str:
    return (f'SELECT r.*, s.* FROM "{r}" AS r JOIN "{s}" AS s '
            f'ON r."{cond.campo_r}" = s."{cond.campo_s}"')


def _esgotar(ctx, saida) -> list[dict]:
    try:
        return list(saida)
    finally:
        ctx.bm.assert_no_pins()


def _saida_juncao(regs: list[dict], r: str, s: str) -> Counter:
    er, es = ESQUEMAS[r], ESQUEMAS[s]
    return Counter(_tupla(er, x, f"{r}.") + _tupla(es, x, f"{s}.") for x in regs)


@dataclass
class Base:
    ctx: object
    ref: object                 # caminho do ref.sqlite ou conexão em memória
    am: dict                    # (tabela, config) -> AccessMethod
    alunos: list

    def aluno(self, config: str):
        return self.am[("Aluno", config)]

    def heap(self, tabela: str):
        return self.am[(tabela, "heap")]


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    cfg = configurar(M=M_GRANDE, dados=3)
    pasta = tmp_path_factory.mktemp("aceite")
    ref = sqlite_ref.exportar(cfg, pasta / "ref.sqlite")
    ctx = criar_contexto(cfg, pasta / "dados")
    try:
        alunos = list(datagen.gerar_tabela(cfg, "Aluno"))
        am = {("Aluno", c): loader.carregar(ctx, "Aluno", _espec(c), alunos) for c in CONFIGS_ALUNO}
        for t in ("Curso", "Disciplina", "Turma", "Inscricao_Aluno_Turma", "Detalhes_do_Aluno"):
            am[(t, "heap")] = loader.carregar(ctx, t, REGISTRY["heap"])
        ctx.bm.flush_all()
        yield Base(ctx, ref, am, alunos)
    finally:
        ctx.close()


def test_carga_igual_sqlite(base):
    """Pré-condição: cada configuração carregada contém exatamente as tuplas do SQLite."""
    for (tab, config), am in base.am.items():
        esq = ESQUEMAS[tab]
        obtido = Counter(_tupla(esq, rec) for _, rec in am.tabela.scan())
        esperado = Counter(_consultar(base.ref, f'SELECT * FROM "{tab}"'))
        assert obtido == esperado, f"{tab}/{config}"
    base.ctx.bm.assert_no_pins()


# =========================================================================== E10 — seleção
def _quantil(base, campo: str, frac: float):
    vals = sorted(a[campo] for a in base.alunos)
    return vals[max(0, min(len(vals) - 1, round(frac * len(vals)) - 1))]


def _pred(base, campo: str, sel: str) -> Predicado:
    """Predicado em `campo` com seletividade `sel` ∈ {eq, 1%, 50%}."""
    if sel == "eq":
        return Predicado(campo, "=", base.alunos[len(base.alunos) // 3][campo])
    if campo == "CR":
        lim = datagen.limiares_cr(base.ctx.cfg)
        return Predicado("CR", ">", lim["x1"]) if sel == "1%" else Predicado("CR", "<", lim["x50"])
    frac = 0.01 if sel == "1%" else 0.5
    return Predicado(campo, "<=", _quantil(base, campo, frac))


#: (config, caminho, campo, seletividades) — todas as combinações válidas de E10.
CASOS_SELECAO = [
    # campo sem índice (busca linear)
    ("heap", "A1_linear", "CR", ("1%", "50%")),
    ("heap", "A1_linear", "cod_curso", ("eq",)),
    ("heap", "A1_chave", "DRE", ("eq",)),
    ("hash-unique", "A1_linear", "CR", ("1%", "50%")),
    ("bplus-unique", "A1_linear", "cod_curso", ("eq", "50%")),
    # campo da organização primária
    ("bplus-unique", "A2", "DRE", ("eq",)),
    ("bplus-unique", "A5", "DRE", ("1%", "50%")),
    ("bplus-nonunique", "A3", "cod_curso", ("eq",)),
    ("bplus-nonunique", "A5", "cod_curso", ("1%", "50%")),
    ("bplus(CR)", "A5", "CR", ("1%", "50%")),
    ("hash-unique", "HASH_PRIM", "DRE", ("eq",)),
    ("hash-nonunique", "HASH_PRIM", "cod_curso", ("eq",)),
    # campo com índice secundário
    ("heap+hash(CPF)", "HASH_SEC", "CPF", ("eq",)),
    ("heap+bplus(cod_curso)", "A4", "cod_curso", ("eq",)),
    ("heap+bplus(cod_curso)", "A6", "cod_curso", ("1%", "50%")),
    ("heap+bplus(CR)", "A6", "CR", ("1%", "50%")),
    ("bplus+clustering", "A4", "cod_curso", ("eq",)),
    ("bplus+clustering", "A6", "cod_curso", ("1%", "50%")),
    ("hash+clustering", "A4", "cod_curso", ("eq",)),
    ("hash+clustering", "A6", "cod_curso", ("1%", "50%")),
]


@pytest.mark.parametrize("config,caminho,campo,sel", [
    pytest.param(c, cam, f, s, id=f"{c}-{cam}-{f}-{s}")
    for c, cam, f, sels in CASOS_SELECAO for s in sels])
def test_selecao_igual_sqlite(base, config, caminho, campo, sel):
    am = base.aluno(config)
    pred = _pred(base, campo, sel)
    base.ctx.drop_all()
    it, met = selection.select(base.ctx, am, pred, caminho)
    obtido = Counter(_tupla(am.esquema, r) for r in _esgotar(base.ctx, it))
    esperado = Counter(_consultar(base.ref, f'SELECT * FROM "Aluno" WHERE "{pred.campo}" {pred.op} ?',
                                  [sqlite_ref.para_sqlite(pred.valor)]))
    assert esperado, "caso degenerado: o SQLite não devolveu nada"
    assert obtido == esperado
    assert met["tuplas_saida"] == sum(esperado.values())
    if sel == "1%" and campo in ("CR", "DRE"):
        assert sum(esperado.values()) <= 0.02 * len(base.alunos) + 1


# =========================================================================== E11 — ordenação
@pytest.mark.parametrize("M", MS)
@pytest.mark.parametrize("chave", ["CR", "nome", ("cod_curso", "DRE")])
def test_external_sort_igual_sqlite(base, M, chave):
    am = base.heap("Aluno")
    chaves = chave if isinstance(chave, tuple) else (chave,)
    base.ctx.drop_all()
    tmp, _ = sort.external_sort(base.ctx, am.tabela, am.esquema, chave, M=M)
    try:
        regs = list(tmp.scan())
    finally:
        tmp.delete()
    base.ctx.bm.assert_no_pins()
    assert [tuple(r[c] for c in chaves) for r in regs] == sorted(tuple(a[c] for c in chaves)
                                                                 for a in base.alunos)
    ordem = ", ".join(f'"{c}"' for c in chaves)
    esperado = _consultar(base.ref, f'SELECT * FROM "Aluno" ORDER BY {ordem}')
    assert Counter(_tupla(am.esquema, r) for r in regs) == Counter(esperado)


# =========================================================================== E11/E12 — junções
@dataclass(frozen=True)
class CasoJuncao:
    id: str
    r: str
    s: str
    cond: CondJuncao


#: 3 tamanhos (menor = Curso/Disciplina/Turma; maior = Aluno/Inscricao/Detalhes) ×
#: PK–FK, UNIQUE (CPF), NOT UNIQUE (professor).
CASOS_JUNCAO = [
    CasoJuncao("menor-menor-pkfk", "Turma", "Disciplina", CondJuncao("cod_disciplina", "codigo")),
    CasoJuncao("menor-menor-prof", "Curso", "Turma", CondJuncao("prof_coordenador", "professor")),
    CasoJuncao("maior-menor-pkfk", "Aluno", "Curso", CondJuncao("cod_curso", "codigo")),
    CasoJuncao("menor-maior-pkfk", "Turma", "Inscricao_Aluno_Turma", CondJuncao("numero", "numero_turma")),
    CasoJuncao("menor-maior-prof", "Turma", "Aluno", CondJuncao("professor", "prof_orientador")),
    CasoJuncao("maior-maior-pkfk", "Inscricao_Aluno_Turma", "Aluno", CondJuncao("DRE", "DRE")),
    CasoJuncao("maior-maior-cpf", "Detalhes_do_Aluno", "Aluno", CondJuncao("CPF", "CPF")),
]


def _conferir_juncao(base, caso: CasoJuncao, operar) -> None:
    base.ctx.drop_all()
    it, met = operar()
    regs = _esgotar(base.ctx, it)
    esperado = Counter(_consultar(base.ref, _sql_juncao(caso.r, caso.s, caso.cond)))
    assert esperado, f"{caso.id}: junção vazia no SQLite (caso degenerado)"
    assert _saida_juncao(regs, caso.r, caso.s) == esperado
    assert met["tuplas_saida"] == sum(esperado.values())


@pytest.mark.parametrize("M", MS)
@pytest.mark.parametrize("caso", CASOS_JUNCAO, ids=lambda c: c.id)
def test_bnl_igual_sqlite(base, caso, M):
    r, s = base.heap(caso.r), base.heap(caso.s)
    _conferir_juncao(base, caso, lambda: join_bnl.block_nested_loop(base.ctx, r, s, caso.cond, M=M))


@pytest.mark.parametrize("externa,toss,politica", [
    ("r", False, "LRU"), ("s", False, "LRU"), ("auto", True, "MRU"), ("r", True, "MRU")])
def test_bnl_variantes_igual_sqlite(base, externa, toss, politica):
    caso = CASOS_JUNCAO[5]
    r, s = base.heap(caso.r), base.heap(caso.s)
    base.ctx.set_policy("dados", politica)          # as tabelas lidas vivem na área `dados`
    try:
        _conferir_juncao(base, caso, lambda: join_bnl.block_nested_loop(
            base.ctx, r, s, caso.cond, M=3, externa=externa, toss=toss))
    finally:
        base.ctx.set_policy("dados", base.ctx.cfg.policy_for("dados"))


#: INL: s precisa de estrutura no campo de junção (organização primária ou índice secundário).
CASOS_INL = [
    (CASOS_JUNCAO[5], "bplus-unique"),            # A2 na B+ primária (DRE)
    (CASOS_JUNCAO[5], "hash-unique"),             # hash primário (DRE)
    (CASOS_JUNCAO[6], "heap+hash(CPF)"),          # HashIndex secundário UNIQUE
    (CasoJuncao("menor-maior-fk-idx", "Curso", "Aluno", CondJuncao("codigo", "cod_curso")),
     "heap+bplus(cod_curso)"),                    # B+ secundária NOT UNIQUE
    (CasoJuncao("menor-maior-fk-org", "Curso", "Aluno", CondJuncao("codigo", "cod_curso")),
     "bplus-nonunique"),                          # B+ primária NOT UNIQUE
    (CasoJuncao("menor-maior-fk-hash", "Curso", "Aluno", CondJuncao("codigo", "cod_curso")),
     "hash-nonunique"),
]


@pytest.mark.parametrize("M", MS)
@pytest.mark.parametrize("caso,config", CASOS_INL, ids=lambda x: getattr(x, "id", x))
def test_inl_igual_sqlite(base, caso, config, M):
    r, s = base.heap(caso.r), base.aluno(config)
    _conferir_juncao(base, caso, lambda: join_inl.indexed_nested_loop(base.ctx, r, s, caso.cond, M=M))


@pytest.mark.parametrize("M", MS)
@pytest.mark.parametrize("caso", CASOS_JUNCAO, ids=lambda c: c.id)
def test_smj_igual_sqlite(base, caso, M):
    r, s = base.heap(caso.r), base.heap(caso.s)
    _conferir_juncao(base, caso, lambda: join_smj.sort_merge_join(base.ctx, r, s, caso.cond, M=M))


def test_smj_entrada_ja_ordenada_igual_sqlite(base):
    """s = B+ primária na chave de junção (SMJ pode pular a ordenação de s)."""
    caso = CASOS_JUNCAO[5]
    r, s = base.heap(caso.r), base.aluno("bplus-unique")
    _conferir_juncao(base, caso, lambda: join_smj.sort_merge_join(base.ctx, r, s, caso.cond, M=3))


@pytest.mark.parametrize("M", MS)
@pytest.mark.parametrize("caso", CASOS_JUNCAO, ids=lambda c: c.id)
def test_hash_join_igual_sqlite(base, caso, M):
    r, s = base.heap(caso.r), base.heap(caso.s)
    _conferir_juncao(base, caso, lambda: join_hash.hash_join(base.ctx, r, s, caso.cond, M=M))


@pytest.mark.parametrize("algoritmo", ["bnl", "smj", "hash"])
def test_juncao_materializada_igual_sqlite(base, algoritmo):
    caso = CASOS_JUNCAO[5]
    r, s = base.heap(caso.r), base.heap(caso.s)
    f = {"bnl": join_bnl.block_nested_loop, "smj": join_smj.sort_merge_join,
         "hash": join_hash.hash_join}[algoritmo]
    _conferir_juncao(base, caso, lambda: f(base.ctx, r, s, caso.cond, M=8, materializar=True))


# =========================================================================== E12 — skew
@pytest.fixture(scope="module")
def base_skew(tmp_path_factory):
    """90% de Aluno.cod_curso (FK) num único curso; 90% de Disciplina.cod_curso no mesmo curso.
    Referência = SQLite em memória com as mesmas tuplas."""
    cfg = configurar(M=M_GRANDE, dados=3)
    ctx = criar_contexto(cfg, tmp_path_factory.mktemp("skew"))
    con = sqlite3.connect(":memory:")
    try:
        cursos = list(datagen.gerar_tabela(cfg, "Curso"))
        c0 = cursos[0]["codigo"]
        regs = {"Curso": cursos}
        for t, n_skew in (("Aluno", 0.9), ("Disciplina", 0.9)):
            rs = list(datagen.gerar_tabela(cfg, t))
            for i, rec in enumerate(rs):
                if i < n_skew * len(rs):
                    rec["cod_curso"] = c0
            regs[t] = rs
        am = {}
        for t, rs in regs.items():
            esq = ESQUEMAS[t]
            con.execute(f'CREATE TABLE "{t}" (' + ", ".join(f'"{n}"' for n in esq.nomes()) + ")")
            con.executemany(f'INSERT INTO "{t}" VALUES ({", ".join("?" * len(esq.campos))})',
                            [_tupla(esq, x) for x in rs])
            am[(t, "heap")] = loader.carregar(ctx, t, REGISTRY["heap"], rs)
        ctx.bm.flush_all()
        yield Base(ctx, con, am, regs["Aluno"])
    finally:
        ctx.close()
        con.close()


CASOS_SKEW = [
    CasoJuncao("skew-fk", "Aluno", "Curso", CondJuncao("cod_curso", "codigo")),
    CasoJuncao("skew-dup-dup", "Aluno", "Disciplina", CondJuncao("cod_curso", "cod_curso")),
]


@pytest.mark.parametrize("M", MS)
@pytest.mark.parametrize("algoritmo", ["smj", "hash"])
@pytest.mark.parametrize("caso", CASOS_SKEW, ids=lambda c: c.id)
def test_skew_nao_quebra(base_skew, caso, algoritmo, M):
    r, s = base_skew.heap(caso.r), base_skew.heap(caso.s)
    f = join_smj.sort_merge_join if algoritmo == "smj" else join_hash.hash_join
    _conferir_juncao(base_skew, caso, lambda: f(base_skew.ctx, r, s, caso.cond, M=M))


def test_skew_bnl_m3(base_skew):
    caso = CASOS_SKEW[1]
    r, s = base_skew.heap(caso.r), base_skew.heap(caso.s)
    _conferir_juncao(base_skew, caso, lambda: join_bnl.block_nested_loop(base_skew.ctx, r, s,
                                                                         caso.cond, M=3))
