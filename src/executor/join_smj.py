"""Sort-merge join — M5J (E12); merge reescrito na E15 (RC/M12).

Silberschatz 15.5.4; REFERENCIA_LIVRO §7.
- Entrada já ordenada pela chave (B+ primária sobre o campo da junção) é lida pela própria
  organização (`find_ordered`); as demais passam por `external_sort` (custo_smj: `ordenado_r/s`).
- Merge: 1 página de E/S para r e 1 para s; o grupo de s com a mesma chave fica nas M−2 páginas
  de trabalho (contabilizado no `MemoryBudget`). Para cada tupla de r do grupo, combina com o
  grupo em memória → cada bloco de r e de s é lido uma vez (br + bs).
- Grupo de s maior que a memória → o grupo vai para um temporário e é feito BNL por blocos de r
  (a memória é preenchida com tuplas de r e o temporário é varrido uma vez por lote).
NULL não participa de igualdade: tuplas com chave nula são descartadas.
"""
from __future__ import annotations

from typing import Any, Iterator, Optional

from src.common.erros import MemoryBudgetError
from src.executor.contracts import (
    CondJuncao,
    Relacao,
    Resultado,
    StorageContext,
    combinar,
    esquema_juncao,
)
from src.executor.join_bnl import relacao, validar_cond
from src.executor.memory import MemoryBudget
from src.executor.scan import saida_juncao
from src.executor.sort import external_sort


def sort_merge_join(
    ctx: StorageContext,
    r: Relacao,
    s: Relacao,
    cond: CondJuncao,
    *,
    M: Optional[int] = None,
    materializar: bool = False,
) -> Resultado:
    r, s = relacao(r), relacao(s)
    cond = CondJuncao(*cond)
    validar_cond(r, s, cond)

    mb = MemoryBudget(ctx, M)
    if mb.M < 3:
        raise ValueError(f"Sort-merge join exige M >= 3; M={mb.M}")

    corpo = _sort_merge(ctx, mb, r, s, cond)
    return saida_juncao(ctx, corpo, esquema_juncao(r.esquema, s.esquema), materializar)


# ---------------------------------------------------------------------------- entradas
class _RelacaoSemNulos:
    """Relação filtrada (chave não nula) para o external_sort."""

    def __init__(self, rel, campo):
        self._rel = rel
        self.esquema = rel.esquema
        self.campo = campo

    def scan_blocos(self, *args):
        for bloco in self._rel.scan_blocos(*args):
            filtrado = [rec for rec in bloco if rec[self.campo] is not None]
            if filtrado:
                yield filtrado


def _ja_ordenada(rel, campo: str) -> bool:
    """B+ primária sobre o campo da junção já fornece a ordem (mesmo critério do custo_smj)."""
    return getattr(rel, "tipo_org", None) == "bplus" and getattr(rel, "campo", None) == campo


def _registros(temp) -> Iterator[dict]:
    for bloco in temp.scan_blocos(False):
        yield from bloco


def _ordenada(ctx, rel, campo: str, M: int):
    """(iterador de registros ordenados por `campo`, sem nulos; temporário a apagar ou None)."""
    if _ja_ordenada(rel, campo):
        return (rec for _, rec in rel.find_ordered(campo) if rec[campo] is not None), None
    temp, _ = external_sort(ctx, _RelacaoSemNulos(rel, campo), rel.esquema, campo, M=M)
    return _registros(temp), temp


def _tamanho(rec: dict) -> int:
    """Estimativa conservadora do espaço de uma tupla em memória (mesma do hash join)."""
    return max(1, len(repr(rec).encode("utf-8")))


def _proximo(it) -> Optional[dict]:
    return next(it, None)


# ---------------------------------------------------------------------------- merge
def _sort_merge(ctx, mb: MemoryBudget, r, s, cond: CondJuncao) -> Iterator[dict]:
    temps = []
    try:
        it_r, temp_r = _ordenada(ctx, r, cond.campo_r, mb.M)
        temps.append(temp_r)
        it_s, temp_s = _ordenada(ctx, s, cond.campo_s, mb.M)
        temps.append(temp_s)
        yield from _merge(ctx, mb, it_r, it_s, cond, r.esquema, s.esquema)
    finally:
        for t in temps:
            if t is not None:
                t.delete()


def _merge(ctx, mb: MemoryBudget, it_r, it_s, cond: CondJuncao, esq_r, esq_s) -> Iterator[dict]:
    cr, cs = cond.campo_r, cond.campo_s
    nome_r, nome_s = esq_r.nome, esq_s.nome
    with mb:
        mb.reservar_paginas_io(2)                 # página corrente de r e de s
        mb.reservar_paginas(mb.M - 2)             # grupo de s (ou lote de r no fallback)
        atual_r, atual_s = _proximo(it_r), _proximo(it_s)
        while atual_r is not None and atual_s is not None:
            kr, ks = atual_r[cr], atual_s[cs]
            if kr < ks:
                atual_r = _proximo(it_r)
                continue
            if kr > ks:
                atual_s = _proximo(it_s)
                continue

            chave = kr
            # ---- grupo de s com a chave: em memória enquanto couber
            grupo: list[tuple[dict, int]] = []
            transbordo = None
            while atual_s is not None and atual_s[cs] == chave:
                tam = _tamanho(atual_s)
                if transbordo is None:
                    try:
                        mb.reservar_tuplas(1, tam)
                        grupo.append((atual_s, tam))
                    except MemoryBudgetError:
                        transbordo = ctx.temp_file(esq_s, "smj_grupo")
                        for rec, t in grupo:
                            transbordo.append(rec)
                            mb.liberar_tuplas(1, t)
                        grupo = []
                        transbordo.append(atual_s)
                else:
                    transbordo.append(atual_s)
                atual_s = _proximo(it_s)

            if transbordo is None:
                try:
                    while atual_r is not None and atual_r[cr] == chave:
                        for rec_s, _ in grupo:
                            yield combinar(nome_r, atual_r, nome_s, rec_s)
                        atual_r = _proximo(it_r)
                finally:
                    for _, t in grupo:
                        mb.liberar_tuplas(1, t)
                continue

            # ---- fallback: grupo de s em disco → BNL por lotes de r em memória
            try:
                while atual_r is not None and atual_r[cr] == chave:
                    lote: list[tuple[dict, int]] = []
                    try:
                        while atual_r is not None and atual_r[cr] == chave:
                            tam = _tamanho(atual_r)
                            try:
                                mb.reservar_tuplas(1, tam)
                            except MemoryBudgetError:
                                if not lote:
                                    raise
                                break
                            lote.append((atual_r, tam))
                            atual_r = _proximo(it_r)
                        for bloco_s in transbordo.scan_blocos(False):
                            for rec_s in bloco_s:
                                for rec_r, _ in lote:
                                    yield combinar(nome_r, rec_r, nome_s, rec_s)
                    finally:
                        for _, t in lote:
                            mb.liberar_tuplas(1, t)
            finally:
                transbordo.delete()
