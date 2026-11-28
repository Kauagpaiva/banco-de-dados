"""E15 — [RC por P5] revisão do M1 (FileManager + BufferManager + políticas), checklist 7.1.

Teste normal = item verificado (o teste comprova que o defeito não existe).
`xfail(strict=True)` = defeito reproduzido; a correção é do dono (P1). Quando corrigido, o
xfail vira XPASS e a suíte falha — sinal para remover o marcador.
Registro dos achados: `ia_log/code_review/M1.md` › "Checklist 7.1 — [RC por P5]".
"""
import ast
from pathlib import Path

import pytest

from src.common.config import load_config
from src.common.erros import BufferFullError, StorageError
from src.storage.buffer_manager import BufferManager
from src.storage.file_manager import FileManager

RAIZ = Path(__file__).resolve().parents[2]
DADOS = 3
TRABALHO = 4


def _cfg(**extra):
    ov = {"buffer.areas.dados": DADOS, "buffer.areas.trabalho": TRABALHO,
          "buffer.total_pages": 8 + 64 + DADOS + TRABALHO}
    ov.update(extra)
    return load_config(overrides=ov)


@pytest.fixture
def novo_bm(tmp_path, _buffers_sem_pins):
    criados = []

    def fabrica(c):
        b = BufferManager(c, FileManager(c, tmp_path / f"rc{len(criados)}"))
        criados.append(b)
        _buffers_sem_pins.append(b)
        return b
    yield fabrica
    for b in criados:
        b.fm.close_all()


@pytest.fixture
def bm(novo_bm):
    return novo_bm(_cfg())


def _arquivo(bm, n, nome="t"):
    fid = bm.create(nome, "heap")
    bnos = []
    for _ in range(n):
        with bm.fresh_page(fid) as fr:
            fr.data[0:4] = fr.bno.to_bytes(4, "little")
            bnos.append(fr.bno)
    bm.drop_all()
    bm.reset_stats()
    return fid, bnos


# ===================================================== 1. acesso a blocos fora do BufferManager
_IO_BLOCO = {"read_block", "write_block", "allocate_block", "free_block"}


def test_item1_so_o_buffer_manager_chama_io_de_blocos():
    """Análise de AST de `src/`: chamadas `.read_block/.write_block/.allocate_block/.free_block`
    e `FileManager(...)` só podem aparecer no BufferManager (e na fábrica, para construir o FM)."""
    permitidos_io = {"src/storage/buffer_manager.py", "src/storage/file_manager.py"}
    permitidos_fm = {"src/storage/factory.py"}
    violacoes = []
    for arq in sorted((RAIZ / "src").rglob("*.py")):
        rel = arq.relative_to(RAIZ).as_posix()
        for no in ast.walk(ast.parse(arq.read_text(encoding="utf-8"))):
            if not isinstance(no, ast.Call):
                continue
            f = no.func
            if isinstance(f, ast.Attribute) and f.attr in _IO_BLOCO and rel not in permitidos_io:
                violacoes.append(f"{rel}:{no.lineno} .{f.attr}()")
            if isinstance(f, ast.Name) and f.id == "FileManager" and rel not in permitidos_fm:
                violacoes.append(f"{rel}:{no.lineno} FileManager()")
    assert not violacoes, violacoes


def test_item1_pin_e_a_unica_leitura_do_pool(bm):
    """Toda leitura física passa por um miss do BM (sem prefetch: reads == misses)."""
    fid, bnos = _arquivo(bm, 8)
    for b in bnos + bnos[::-1]:
        with bm.page(fid, b):
            pass
    st = bm.stats()
    assert st["reads"] == st["misses"] > 0


# ===================================================== 2. pin sem unpin / alterada sem dirty
def test_item2_unpin_extra_e_unpin_de_frame_expulso_falham(bm):
    fid, (b1, *_resto) = _arquivo(bm, 5)
    fr = bm.pin(fid, b1)
    bm.unpin(fr)
    with pytest.raises(StorageError):
        bm.unpin(fr)                       # unpin sem pin
    fr = bm.pin(fid, b1)
    bm.unpin(fr)
    for b in _resto:                       # expulsa b1 (área de 3 quadros)
        with bm.page(fid, b):
            pass
    fr.pin_count = 1                       # simula uso de referência velha
    with pytest.raises(StorageError):
        bm.unpin(fr)                       # frame não está mais no pool
    fr.pin_count = 0


def test_item2_dirty_e_o_que_decide_a_gravacao(bm):
    """Página alterada **com** dirty persiste; alterada **sem** dirty não é gravada (0 escritas):
    o BM não grava nada que não foi marcado — a responsabilidade do dirty é de quem altera."""
    fid, (b1, b2) = _arquivo(bm, 2)
    with bm.page(fid, b1, dirty=True) as fr:
        fr.data[10] = 0xAB
    with bm.page(fid, b2) as fr:
        fr.mark_dirty()
        fr.data[10] = 0xCD
    bm.drop_all()
    assert bm.stats()["writes"] == 2
    bm.reset_stats()
    with bm.page(fid, b1) as fr:
        fr.data[11] = 0xEE                 # alterada sem dirty
    bm.drop_all()
    assert bm.stats()["writes"] == 0
    with bm.page(fid, b1) as fr:
        assert fr.data[10] == 0xAB and fr.data[11] == 0
    with bm.page(fid, b2) as fr:
        assert fr.data[10] == 0xCD


def test_item2_free_page_pinada_e_close_com_pin_falham(bm):
    fid, (b1, _) = _arquivo(bm, 2)
    fr = bm.pin(fid, b1)
    with pytest.raises(StorageError):
        bm.free_page(fid, b1)
    with pytest.raises(StorageError):
        bm.close(fid)
    with pytest.raises(StorageError):
        bm.delete("t")
    bm.unpin(fr)


# ===================================================== 6. memória de trabalho limitada (parte do M1)
def test_item6_area_trabalho_limita_paginas_pinadas(bm):
    """O limite de M páginas das junções/ordenação se apoia na capacidade da área `trabalho`:
    pinar mais páginas que a área comporta gera BufferFullError (não cresce silenciosamente)."""
    fid = bm.create("rascunho", "temp")
    frames = [bm.new_page(fid, "trabalho") for _ in range(TRABALHO)]
    with pytest.raises(BufferFullError):
        bm.new_page(fid, "trabalho")
    assert bm.num_blocks(fid) == TRABALHO           # nenhum bloco órfão alocado
    for fr in frames:
        bm.unpin(fr, dirty=True)


# ===================================================== 7. offsets/tamanhos fora do bloco
def test_item7_acesso_a_bloco_livre_e_double_free(bm):
    fid, (b1, b2, _) = _arquivo(bm, 3)
    bm.free_page(fid, b2)
    for oper in (lambda: bm.fm.read_block(fid, b2),
                 lambda: bm.fm.write_block(fid, b2, b"x"),
                 lambda: bm.fm.free_block(fid, b2),
                 lambda: bm.pin(fid, b2)):
        with pytest.raises(StorageError):
            oper()
    for bno in (0, -1, 10**6, 99):
        with pytest.raises(StorageError):
            bm.fm.read_block(fid, bno)
    with pytest.raises(StorageError):
        bm.fm.write_block(fid, b1, bytes(bm.block_size + 1))


# ===================================================== 8. eficiência / vazamentos
class _ListaEspia(list):
    """Lista que conta operações na **cabeça** (pop(0)/insert(0, x) com a lista não vazia):
    O(n) em `list` do Python — o checklist 7.1 cita `list.pop(0)` explicitamente."""

    def __init__(self, *a):
        super().__init__(*a)
        self.ops_cabeca = 0

    def pop(self, i=-1):
        if i == 0 and len(self) > 1:
            self.ops_cabeca += 1
        return super().pop(i)

    def insert(self, i, x):
        if i == 0 and len(self) > 0:
            self.ops_cabeca += 1
        return super().insert(i, x)


@pytest.mark.xfail(strict=True, reason="M1: lista livre em memória usa insert(0)/pop(0) — O(n) por "
                                       "free/allocate (file_manager.py:285,304); ver ia_log/code_review/M1.md [RC por P5]")
def test_item8_lista_livre_sem_operacoes_O_n_na_cabeca(bm):
    """N frees seguidos de N reusos: com pilha no fim da lista seriam O(1) cada; com
    insert(0)/pop(0) cada um move a lista inteira → O(N²) num delete/insert em massa."""
    n = 50
    fid, bnos = _arquivo(bm, n)
    a = bm.fm._abertos[fid]
    a.livres = _ListaEspia(a.livres)
    for b in bnos:
        bm.free_page(fid, b)
    for _ in bnos:
        with bm.fresh_page(fid):
            pass
    assert a.livres.ops_cabeca == 0


@pytest.mark.xfail(strict=True, reason="M1: prefetch expulsa páginas que ele mesmo acabou de ler "
                                       "(buffer_manager.py:93-100); ver ia_log/code_review/M1.md [RC por P5]")
@pytest.mark.parametrize("politica", ["LRU", "MRU", "FIFO", "CLOCK"])
def test_item8_prefetch_nao_rele_o_que_ja_leu(novo_bm, politica):
    """Varredura sequencial de 6 blocos com prefetch=3 numa área de 3 quadros: cada bloco
    deveria ser lido 1 vez. O prefetch não deveria escolher como vítima uma página trazida pelo
    próprio prefetch e ainda não usada (deveria parar, como já faz quando não há vítima)."""
    bm = novo_bm(_cfg(**{"buffer.prefetch": DADOS}))
    bm.set_policy("dados", politica)
    fid, bnos = _arquivo(bm, 2 * DADOS)
    for b in bnos:
        with bm.page(fid, b):
            pass
    assert bm.stats()["reads"] == len(bnos)


def test_item8_prefetch_desligado_por_padrao():
    """O defeito acima não afeta os experimentos: `config/base.yaml` tem prefetch 0."""
    assert load_config().prefetch == 0


def test_item8_close_all_fecha_todos_os_handles(tmp_path):
    """Sem vazamento de handles do SO: após `close_all` os .dat podem ser apagados (no Windows,
    um handle aberto impede o unlink)."""
    c = _cfg()
    b = BufferManager(c, FileManager(c, tmp_path / "h"))
    for nome in ("a", "b", "c"):
        fid = b.create(nome, "heap")
        with b.fresh_page(fid):
            pass
    b.close_all()
    assert not b.fm._abertos
    for arq in (tmp_path / "h").glob("*.dat"):
        arq.unlink()
    assert not list((tmp_path / "h").glob("*.dat"))


def test_item8_uma_copia_por_transferencia(bm, monkeypatch):
    """Sem cópias de bloco desnecessárias: o `bytes(...)` do BM é a única cópia na escrita
    (`write_block` não recopia um `bytes` de tamanho exato)."""
    fid, (b1,) = _arquivo(bm, 1)
    vistos = []
    original = bm.fm._gravar_fisico
    monkeypatch.setattr(bm.fm, "_gravar_fisico",
                        lambda a, f, bno, dados: (vistos.append(dados), original(a, f, bno, dados)))
    with bm.page(fid, b1, dirty=True) as fr:
        fr.data[0] = 1
        esperado = fr.data
    copias = []
    original_bytes_write = bm.fm.write_block

    def espiao(f, bno, data):
        copias.append(data)
        return original_bytes_write(f, bno, data)
    monkeypatch.setattr(bm.fm, "write_block", espiao)
    bm.flush(fid, b1)
    assert len(vistos) == 1 and vistos[0] is copias[0]   # nenhuma cópia extra no FM
    assert vistos[0] == bytes(esperado)
