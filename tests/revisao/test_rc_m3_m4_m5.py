"""E15 — revisão cruzada de M3 (B+), M4 (hash) e M5/M5J (seleção, sort, junções), checklist 7.1.

Feita pelo P1 no lugar dos revisores designados (P2→M3, P3→M4, P4→M5/M5J), a pedido do grupo.
Teste normal = item verificado. Nenhum defeito novo nos itens do checklist; os defeitos de eficiência
do M5J (SMJ) e do M8 apontados pela integração foram corrigidos na E15 (ver ia_log/code_review/).
Registro: `ia_log/code_review/M3.md`, `M4.md`, `M5.md`, `M5J.md` › "Checklist 7.1 — [RC por P1]".
"""
import ast
import random
from pathlib import Path

import pytest

from src.access.bplus import BPlusTree
from src.access.contracts import Campo, Esquema
from src.access.context import criar_contexto
from src.access.hash_index import HashIndex
from src.access.hashfile import HashFile
from src.access.heap import HeapFile
from src.common.config import load_config
from src.common.erros import ChaveDuplicadaError
from src.common.tipos import CondJuncao
from src.executor import join_bnl, join_hash, join_smj
from src.executor.sort import external_sort

RAIZ = Path(__file__).resolve().parents[2]
T = Esquema("T", [Campo("k", "int"), Campo("v", "int"), Campo("pad", "char(40)")], ("k",))
S = Esquema("S", [Campo("j", "int"), Campo("w", "int")], ("j",))


def _ctx(tmp_path, **ov):
    return criar_contexto(load_config(overrides=ov), tmp_path / "ctx")


@pytest.fixture
def ctx(tmp_path):
    c = _ctx(tmp_path)
    yield c
    c.bm.assert_no_pins()
    c.close()


# ===================================================== geral (item 8): sem pop(0)/insert(0, …) em src/
def test_item8_sem_operacoes_O_n_na_cabeca_de_listas():
    achados = []
    for arq in (RAIZ / "src").rglob("*.py"):
        for n in ast.walk(ast.parse(arq.read_text(encoding="utf-8"))):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.args):
                continue
            na_cabeca = isinstance(n.args[0], ast.Constant) and n.args[0].value == 0
            if na_cabeca and ((n.func.attr == "pop" and len(n.args) == 1)
                              or (n.func.attr == "insert" and len(n.args) == 2)):
                achados.append(f"{arq.relative_to(RAIZ)}:{n.lineno}")
    assert not achados, achados


def test_item_src_nao_importa_tests():
    """Código de produção não pode depender de `tests/` (achado no join_smj, corrigido na E15)."""
    for arq in (RAIZ / "src").rglob("*.py"):
        for n in ast.walk(ast.parse(arq.read_text(encoding="utf-8"))):
            if isinstance(n, ast.ImportFrom) and n.module and n.module.split(".")[0] == "tests":
                pytest.fail(f"{arq.relative_to(RAIZ)} importa {n.module}")


# ===================================================== M3 — item 4 (B+)
def test_m3_item4_invariantes_sob_insercoes_e_remocoes(tmp_path):
    """Bloco de 512 B força muitos splits: altura cresce (split propaga até a raiz), as folhas ficam
    encadeadas em ordem e a ocupação mínima vale após cada lote; remoções encolhem a árvore."""
    c = _ctx(tmp_path, **{"disco.block_size": 512})
    try:
        b = BPlusTree(c.bm, "b", T, "k")
        b.open()
        chaves = list(range(600))
        random.Random(7).shuffle(chaves)
        for i, k in enumerate(chaves):
            b.insert({"k": k, "v": k, "pad": "x"})
            if i % 50 == 0:
                b.check_invariants()
        b.check_invariants()
        alta = b.altura()
        assert alta >= 3
        assert [r["k"] for _, r in b.scan()] == list(range(600))   # encadeamento das folhas
        for i, k in enumerate(chaves[:560]):
            b.delete(b.find("k", k))
            if i % 40 == 0:
                b.check_invariants()
        b.check_invariants()
        assert b.altura() < alta and b.num_registros() == 40
        assert [r["k"] for _, r in b.scan()] == sorted(chaves[560:])
        b.close()
    finally:
        c.close()


def test_m3_item4_nao_unique_com_duplicatas_em_varias_folhas(tmp_path):
    c = _ctx(tmp_path, **{"disco.block_size": 512})
    try:
        b = BPlusTree(c.bm, "b", T, "v", unique=False)
        b.open()
        for k in range(300):
            b.insert({"k": k, "v": k % 3, "pad": "x"})
        b.check_invariants()
        assert sorted(r["k"] for _, r in b.find_all("v", "=", 1)) == list(range(1, 300, 3))
        assert [r["v"] for _, r in b.find_ordered("v", 1, 1)] == [1] * 100
        b.close()
    finally:
        c.close()


def test_m3_item2_duplicata_e_iterador_abandonado_sem_pin(ctx):
    b = BPlusTree(ctx.bm, "b", T, "k")
    b.open()
    for k in range(50):
        b.insert({"k": k, "v": k, "pad": ""})
    with pytest.raises(ChaveDuplicadaError):
        b.insert({"k": 7, "v": 0, "pad": ""})
    ctx.bm.assert_no_pins()
    it = b.find_ordered("k", 10, 40)
    next(it)
    ctx.bm.assert_no_pins()
    b.close()


def test_m3_m5_item3_igualdade_na_b_mais_le_so_o_caminho(ctx):
    """A2/A3 (14.3/15.2): busca por igualdade desce a árvore (altura + folha), sem varredura."""
    b = BPlusTree(ctx.bm, "b", T, "k")
    b.open()
    for k in range(3000):
        b.insert({"k": k, "v": k, "pad": "x"})
    ctx.drop_all()
    ctx.reset_stats()
    assert b.read(b.find("k", 1234))["v"] == 1234
    assert ctx.buffer_stats()["reads"] <= b.altura() + 1
    b.close()


# ===================================================== M4 — item 5 (overflow)
def test_m4_item5_busca_e_remocao_percorrem_overflow(tmp_path):
    """Função degenerada (tudo no bucket 0): cadeia longa; busca/remoção acham registros no fim e
    no meio da cadeia, e bloco de overflow vazio sai da cadeia."""
    c = _ctx(tmp_path, **{"hash.funcao": "degenerada"})
    try:
        h = HashFile(c.bm, "h", T, "k", unique=True, n_buckets=4)
        h.open()
        rids = {k: h.insert({"k": k, "v": k, "pad": "x" * 30}) for k in range(400)}
        assert h.num_blocks() >= 4 + 5                                # ≥ 5 blocos de overflow
        assert h.read(h.find("k", 399))["k"] == 399                 # fim da cadeia
        with pytest.raises(ChaveDuplicadaError):                     # UNIQUE confere a cadeia toda
            h.insert({"k": 398, "v": 0, "pad": ""})
        meio = [k for k in range(400) if rids[k].bloco == rids[200].bloco]
        blocos_antes = h.num_blocks()
        for k in meio:
            h.delete(h.find("k", k))
        assert h.find("k", 200) is None and h.num_blocks() == blocos_antes - 1
        assert h.num_registros() == 400 - len(meio)
        assert h.read(h.find("k", 399))["k"] == 399
        h.close()

        nu = HashFile(c.bm, "nu", T, "v", unique=False, n_buckets=4)
        nu.open()
        for k in range(300):
            nu.insert({"k": k, "v": k % 2, "pad": "x" * 30})
        assert len(list(nu.find_all("v", "=", 1))) == 150             # NOT UNIQUE: cadeia inteira
        nu.close()
    finally:
        c.close()


def test_m4_item5_indice_hash_remove_no_overflow(tmp_path):
    c = _ctx(tmp_path, **{"hash.funcao": "degenerada"})
    try:
        idx = HashIndex(c.bm, "ix", Campo("k", "int"), n_buckets=2)
        idx.open()
        for k in range(1500):
            idx.insert(k, (k + 1, 0))
        idx.delete(1499, (1500, 0))
        assert list(idx.search_eq(1499)) == [] and list(idx.search_eq(1498)) == [(1499, 0)]
        with pytest.raises(KeyError):
            idx.delete(1499, (1500, 0))
        idx.close()
    finally:
        c.close()


# ===================================================== M5/M5J — item 6 (memória das junções)
def _heap(ctx, nome, esq, regs):
    h = HeapFile(ctx.bm, nome, esq)
    h.open()
    for r in regs:
        h.insert(r)
    return h


def _esperado(rs, ss):
    return sorted((r["k"], s["j"]) for r in rs for s in ss if r["v"] == s["w"])


@pytest.mark.parametrize("alg", ["bnl", "smj", "hash"])
def test_m5_item6_juncoes_com_M_minimo_e_grupo_grande(ctx, alg):
    """M=3 e um grupo de chave (v=w=0) com 400×300 pares, bem maior que M páginas: o resultado bate
    com o produto ingênuo e nenhuma página fica pinada (SMJ usa o fallback por lotes de r)."""
    rs = [{"k": i, "v": 0 if i < 400 else i, "pad": "x"} for i in range(600)]
    ss = [{"j": i, "w": 0 if i < 300 else i} for i in range(500)]
    r, s = _heap(ctx, "r", T, rs), _heap(ctx, "s", S, ss)
    f = {"bnl": join_bnl.block_nested_loop, "smj": join_smj.sort_merge_join,
         "hash": join_hash.hash_join}[alg]
    it, _ = f(ctx, r, s, CondJuncao("v", "w"), M=3)
    got = sorted((t["T.k"], t["S.j"]) for t in it)
    assert got == _esperado(rs, ss)
    ctx.bm.assert_no_pins()
    r.close()
    s.close()


def test_m5_item6_sort_com_M_3(ctx):
    regs = [{"k": i, "v": (i * 7919) % 1000, "pad": "x"} for i in range(2000)]
    h = _heap(ctx, "h", T, regs)
    temp, met = external_sort(ctx, h, T, "v", M=3)
    vs = [r["v"] for r in temp.scan()]
    assert vs == sorted(r["v"] for r in regs)
    temp.delete()
    ctx.bm.assert_no_pins()
    h.close()
