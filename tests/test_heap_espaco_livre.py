"""Regressão: inserção no heap usa o mapa de espaço livre (Silberschatz 13.2/13.3).

Defeito encontrado na E17 (M12): `HeapFile._append` fazia pin em todos os blocos a cada insert
(carga O(n·b)), o que inviabilizava os perfis `medio`/`completo`. Correção autorizada pelo usuário.
"""
from __future__ import annotations

import pytest

from src.access.heap import HeapFile
from src.access.esquemas import ESQUEMAS
from tests.fakes.gerador import registros_fake


@pytest.fixture
def heap(ctx):
    t = HeapFile(ctx.bm, "Aluno_heap_livre", ESQUEMAS["Aluno"])
    t.open()
    yield t
    t.close()


def _encher(heap, n):
    rids = [heap.insert(r) for r in registros_fake(ESQUEMAS["Aluno"], n)]
    assert heap.num_blocks() > 3
    return rids


def test_insert_nao_le_blocos_cheios(heap):
    _encher(heap, 400)
    novo = list(registros_fake(ESQUEMAS["Aluno"], 401))[-1]
    heap.bm.reset_stats()
    heap.insert(novo)
    # Só o último bloco (ou um bloco novo) é tocado — antes eram todos os blocos.
    assert heap.bm.stats()["requests"] <= 3
    assert heap.num_registros() == 401


def test_espaco_de_delete_continua_reaproveitado(heap):
    rids = _encher(heap, 400)
    primeiro = rids[0]
    rec = heap.read(primeiro)
    blocos = heap.num_blocks()
    heap.delete(primeiro)
    heap.insert(rec)  # mesmo tamanho: tem que caber no buraco do bloco 0
    assert heap.num_blocks() == blocos
    assert any(rid.bloco == primeiro.bloco and r == rec for rid, r in heap.scan())


def test_reabrir_preserva_reaproveitamento(heap):
    rids = _encher(heap, 400)
    rec = heap.read(rids[5])
    heap.delete(rids[5])
    heap.close()
    heap.open()
    blocos = heap.num_blocks()
    heap.insert(rec)
    assert heap.num_blocks() == blocos
    assert heap.num_registros() == 400


def test_page_get_e_o1_e_valida_offset():
    """`SlottedPage.get` lê só o slot pedido (antes copiava a página inteira a cada chamada)
    e continua rejeitando offsets fora do bloco."""
    import struct

    from src.access.page import SlottedPage
    from src.common.erros import CorruptedPageError
    buf = bytearray(4096)
    SlottedPage.format(buf)
    slots = [SlottedPage.insert(buf, bytes([i]) * 10) for i in range(50)]
    assert all(SlottedPage.get(buf, s) == bytes([i]) * 10 for i, s in enumerate(slots))
    assert SlottedPage.get(buf, 50) is None and SlottedPage.get(buf, -1) is None
    SlottedPage.delete(buf, slots[3])
    assert SlottedPage.get(buf, slots[3]) is None
    struct.pack_into("<2H", buf, 8 + 4 * 5, 4090, 50)   # slot 5 passa do fim do bloco
    with pytest.raises(CorruptedPageError):
        SlottedPage.get(buf, 5)
