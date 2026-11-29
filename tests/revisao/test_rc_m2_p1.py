"""E15 — [RC por P1] revisão do M2 (registro, slotted page, catálogo, Heap, TempFile, contexto),
checklist 7.1 do enunciado.

Teste normal = item verificado (o teste comprova que o defeito não existe).
`xfail(strict=True)` = defeito reproduzido; a correção é do dono (P2), commit `fix(E15)`.
Ao corrigir, o xfail vira XPASS e a suíte falha → remover o marcador.
Registro dos achados: `ia_log/code_review/M2.md` › "Checklist 7.1 — [RC por P1]".
"""
import ast
import struct
from pathlib import Path

import pytest

import src.access.page as page_mod
from src.access.contracts import Campo, Esquema
from src.access.context import criar_contexto
from src.access.heap import HeapFile
from src.access.page import SlottedPage
from src.access.record import RecordCodec
from src.common.config import load_config
from src.common.erros import CorruptedPageError, RecordError

RAIZ = Path(__file__).resolve().parents[2]
ARQUIVOS_M2 = ["record.py", "page.py", "catalog.py", "heap.py", "tempfile.py", "context.py"]

# registro "gordo": ~9 por bloco de 4 KB, 1 por bloco de 512 B
GORDO = Esquema("Gordo", [Campo("id", "int"), Campo("pad", "char(400)")], ("id",))
FINO = Esquema("Fino", [Campo("id", "int"), Campo("nome", "varchar(20)", nulo=True),
                        Campo("tags", "list[varchar(8)]", nulo=True)], ("id",))


@pytest.fixture
def ctx_real(tmp_path):
    """Contexto real (FileManager + BufferManager + Catalog próprios)."""
    c = criar_contexto(load_config(), tmp_path / "ctx")
    yield c
    c.bm.assert_no_pins()
    c.close()


def _heap(ctx, nome="h", esquema=GORDO):
    h = HeapFile(ctx.bm, nome, esquema)
    h.open()
    return h


def _encher(h, n_blocos):
    i = 0
    while h.num_blocks() < n_blocos:
        h.insert({"id": i, "pad": "x"})
        i += 1
    return i


# ===================================================== 1. acesso a blocos fora do BufferManager
def test_item1_m2_nao_toca_o_file_manager():
    """Nenhum arquivo do M2 chama I/O de bloco nem instancia o FileManager (o contexto usa
    `storage.factory`); tudo passa por `bm.page/fresh_page/new_page/free_page`."""
    proibidos = {"read_block", "write_block", "allocate_block", "free_block", "FileManager"}
    for arq in ARQUIVOS_M2:
        arvore = ast.parse((RAIZ / "src" / "access" / arq).read_text(encoding="utf-8"))
        usados = {n.attr for n in ast.walk(arvore) if isinstance(n, ast.Attribute)}
        usados |= {n.id for n in ast.walk(arvore) if isinstance(n, ast.Name)}
        usados |= {a.name for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom) for a in n.names}
        assert not usados & proibidos, f"{arq} usa {usados & proibidos}"


# ===================================================== 2. pin sem unpin / alteração sem dirty
def test_item2_iteradores_e_erros_nao_deixam_pin(ctx_real):
    h = _heap(ctx_real, esquema=FINO)
    rids = [h.insert({"id": i, "nome": f"n{i}", "tags": ["a"]}) for i in range(50)]
    g = h.scan()
    next(g)                                   # gerador suspenso: página já solta
    ctx_real.bm.assert_no_pins()
    b = h.scan_blocos()
    next(b)
    ctx_real.bm.assert_no_pins()
    assert h.find("id", 7) is not None        # cursor abandonado
    ctx_real.bm.assert_no_pins()
    h.delete(rids[3])
    for oper in (lambda: h.read(rids[3]), lambda: h.delete(rids[3]),
                 lambda: h.update(rids[3], {"id": 3, "nome": None, "tags": None})):
        with pytest.raises(KeyError):
            oper()
        ctx_real.bm.assert_no_pins()
    t = ctx_real.temp_file(FINO)
    t.append({"id": 1, "nome": None, "tags": None})
    s = t.scan()
    next(s)
    ctx_real.bm.assert_no_pins()
    h.close()


def test_item2_alteracoes_chegam_ao_disco(ctx_real):
    """insert/update/delete marcam dirty: após cold start (drop_all) o disco reflete tudo."""
    h = _heap(ctx_real, esquema=FINO)
    r1 = h.insert({"id": 1, "nome": "a", "tags": None})
    r2 = h.insert({"id": 2, "nome": "b", "tags": None})
    r1 = h.update(r1, {"id": 1, "nome": "alterado", "tags": ["x", "y"]})
    h.delete(r2)
    ctx_real.drop_all()
    assert h.read(r1) == {"id": 1, "nome": "alterado", "tags": ["x", "y"]}
    with pytest.raises(KeyError):
        h.read(r2)
    h.close()


# ===================================================== 3/4/5. não se aplicam ao M2
# Busca binária (3) é do M5 (A2/A3) e B+ (4) do M3; hash (5) do M4. O Heap não tem ordem:
def test_item3_heap_nao_finge_ordem(ctx_real):
    from src.common.erros import OperacaoNaoSuportada
    h = _heap(ctx_real, esquema=FINO)
    with pytest.raises(OperacaoNaoSuportada):
        h.find_ordered("id", 1, 5)
    h.close()


# ===================================================== 6. memória: no máx. 1 página materializada
def test_item6_scan_blocos_materializa_uma_pagina(ctx_real):
    """scan_blocos/records_in_block devolvem no máximo o conteúdo de 1 bloco por vez."""
    h = _heap(ctx_real)
    _encher(h, 3)
    por_bloco = SlottedPage.capacidade_max(ctx_real.bm.block_size) // RecordCodec(GORDO).max_size
    assert all(len(lote) <= por_bloco for lote in h.scan_blocos())
    h.close()


# ===================================================== 7. offsets/tamanhos fora do bloco
def test_item7_slot_corrompido_detectado():
    buf = bytearray(4096)
    SlottedPage.format(buf)
    SlottedPage.insert(buf, b"abcdef")
    struct.pack_into("<2H", buf, page_mod._HEADER_SIZE, 4090, 100)      # passa do fim do bloco
    with pytest.raises(CorruptedPageError):
        SlottedPage.get(buf, 0)
    SlottedPage.format(buf)
    struct.pack_into("<4H", buf, 0, 5000, 4096, 0, page_mod._MAGIC)    # diretório > bloco
    with pytest.raises(CorruptedPageError):
        SlottedPage.count(buf)


def test_item7_descritor_de_campo_variavel_validado():
    c = RecordCodec(FINO)
    bruto = bytearray(c.encode({"id": 1, "nome": "abc", "tags": ["t"]}))
    struct.pack_into("<II", bruto, 1 + 4, 60000, 3)                    # offset do varchar
    with pytest.raises(RecordError):
        c.decode(bytes(bruto))


@pytest.mark.xfail(strict=True, reason="M2: HeapFile.close grava a lista de TODOS os blocos em JSON no "
                                       "cabeçalho (bloco 0) — estoura com ~1000 blocos de 4 KB; ver "
                                       "ia_log/code_review/M2.md [RC por P1]")
def test_item7_heap_grande_fecha_e_reabre(tmp_path):
    """Com bloco de 512 B (1 registro GORDO por bloco), 200 blocos já não cabem no cabeçalho;
    no perfil base o mesmo acontece com ~1000 blocos (Aluno/Inscricao no perfil completo)."""
    c = criar_contexto(load_config(overrides={"disco.block_size": 512}), tmp_path / "ctx")
    try:
        h = _heap(c)
        n = _encher(h, 200)
        h.close()
        h = _heap(c)
        assert h.num_blocks() == 200 and h.num_registros() == n
        h.close()
    finally:
        c.close()


# ===================================================== 8. eficiência / vazamentos
@pytest.mark.xfail(strict=True, reason="M2: HeapFile._append pina TODOS os blocos a cada insert (ignora "
                                       "_espaco_livre) — carga O(n·b); ver ia_log/code_review/M2.md [RC por P1]")
def test_item8_insert_no_heap_nao_varre_o_arquivo(ctx_real):
    """Silberschatz 13.3.1: insere no último bloco/num bloco com espaço (mapa de espaço livre).
    Com 30 blocos cheios, 1 insert deveria custar ≤ 2 requests — hoje custa ~30."""
    h = _heap(ctx_real)
    _encher(h, 30)
    ctx_real.reset_stats()
    h.insert({"id": -1, "pad": "x"})
    assert ctx_real.buffer_stats()["requests"] <= 2
    h.close()


class _SlotEspiao:
    """Substitui `page._SLOT` contando leituras de entradas do diretório de slots."""

    def __init__(self, real):
        self.real, self.size, self.leituras = real, real.size, 0

    def unpack_from(self, *a):
        self.leituras += 1
        return self.real.unpack_from(*a)

    def pack_into(self, *a):
        return self.real.pack_into(*a)


@pytest.mark.xfail(strict=True, reason="M2: toda operação da SlottedPage decodifica e copia a página inteira "
                                       "(_ler_slots) — get O(n), scan da página O(n²); ver "
                                       "ia_log/code_review/M2.md [RC por P1]")
def test_item8_get_de_um_slot_nao_le_a_pagina_inteira(monkeypatch):
    buf = bytearray(4096)
    SlottedPage.format(buf)
    for i in range(100):
        SlottedPage.insert(buf, b"r%08d" % i)
    espiao = _SlotEspiao(page_mod._SLOT)
    monkeypatch.setattr(page_mod, "_SLOT", espiao)
    assert SlottedPage.get(buf, 50) == b"r%08d" % 50
    assert espiao.leituras <= 2               # hoje: 2 × nº de slots = 200


@pytest.mark.xfail(strict=True, reason="M2: ArquivoTemporario.close() chama bm.flush_all() e grava páginas "
                                       "dirty de OUTROS arquivos; ver ia_log/code_review/M2.md [RC por P1]")
def test_item8_close_do_temporario_nao_grava_outros_arquivos(ctx_real):
    h = _heap(ctx_real, esquema=FINO)
    h.insert({"id": 1, "nome": "a", "tags": None})   # página dirty do heap, ainda no pool
    t = ctx_real.temp_file(FINO)
    t.append({"id": 2, "nome": "b", "tags": None})
    ctx_real.reset_stats()
    t.close()
    assert ctx_real.bm.fm.io_stats(h.fid)["writes"] == 0
    h.close()


def test_item8_temporarios_apagados_no_close_do_contexto(tmp_path):
    c = criar_contexto(load_config(), tmp_path / "ctx")
    t1 = c.temp_file(FINO)
    t1.append({"id": 1, "nome": None, "tags": None})
    t2 = c.temp_file(FINO, prefixo="run")
    t2.append({"id": 2, "nome": None, "tags": None})
    t2.delete()
    nomes = (t1.nome, t2.nome)
    c.close()
    assert not any((tmp_path / "ctx" / n).exists() for n in nomes)
    assert c.bm.fm._abertos == {}             # nenhum handle do SO ficou aberto


def test_item8_paginas_de_rascunho_sem_io(ctx_real):
    """pin_work_page/unpin_work_page não geram transferências (após M1/E15-3,4)."""
    ctx_real.reset_stats()
    for _ in range(10):
        frs = [ctx_real.pin_work_page() for _ in range(4)]
        for fr in frs:
            ctx_real.unpin_work_page(fr)
    assert ctx_real.buffer_stats()["transferencias"] == 0
