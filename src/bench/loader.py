"""Carga da base universitária (M8/E09-loader, SKS 14.5, 16.3.1).

B+ utiliza a ordenação externa do M5 e bulk load do M3. Outras organizações são
carregadas em streaming. A coleta exata de estatísticas ocorre fora das medições
experimentais; não é uma estrutura de acesso aos dados durante as consultas.
"""
from __future__ import annotations

from collections.abc import Sized
from typing import Iterable, Optional

from src.bench.datagen import gerar_tabela, limiares_cr
from src.executor.contracts import AccessMethod, StorageContext
from src.executor.fachada import ESQUEMAS, EspecMetodo, inserir, montar
from src.executor.sort import external_sort
from src.common.erros import ChaveDuplicadaError


def carregar(ctx: StorageContext, nome_tabela: str, espec: EspecMetodo,
             registros: Optional[Iterable[dict]] = None) -> AccessMethod:
    """Carrega uma configuração vazia e atualiza catálogo. Não recarrega dados existentes."""
    esquema = ESQUEMAS[nome_tabela]
    gerada = registros is None
    nr = len(registros) if isinstance(registros, Sized) else ctx.cfg.volumes.get(nome_tabela, 0)
    if gerada:
        registros = gerar_tabela(ctx.cfg, nome_tabela)
    am = montar(ctx, esquema, espec, nr_estimado=nr)
    if am.tabela.num_registros():
        am.close()
        raise ValueError('configuração já carregada; use montar() para reabri-la')
    try:
        if espec.org == 'bplus' and ctx.cfg.bplus_bulk_load:
            chave = (espec.campo, *esquema.chave) if not espec.unique and espec.indices else espec.campo
            ordenado, _ = external_sort(ctx, registros, esquema, chave)
            try:
                entrada = ordenado.scan()
                if isinstance(chave, tuple):
                    entrada = _validar_identidade(entrada, chave)
                am.tabela.bulk_load(entrada)
            finally:
                ordenado.delete()
            # Usa referências pós-bulk-load, nunca RIDs intermediários.
            for rid, rec in am.tabela.scan():
                am.indexar(rid, rec)
        else:
            for rec in registros:
                inserir(am, rec)
        am.atualizar_catalogo(ctx)
        if gerada and nome_tabela == 'Aluno':
            ctx.catalog.definir('limiares_cr', limiares_cr(ctx.cfg))
        return am
    except Exception:
        am.descartar(ctx)
        raise


def _validar_identidade(registros, campos):
    """Após ordenar por organização + PK, rejeita identidades lógicas repetidas."""
    anterior = None
    for rec in registros:
        chave = tuple(rec[c] for c in campos)
        if anterior == chave:
            raise ChaveDuplicadaError(f'identidade lógica repetida: {chave!r}')
        anterior = chave
        yield rec
