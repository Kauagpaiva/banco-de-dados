"""Infraestrutura dos testes de integração (M10).

- `configurar(M, dados, volumes)`: Config do perfil `teste` com volumes reduzidos e área `dados`
  pequena (1–3 páginas), para que o buffer não esconda transferências (E13: "casos pequenos com
  buffer frio e área dados de 1–3 páginas, medido == estimado ± cabeçalhos").
- `carregar(ctx, nome, org, ...)`: monta a tabela diretamente nas estruturas reais da Camada 3
  (Heap / B+ com bulk load / Hash + HashIndex UNIQUE), enquanto o loader/registry do M8 não
  está em `main`.
- `Espiao`: instrumenta `FileManager.stats.registrar` (só observa, não altera) e classifica cada
  acesso físico em cabeçalho (bloco 0), rascunho (páginas de `ctx.pin_work_page`) ou dados.
  O livro não conta nenhum dos dois primeiros, então `transf_modelo` = total − cabeçalho − rascunho.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional

from src.access.bplus import BPlusTree
from src.access.contracts import AccessMethod
from src.access.esquemas import ESQUEMAS
from src.access.hash_index import HashIndex
from src.access.hashfile import HashFile
from src.access.heap import HeapFile
from src.bench import datagen
from src.common.config import load_config

#: Volumes reduzidos (perfil `teste` é grande demais para medir cada caso com buffer frio).
VOLUMES = {"Curso": 5, "Disciplina": 20, "Turma": 60, "Aluno": 300,
           "Detalhes_do_Aluno": 300, "Inscricao_Aluno_Turma": 600}
#: Áreas fixas além de `dados`/`trabalho` (valores-base de config/base.yaml).
AREA_CATALOGO, AREA_INDICE = 8, 64


def configurar(M: int = 8, dados: int = 3, volumes: Optional[Mapping[str, int]] = None):
    vol = dict(VOLUMES if volumes is None else volumes)
    ov = {f"perfis.teste.{k}": v for k, v in vol.items()}
    ov.update({"buffer.areas.catalogo": AREA_CATALOGO, "buffer.areas.indice": AREA_INDICE,
               "buffer.areas.dados": dados, "buffer.areas.trabalho": M,
               "buffer.total_pages": AREA_CATALOGO + AREA_INDICE + dados + M})
    return load_config("teste", overrides=ov)


def carregar(ctx, nome: str, org: str, campo: Optional[str] = None, *, unique: bool = True,
             indices_hash: Iterable[str] = (), registros: Optional[list] = None) -> AccessMethod:
    """Tabela `nome` organizada como `org` ∈ {heap, bplus, hash}; `indices_hash` = campos com
    HashIndex UNIQUE secundário."""
    esq = ESQUEMAS[nome]
    regs = list(registros if registros is not None else datagen.gerar_tabela(ctx.cfg, nome))
    arq = f"{nome}__{org}_{campo or ''}"
    if org == "heap":
        t = HeapFile(ctx.bm, arq, esq)
    elif org == "bplus":
        t = BPlusTree(ctx.bm, arq, esq, campo, unique=unique)
    elif org == "hash":
        t = HashFile(ctx.bm, arq, esq, campo, unique=unique, nr_estimado=len(regs))
    else:
        raise ValueError(org)
    t.open()
    if org == "bplus":
        t.bulk_load(sorted(regs, key=lambda r: r[campo]))
    else:
        for r in regs:
            t.insert(r)
    indices = {}
    for c in indices_hash:
        idx = HashIndex(ctx.bm, f"{arq}__{c}", esq.campo(c), nr_estimado=len(regs))
        idx.open()
        indices[c] = idx
    if indices:
        for rid, rec in t.scan():
            for c, idx in indices.items():
                idx.insert(rec[c], rid)
    return AccessMethod(t, indices, arq)


# ----------------------------------------------------------------------------- medição
@dataclass
class Medida:
    """Métricas do operador + classificação dos acessos físicos (Espiao)."""
    metricas: dict
    tuplas: int
    total: int = 0
    cabecalho: int = 0
    rascunho: int = 0
    leituras_por_fid: dict = field(default_factory=dict)

    @property
    def transferencias(self) -> int:
        return int(self.metricas["transferencias"])

    @property
    def seeks(self) -> int:
        return int(self.metricas["seeks"])

    @property
    def transf_modelo(self) -> int:
        """Transferências comparáveis com o livro: sem cabeçalhos e sem páginas de rascunho."""
        return self.transferencias - self.cabecalho - self.rascunho


class Espiao:
    """Context manager que registra (fid, bno, escrita) de cada acesso físico do FileManager."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.stats = ctx.bm.fm.stats
        self.acessos: list[tuple[int, int, bool]] = []

    def __enter__(self) -> "Espiao":
        original = self.stats.registrar

        def registrar(fid, bno, escrita):
            self.acessos.append((fid, bno, escrita))
            return original(fid, bno, escrita)

        self._original = original
        self.stats.registrar = registrar
        return self

    def __exit__(self, *exc) -> None:
        self.stats.registrar = self._original

    def classificar(self, medida: Medida) -> Medida:
        rasc = getattr(self.ctx, "_fid_rascunho", None)
        medida.total = len(self.acessos)
        medida.cabecalho = sum(1 for _, b, _ in self.acessos if b == 0)
        medida.rascunho = sum(1 for f, b, _ in self.acessos if f == rasc and b != 0)
        for f, b, w in self.acessos:
            if not w and b != 0:
                medida.leituras_por_fid[f] = medida.leituras_por_fid.get(f, 0) + 1
        return medida


def medir(ctx, operar: Callable[[], tuple]) -> Medida:
    """Cold start (`drop_all` + `reset_stats`), executa `operar()` → (iterador, Metricas),
    esgota o iterador e devolve a Medida. Para `external_sort` (TempFile, Metricas) o TempFile
    é apagado depois da medição."""
    ctx.drop_all()
    ctx.reset_stats()
    with Espiao(ctx) as esp:
        saida, met = operar()
        if hasattr(saida, "delete"):            # external_sort
            n = saida.num_registros()
            apagar = saida
        else:
            n = sum(1 for _ in saida)
            apagar = None
        met = dict(met)
    ctx.bm.assert_no_pins()
    m = esp.classificar(Medida(met, n))
    if apagar is not None:
        apagar.delete()
    return m


def pasta(tmp_path_factory, nome: str) -> Path:
    return tmp_path_factory.mktemp(nome)
