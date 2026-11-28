"""Fixtures da integração (M10): uma base real por módulo de teste (carregar é o passo caro)."""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from src.access.contracts import AccessMethod
from src.access.context import criar_contexto
from src.bench import datagen, runner
from tests.integracao._base import carregar, configurar

#: Maior M usado nos testes = tamanho da área `trabalho`.
M_MAX = 8


@dataclass
class Base:
    ctx: object
    aluno_heap: AccessMethod        # Heap + HashIndex UNIQUE(CPF)
    aluno_bplus: AccessMethod       # B+ primária UNIQUE(DRE)
    aluno_hash: AccessMethod        # Hash primário UNIQUE(DRE)
    inscricao_heap: AccessMethod
    turma_heap: AccessMethod
    alunos: list                    # registros gerados (mesma ordem do gerador)

    def info(self, am: AccessMethod):
        """InfoTabela com os parâmetros reais (br, nr, altura, cadeia média) — faz I/O."""
        return runner.info_tabela(self.ctx, am.esquema.nome, am)


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    cfg = configurar(M=M_MAX, dados=3)
    ctx = criar_contexto(cfg, tmp_path_factory.mktemp("integracao"))
    try:
        alunos = list(datagen.gerar_tabela(cfg, "Aluno"))
        b = Base(
            ctx=ctx,
            aluno_heap=carregar(ctx, "Aluno", "heap", indices_hash=("CPF",), registros=alunos),
            aluno_bplus=carregar(ctx, "Aluno", "bplus", "DRE", registros=alunos),
            aluno_hash=carregar(ctx, "Aluno", "hash", "DRE", registros=alunos),
            inscricao_heap=carregar(ctx, "Inscricao_Aluno_Turma", "heap"),
            turma_heap=carregar(ctx, "Turma", "heap"),
            alunos=alunos,
        )
        ctx.bm.flush_all()          # base persistida: toda medição parte do disco
        yield b
    finally:
        ctx.close()
