"""Smoke M8/M9 com o backend real e SQLite; sem injeção do loader fake."""
import csv

from src.bench.runner import executar_experimento


def test_runner_m8_real(tmp_path):
    exp = tmp_path / 'm8_real.yaml'
    exp.write_text("""
nome: m8_real
politica: LRU
M: 6
repeticoes: {min: 3, max: 3, cv: 0.05}
overrides:
  perfis.teste: {Curso: 4, Disciplina: 12, Turma: 20, Aluno: 80, Detalhes_do_Aluno: 80,
                 Inscricao_Aluno_Turma: 160}
metodos:
  heap: {org: heap}
  heap_bplus_DRE: {org: heap, indices: [{campo: DRE, tipo: bplus, unique: true}]}
  bplus_hashCPF: {org: bplus, campo: DRE, indices: [{campo: CPF, tipo: hash, unique: true}]}
  bplus_prof: {org: bplus, campo: DRE, indices: [{campo: prof_orientador, tipo: bplus}]}
pontos:
  - operacao: selecao
    tabela: Aluno
    metodo: heap_bplus_DRE
    caminho: A6
    predicado: {campo: DRE, op: ">", valor: "$dre_frac:0.5"}
  - operacao: selecao
    tabela: Aluno
    metodo: bplus_hashCPF
    caminho: HASH_SEC
    predicado: {campo: CPF, op: "=", valor: $cpf_meio}
  - operacao: juncao
    algoritmo: inl
    r: {tabela: Detalhes_do_Aluno, campo: CPF, metodo: heap}
    s: {tabela: Aluno, campo: CPF, metodo: bplus_hashCPF}
  - operacao: manutencao
    tabela: Aluno
    metodo: bplus_prof
""", encoding='utf-8')
    saida = executar_experimento(exp, 'teste', tmp_path / 'out.csv',
                                 pasta_dados=tmp_path / 'dados')
    with saida.open(encoding='utf-8', newline='') as f:
        linhas = list(csv.DictReader(f))
    assert len(linhas) == 10
    assert all(linha['ok_sqlite'] == 'True' for linha in linhas)
