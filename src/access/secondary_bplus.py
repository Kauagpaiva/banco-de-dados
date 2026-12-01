"""Índice B+ secundário com listas de referências persistentes (E08, SKS 14.3.5/14.4.2).

A B+ UNIQUE do M3 guarda uma única entrada (chave, cabeça) por valor. Cada cabeça
aponta para uma cadeia de páginas de referências. Todas as páginas, inclusive as
folhas da árvore interna, usam a área indice. Não há mapa de referências em RAM.
"""
from __future__ import annotations

import datetime as dt
import math
import struct
from dataclasses import dataclass
from typing import Any, Iterator

from src.access.bplus import BPlusTree
from src.access.contracts import Campo, Esquema, SecondaryIndex
from src.common.erros import ChaveDuplicadaError, CorruptedPageError, RecordError
from src.common.tipos import RID
from src.storage.contracts import BufferManagerAPI

# Página: próximo bloco (0 = fim), quantidade, depois entradas com tamanho u16.
_CAB = struct.Struct('<II')
_LEN = struct.Struct('<H')
_RID = struct.Struct('<II')
_INT = struct.Struct('<q')
_FLOAT = struct.Struct('<d')
_DATE = struct.Struct('<i')


@dataclass(frozen=True, order=True)
class RefPrimaria:
    """Identidade lógica de uma tupla em B+ NOT UNIQUE (proposta de extensão local)."""
    valor: Any
    pk: tuple


class _AreaIndice:
    """Adaptador local: não altera M3 nem os contadores do BufferManager."""
    def __init__(self, bm):
        self._bm = bm

    def __getattr__(self, nome):
        return getattr(self._bm, nome)

    def page(self, fid, bno, area='indice', dirty=False, toss=False):
        return self._bm.page(fid, bno, 'indice', dirty=dirty, toss=toss)

    def fresh_page(self, fid, area='indice'):
        return self._bm.fresh_page(fid, 'indice')

    def pin(self, fid, bno, area='indice'):
        return self._bm.pin(fid, bno, 'indice')

    def new_page(self, fid, area='indice'):
        return self._bm.new_page(fid, 'indice')


class BPlusIndex(SecondaryIndex):
    def __init__(self, bm: BufferManagerAPI, nome: str, campo: Campo, *, unique: bool = False,
                 clustering: bool = False, refs_por_chave: bool = False,
                 page_impl: type | None = None):
        self.bm, self.nome, self.campo = bm, nome, campo.nome
        self.unique, self.clustering, self.refs_por_chave = unique, clustering, refs_por_chave
        self._campo = campo
        self._refs_nome = nome + '__refs'
        self._esquema = Esquema('entrada_indice', (Campo('chave', campo.tipo),
                                                 Campo('cabeca', 'int')), ('chave',))
        self._arvore = BPlusTree(_AreaIndice(bm), nome, self._esquema, 'chave',
                                unique=True, page_impl=page_impl)
        self._fid = None

    def open(self) -> None:
        existe_arvore = self.bm.exists(self.nome)
        existe_refs = self.bm.exists(self._refs_nome)
        if existe_arvore != existe_refs:
            raise CorruptedPageError('índice incompleto: árvore e arquivo de referências devem coexistir')
        meta = {'campo': self.campo, 'tipo': self._campo.tipo, 'unique': self.unique,
                'clustering': self.clustering, 'refs_por_chave': self.refs_por_chave}
        self._arvore.open()
        try:
            if existe_refs:
                self._fid = self.bm.open(self._refs_nome)
                if self.bm.header(self._fid)['meta'] != meta:
                    raise ValueError('índice aberto com parâmetros incompatíveis')
            else:
                self._fid = self.bm.create(self._refs_nome, 'indice', meta)
        except BaseException:
            if self._fid is not None:
                self.bm.close(self._fid)
                self._fid = None
            self._arvore.close()
            if not existe_arvore:
                self.bm.delete(self.nome)
            raise

    def close(self) -> None:
        if self._fid is not None:
            self.bm.close(self._fid)
            self._fid = None
        self._arvore.close()

    def _enc(self, ref):
        if isinstance(ref, RefPrimaria) and self.refs_por_chave:
            partes = [self._enc(x) for x in (ref.valor, *ref.pk)]
            if any(len(x) > 65535 for x in partes):
                raise RecordError('referência lógica muito longa')
            return b'c' + b''.join(_LEN.pack(len(x)) + x for x in partes)
        try:
            if not self.refs_por_chave:
                if not isinstance(ref, tuple) or len(ref) != 2 or any(type(x) is not int for x in ref):
                    raise RecordError('referência deve ser RID')
                return _RID.pack(*ref)
            if type(ref) is int:
                return b'i' + _INT.pack(ref)
            if type(ref) is float and math.isfinite(ref):
                return b'f' + _FLOAT.pack(ref)
            if type(ref) is dt.date:
                return b'd' + _DATE.pack(ref.toordinal())
            if isinstance(ref, str):
                return b's' + ref.encode('utf-8')
        except (struct.error, OverflowError) as exc:
            raise RecordError(f'referência inválida: {ref!r}') from exc
        raise RecordError(f'referência inválida: {ref!r}')

    def _dec(self, dado):
        try:
            if not self.refs_por_chave:
                return RID(*_RID.unpack(dado))
            tipo, corpo = dado[:1], dado[1:]
            if tipo == b'c':
                partes, pos = [], 0
                while pos < len(corpo):
                    n = _LEN.unpack_from(corpo, pos)[0]
                    pos += _LEN.size
                    if not n or pos + n > len(corpo):
                        raise CorruptedPageError('referência lógica truncada')
                    partes.append(self._dec(corpo[pos:pos+n]))
                    pos += n
                if len(partes) < 2:
                    raise CorruptedPageError('referência lógica sem PK')
                return RefPrimaria(partes[0], tuple(partes[1:]))
            if tipo == b'i':
                return _INT.unpack(corpo)[0]
            if tipo == b'f':
                return _FLOAT.unpack(corpo)[0]
            if tipo == b'd':
                return dt.date.fromordinal(_DATE.unpack(corpo)[0])
            if tipo == b's':
                return corpo.decode('utf-8')
        except (struct.error, ValueError) as exc:
            raise CorruptedPageError('referência inválida') from exc
        raise CorruptedPageError('tipo de referência inválido')

    @staticmethod
    def _uso(itens):
        return _CAB.size + sum(_LEN.size + len(x) for x in itens)

    def _ler(self, bno):
        with self.bm.page(self._fid, bno, 'indice') as fr:
            prox, n = _CAB.unpack_from(fr.data)
            pos, itens = _CAB.size, []
            for _ in range(n):
                if pos + _LEN.size > len(fr.data):
                    raise CorruptedPageError('tamanho de referência fora da página')
                tam = _LEN.unpack_from(fr.data, pos)[0]
                pos += _LEN.size
                if not tam or pos + tam > len(fr.data):
                    raise CorruptedPageError('referência fora da página')
                itens.append(bytes(fr.data[pos:pos + tam]))
                pos += tam
        return prox, itens

    def _fmt(self, buf, prox, itens):
        if self._uso(itens) > len(buf):
            raise RecordError('cadeia de referências excedeu uma página')
        _CAB.pack_into(buf, 0, prox, len(itens))
        pos = _CAB.size
        for item in itens:
            _LEN.pack_into(buf, pos, len(item))
            pos += _LEN.size
            buf[pos:pos + len(item)] = item
            pos += len(item)

    def _gravar(self, bno, prox, itens):
        with self.bm.page(self._fid, bno, 'indice', dirty=True) as fr:
            self._fmt(fr.data, prox, itens)

    def _novo(self, prox, itens):
        with self.bm.fresh_page(self._fid, 'indice') as fr:
            self._fmt(fr.data, prox, itens)
            return fr.bno

    # ---- referência única embutida na folha (E15): cabeca < 0 codifica um RID ----------
    # Chave com 1 só referência não ganha página de referências (antes: 1 bloco por chave →
    # A4/A6 sobre campo quase único liam 2 blocos por registro). Só para refs RID.
    _BITS_SLOT = 11
    _MAX_BLOCO = (1 << (31 - _BITS_SLOT)) - 1

    def _embutivel(self, ref) -> bool:
        return (not self.refs_por_chave and isinstance(ref, tuple) and len(ref) == 2
                and 1 <= ref[0] <= self._MAX_BLOCO and 0 <= ref[1] < (1 << self._BITS_SLOT))

    def _embutir(self, ref) -> int:
        return -((ref[0] << self._BITS_SLOT | ref[1]) + 1)

    def _desembutir(self, cabeca: int) -> RID:
        v = -cabeca - 1
        return RID(v >> self._BITS_SLOT, v & ((1 << self._BITS_SLOT) - 1))

    def _entrada(self, chave):
        rid = self._arvore.find('chave', chave)
        return (rid, self._arvore.read(rid)['cabeca']) if rid is not None else (None, 0)

    def _cadeia(self, cabeca):
        # Limite detecta ciclos sem manter um conjunto de todos os blocos em RAM.
        limite = self.bm.num_blocks(self._fid)
        while cabeca:
            if limite <= 0:
                raise CorruptedPageError('ciclo na cadeia de referências')
            limite -= 1
            prox, itens = self._ler(cabeca)
            if not itens:
                raise CorruptedPageError('página vazia na cadeia de referências')
            yield cabeca, prox, itens
            cabeca = prox

    def insert(self, chave: Any, ref: Any) -> None:
        if chave is None:
            if not self._campo.nulo:
                raise RecordError('chave nula em campo NOT NULL')
            return  # SQL: nulos não participam de buscas por igualdade/faixa.
        self._arvore.codec.encode({'chave': chave, 'cabeca': 1})
        if isinstance(chave, float) and not math.isfinite(chave):
            raise RecordError('chave não finita')
        dado = self._enc(ref)
        if self._uso([dado]) > self.bm.block_size:
            raise RecordError('referência não cabe em um bloco')
        rid, cabeca = self._entrada(chave)
        if rid is None and self._embutivel(ref):
            self._arvore.insert({'chave': chave, 'cabeca': self._embutir(ref)})
            return
        if rid is None:
            bno = self._novo(0, [dado])
            try:
                self._arvore.insert({'chave': chave, 'cabeca': bno})
            except Exception:
                self.bm.free_page(self._fid, bno)
                raise
            return
        if self.unique:
            raise ChaveDuplicadaError(f'{self.campo}={chave!r}')
        if cabeca < 0:                            # 2ª referência: materializa a cadeia
            cabeca = self._novo(0, [self._enc(self._desembutir(cabeca))])
            self._arvore.update(rid, {'chave': chave, 'cabeca': cabeca})
        for bno, prox, itens in self._cadeia(cabeca):
            if not prox or (self.clustering and ref <= self._dec(itens[-1])):
                break
        if self.clustering:
            i = 0
            while i < len(itens) and self._dec(itens[i]) <= ref:
                i += 1
            itens.insert(i, dado)
        else:
            itens.append(dado)
        if self._uso(itens) <= self.bm.block_size:
            self._gravar(bno, prox, itens)
            return
        # Particiona em páginas cabíveis, inclusive referências de tamanho variável.
        # A memória contém somente uma página anterior mais a entrada nova.
        grupos, atual, uso = [], [], _CAB.size
        for item in itens:
            tam = _LEN.size + len(item)
            if atual and uso + tam > self.bm.block_size:
                grupos.append(atual)
                atual, uso = [], _CAB.size
            atual.append(item)
            uso += tam
        grupos.append(atual)
        seguinte = prox
        for grupo in reversed(grupos[1:]):
            seguinte = self._novo(seguinte, grupo)
        self._gravar(bno, seguinte, grupos[0])

    def delete(self, chave: Any, ref: Any) -> None:
        if chave is None:
            raise KeyError((chave, ref))
        rid, cabeca = self._entrada(chave)
        if cabeca < 0:
            if self._desembutir(cabeca) != ref:
                raise KeyError((chave, ref))
            self._arvore.delete(rid)
            return
        anterior = 0
        for bno, prox, itens in self._cadeia(cabeca):
            for i, item in enumerate(itens):
                if self._dec(item) == ref:
                    del itens[i]
                    if itens:
                        self._gravar(bno, prox, itens)
                    elif anterior:
                        _, anteriores = self._ler(anterior)
                        self._gravar(anterior, prox, anteriores)
                        self.bm.free_page(self._fid, bno)
                    else:
                        if prox:
                            self._arvore.update(rid, {'chave': chave, 'cabeca': prox})
                        else:
                            self._arvore.delete(rid)
                        self.bm.free_page(self._fid, bno)
                    return
            anterior = bno
        raise KeyError((chave, ref))

    def search_eq(self, chave: Any) -> Iterator[Any]:
        if chave is None:
            return
        _, cabeca = self._entrada(chave)
        yield from self._refs(cabeca)

    def _refs(self, cabeca):
        if cabeca < 0:
            yield self._desembutir(cabeca)
            return
        for _, _, itens in self._cadeia(cabeca):
            yield from (self._dec(x) for x in itens)

    def search_range(self, lo: Any = None, hi: Any = None, incl_lo: bool = True,
                     incl_hi: bool = True) -> Iterator[Any]:
        for _, entrada in self._arvore.find_ordered('chave', lo, hi, incl_lo, incl_hi):
            yield from self._refs(entrada['cabeca'])

    def altura(self) -> int:
        return self._arvore.altura()

    def fanout(self) -> int:
        return self._arvore.fanout()

    def num_blocks(self) -> int:
        return self._arvore.num_blocks() + self.bm.num_blocks(self._fid)

    def check_invariants(self) -> None:
        self._arvore.check_invariants()
        total = 0
        for _, entrada in self._arvore.scan():
            ultimo, n = None, 0
            if entrada['cabeca'] < 0:
                continue                          # referência única embutida
            for _, _, itens in self._cadeia(entrada['cabeca']):
                total += 1
                for item in itens:
                    ref = self._dec(item)
                    if self.clustering and n:
                        assert ultimo <= ref
                    ultimo, n = ref, n + 1
            assert n > 0 and (not self.unique or n == 1)
        assert total == self.bm.num_blocks(self._fid)
