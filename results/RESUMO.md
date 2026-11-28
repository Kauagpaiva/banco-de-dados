# Resumo dos experimentos

Perfil **completo** (Aluno = Detalhes = 20 mil, Inscrição = 100 mil, Turma = 8 mil, Disciplina = 2 mil, Curso = 50), gerado na E17 (M12) com `src/bench/runner.py` + `src/bench/plots.py`. CSVs e figuras em `results/completo/`. **Todos os pontos foram validados contra o SQLite** (contagem + checksum). Observações para a análise (detalhes em `progress/M12.md`): (1) o SMJ mede de 1,4× a 36× o estimado, porque o modelo não conta as passadas de ordenação/gravação dos runs da forma como o M5J as executa (pendência M9/M5J); (2) o INL mede bem menos que a fórmula de pior caso nr·(h+1) do livro, porque o buffer mantém os níveis superiores do índice (hit rate ~75%); (3) A4/A6 (B+ secundária) medem ~2× o estimado: o arquivo de referências do M8 usa ~1 bloco por registro (aviso ao M8); (4) as transferências do hash join variam entre execuções quando a chave é string (`hash()` do Python aleatorizado; aviso ao M5J). Os tempos (`tempo_s`) foram medidos com 8 experimentos em paralelo e servem só como indicação.

## Visão geral

| experimento | pontos | repetições | ok_sqlite | \|dif_rel\| médio |
|---|---|---|---|---|
| block_size | 6 | 26 | 6/6 | 0.04168 |
| join_natural | 57 | 240 | 57/57 | 3.5 |
| join_nonunique | 11 | 49 | 11/11 | 0.4426 |
| join_unique | 11 | 41 | 11/11 | 2.4 |
| manutencao | 6 | 6 | 6/6 | - |
| politicas_buffer | 12 | 50 | 12/12 | 0.5655 |
| sel_faixa | 12 | 78 | 12/12 | 0.2489 |
| sel_igualdade | 6 | 42 | 6/6 | 0.2038 |

Colunas: `transf` = leituras + gravações medidas (média das repetições); `est_transf` = estimativa do modelo de custo; `dif_rel` = (medido − estimado) / estimado; `ok_sqlite` = saída igual à do SQLite (contagem + checksum).

## block_size

| rotulo | reps | transf | est_transf | dif_rel | seeks | hit_rate | tuplas_saida | tempo_s | ok_sqlite |
|---|---|---|---|---|---|---|---|---|---|
| selecao A1_linear sel=1.00% LRU B=2048 | 3 | 2 075 | 2 075 | 0 | 1 | 0 | 200 | 0.9495 | True |
| selecao A1_linear sel=1.00% LRU B=4096 | 7 | 1 022 | 1 022 | 0 | 1 | 0 | 200 | 0.9502 | True |
| selecao A1_linear sel=1.00% LRU B=8192 | 3 | 507 | 507 | 0 | 1 | 0 | 200 | 0.8459 | True |
| juncao bnl caso_a heap ns=100000 MRU B=2048 | 3 | 366 654 | 372 854 | -0.01663 | 366 | 0.01667 | 100 000 | 145.3 | True |
| juncao bnl caso_a heap ns=100000 MRU B=4096 | 3 | 86 748 | 92 695 | -0.06416 | 188 | 0.06433 | 100 000 | 59.3 | True |
| juncao bnl caso_a heap ns=100000 MRU B=8192 | 7 | 19 248 | 23 170 | -0.1693 | 98 | 0.17 | 100 000 | 30.9 | True |

### block_size — ocupação (blocos)

| tabela | metodo | estrutura | momento | dados | overflow | indice | total | registros |
|---|---|---|---|---|---|---|---|---|
| Aluno | heap | organizacao | carga | 2075 | 0 | 0 | 2075 | 20000 |
| Aluno | heap | organizacao | carga | 1022 | 0 | 0 | 1022 | 20000 |
| Aluno | heap | organizacao | carga | 507 | 0 | 0 | 507 | 20000 |
| Inscricao_Aluno_Turma | heap | organizacao | carga | 1429 | 0 | 0 | 1429 | 100000 |
| Inscricao_Aluno_Turma | heap | organizacao | carga | 715 | 0 | 0 | 715 | 100000 |
| Inscricao_Aluno_Turma | heap | organizacao | carga | 355 | 0 | 0 | 355 | 100000 |

![block_size_juncao](completo/plots/block_size_juncao.png) ![block_size_medido_estimado](completo/plots/block_size_medido_estimado.png) ![block_size_ocupacao](completo/plots/block_size_ocupacao.png)

## join_natural

| rotulo | reps | transf | est_transf | dif_rel | seeks | hit_rate | tuplas_saida | tempo_s | ok_sqlite |
|---|---|---|---|---|---|---|---|---|---|
| bnl caso_a heap nr=50 ns=2000 MRU | 7 | 334 | 82 | 3.1 | 128 | 0 | 2 000 | 0.06918 | True |
| smj caso_a heap nr=50 ns=2000 LRU | 7 | 1 264 | 246 | 4.1 | 523 | 0.962 | 2 000 | 1.2 | True |
| hash caso_a heap nr=50 ns=2000 LRU | 7 | 756 | 82 | 8.2 | 267 | 0.926 | 2 000 | 0.3138 | True |
| bnl caso_b bplus(codigo) heap nr=50 ns=2000 MRU | 7 | 335 | 84 | 3.0 | 128 | 0 | 2 000 | 0.07956 | True |
| smj caso_b bplus(codigo) heap nr=50 ns=2000 LRU | 7 | 1 265 | 242 | 4.2 | 523 | 0.9618 | 2 000 | 1.0 | True |
| hash caso_b bplus(codigo) heap nr=50 ns=2000 LRU | 7 | 757 | 84 | 8.0 | 267 | 0.9256 | 2 000 | 0.3284 | True |
| bnl caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=2000 MRU | 7 | 361 | 111 | 2.3 | 128 | 0 | 2 000 | 0.06838 | True |
| smj caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=2000 LRU | 3 | 1 291 | 111 | 10.6 | 523 | 0.956 | 2 000 | 0.874 | True |
| hash caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=2000 LRU | 3 | 785 | 111 | 6.1 | 267 | 0.9144 | 2 000 | 0.3177 | True |
| bnl caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=2000 MRU | 7 | 335 | 84 | 3.0 | 128 | 0 | 2 000 | 0.07455 | True |
| smj caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=2000 LRU | 3 | 1 265 | 242 | 4.2 | 523 | 0.9618 | 2 000 | 1.3 | True |
| hash caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=2000 LRU | 7 | 757 | 84 | 8.0 | 267 | 0.9256 | 2 000 | 0.5173 | True |
| bnl caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=2000 MRU | 7 | 334 | 82 | 3.1 | 128 | 0 | 2 000 | 0.1022 | True |
| smj caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=2000 LRU | 7 | 1 264 | 246 | 4.1 | 523 | 0.962 | 2 000 | 1.3 | True |
| hash caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=2000 LRU | 7 | 756 | 82 | 8.2 | 267 | 0.926 | 2 000 | 0.35 | True |
| inl caso_b heap bplus(codigo) nr=2000 ns=50 LRU | 3 | 86 | 4 079 | -0.9789 | 4 | 0.9862 | 2 000 | 0.5754 | True |
| inl caso_c bplus(cod_curso,NU) bplus(codigo) nr=2000 ns=50 LRU | 3 | 112 | 4 106 | -0.9727 | 10 | 0.982 | 2 000 | 0.5102 | True |
| inl caso_d heap bplus(cod_curso,NU) bplus(codigo) nr=2000 ns=50 LRU | 7 | 86 | 4 079 | -0.9789 | 4 | 0.9862 | 2 000 | 0.5749 | True |
| inl caso_e heap bplus(cod_curso,NU) hash(codigo) nr=2000 ns=50 LRU | 3 | 85 | 4 079 | -0.9792 | 7 | 0.9797 | 2 000 | 0.9237 | True |
| bnl caso_a heap nr=50 ns=20000 MRU | 3 | 1 277 | 1 025 | 0.2459 | 128 | 0 | 20 000 | 1.1 | True |
| smj caso_a heap nr=50 ns=20000 LRU | 3 | 7 165 | 5 119 | 0.3997 | 2 449 | 0.9517 | 20 000 | 13.5 | True |
| hash caso_a heap nr=50 ns=20000 LRU | 3 | 4 891 | 3 107 | 0.5742 | 2 466 | 0.9064 | 20 000 | 4.8 | True |
| bnl caso_b bplus(codigo) heap nr=50 ns=20000 MRU | 3 | 1 278 | 1 027 | 0.2444 | 128 | 0 | 20 000 | 0.9365 | True |
| smj caso_b bplus(codigo) heap nr=50 ns=20000 LRU | 3 | 7 166 | 5 115 | 0.401 | 2 449 | 0.9517 | 20 000 | 11.1 | True |
| hash caso_b bplus(codigo) heap nr=50 ns=20000 LRU | 3 | 4 892 | 3 113 | 0.5715 | 2 466 | 0.9064 | 20 000 | 4.1 | True |
| bnl caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=20000 MRU | 7 | 1 611 | 1 370 | 0.1759 | 128 | 0 | 20 000 | 0.9547 | True |
| smj caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=20000 LRU | 3 | 7 502 | 1 370 | 4.5 | 2 489 | 0.9468 | 20 000 | 9.7 | True |
| hash caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=20000 LRU | 3 | 6 059 | 4 154 | 0.4586 | 3 203 | 0.8913 | 20 000 | 3.4 | True |
| bnl caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=20000 MRU | 3 | 1 278 | 1 027 | 0.2444 | 128 | 0 | 20 000 | 0.8319 | True |
| smj caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=20000 LRU | 4 | 7 166 | 5 115 | 0.401 | 2 449 | 0.9517 | 20 000 | 9.3 | True |
| hash caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=20000 LRU | 3 | 4 892 | 3 113 | 0.5715 | 2 466 | 0.9064 | 20 000 | 3.6 | True |
| bnl caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=20000 MRU | 3 | 1 277 | 1 025 | 0.2459 | 128 | 0 | 20 000 | 0.8539 | True |
| smj caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=20000 LRU | 3 | 7 165 | 5 119 | 0.3997 | 2 449 | 0.9517 | 20 000 | 7.8 | True |
| hash caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=20000 LRU | 3 | 4 891 | 3 107 | 0.5742 | 2 466 | 0.9064 | 20 000 | 3.3 | True |
| inl caso_b heap bplus(codigo) nr=20000 ns=50 LRU | 3 | 1 029 | 41 022 | -0.9749 | 7 | 0.9832 | 20 000 | 5.1 | True |
| inl caso_c bplus(cod_curso,NU) bplus(codigo) nr=20000 ns=50 LRU | 3 | 1 362 | 41 365 | -0.9671 | 10 | 0.9778 | 20 000 | 4.7 | True |
| inl caso_d heap bplus(cod_curso,NU) bplus(codigo) nr=20000 ns=50 LRU | 3 | 1 029 | 41 022 | -0.9749 | 7 | 0.9832 | 20 000 | 4.5 | True |
| inl caso_e heap bplus(cod_curso,NU) hash(codigo) nr=20000 ns=50 LRU | 3 | 1 028 | 41 022 | -0.9749 | 6 | 0.975 | 20 000 | 5.6 | True |
| bnl caso_a heap nr=20000 ns=100000 MRU | 3 | 7 099 | 6 847 | 0.0368 | 138 | 0 | 100 000 | 6.2 | True |
| smj caso_a heap nr=20000 ns=100000 LRU | 7 | 89 523 | 8 685 | 9.3 | 84 862 | 0.9857 | 100 000 | 114.7 | True |
| hash caso_a heap nr=20000 ns=100000 LRU | 7 | 16 722 | 5 235 | 2.2 | 5 136 | 0.9823 | 100 000 | 73.8 | True |
| bnl caso_b bplus(DRE) heap nr=20000 ns=100000 MRU | 3 | 8 779 | 8 563 | 0.02523 | 138 | 0 | 100 000 | 2.7 | True |
| smj caso_b bplus(DRE) heap nr=20000 ns=100000 LRU | 3 | 89 806 | 4 883 | 17.4 | 85 176 | 0.9849 | 100 000 | 92.3 | True |
| hash caso_b bplus(DRE) heap nr=20000 ns=100000 LRU | 3 | 16 664 | 6 093 | 1.7 | 6 493 | 0.9737 | 100 000 | 18.7 | True |
| bnl caso_c bplus(DRE) bplus(DRE,NU) nr=20000 ns=100000 MRU | 3 | 14 409 | 14 225 | 0.01294 | 146 | 0 | 100 000 | 3.9 | True |
| smj caso_c bplus(DRE) bplus(DRE,NU) nr=20000 ns=100000 LRU | 3 | 90 239 | 2 453 | 35.8 | 85 317 | 0.9838 | 100 000 | 91.9 | True |
| hash caso_c bplus(DRE) bplus(DRE,NU) nr=20000 ns=100000 LRU | 3 | 17 086 | 7 395 | 1.3 | 6 569 | 0.972 | 100 000 | 17.6 | True |
| bnl caso_d bplus(DRE) heap bplus(DRE,NU) nr=20000 ns=100000 MRU | 3 | 8 779 | 8 563 | 0.02523 | 138 | 0 | 100 000 | 2.8 | True |
| smj caso_d bplus(DRE) heap bplus(DRE,NU) nr=20000 ns=100000 LRU | 3 | 89 806 | 4 883 | 17.4 | 85 176 | 0.9849 | 100 000 | 93.3 | True |
| hash caso_d bplus(DRE) heap bplus(DRE,NU) nr=20000 ns=100000 LRU | 3 | 16 664 | 6 093 | 1.7 | 6 493 | 0.9737 | 100 000 | 18.9 | True |
| bnl caso_e heap hash(DRE) bplus(DRE,NU) nr=20000 ns=100000 MRU | 3 | 7 099 | 6 847 | 0.0368 | 138 | 0 | 100 000 | 3.0 | True |
| smj caso_e heap hash(DRE) bplus(DRE,NU) nr=20000 ns=100000 LRU | 3 | 89 523 | 8 685 | 9.3 | 84 862 | 0.9857 | 100 000 | 92.5 | True |
| hash caso_e heap hash(DRE) bplus(DRE,NU) nr=20000 ns=100000 LRU | 3 | 16 722 | 5 235 | 2.2 | 5 136 | 0.9823 | 100 000 | 58.3 | True |
| inl caso_b heap bplus(DRE) nr=100000 ns=20000 LRU | 3 | 100 723 | 300 715 | -0.6651 | 100 722 | 0.7486 | 100 000 | 19.7 | True |
| inl caso_c bplus(DRE,NU) bplus(DRE) nr=100000 ns=20000 LRU | 3 | 2 447 | 301 145 | -0.9919 | 2 278 | 0.9939 | 100 000 | 13.7 | True |
| inl caso_d heap bplus(DRE,NU) bplus(DRE) nr=100000 ns=20000 LRU | 3 | 100 723 | 300 715 | -0.6651 | 100 722 | 0.7486 | 100 000 | 18.3 | True |
| inl caso_e heap bplus(DRE,NU) hash(DRE) nr=100000 ns=20000 LRU | 7 | 137 448 | 200 715 | -0.3152 | 137 447 | 0.3241 | 100 000 | 62.0 | True |

### join_natural — ocupação (blocos)

| tabela | metodo | estrutura | momento | dados | overflow | indice | total | registros |
|---|---|---|---|---|---|---|---|---|
| Curso | heap | organizacao | carga | 3 | 0 | 0 | 3 | 50 |
| Disciplina | heap | organizacao | carga | 79 | 0 | 0 | 79 | 2 000 |
| Curso | Curso_bplus | organizacao | carga | 4 | 0 | 1 | 5 | 50 |
| Disciplina | Disc_bplus_fk | organizacao | carga | 105 | 0 | 1 | 106 | 2 000 |
| Disciplina | Disc_idx_fk | organizacao | carga | 79 | 0 | 0 | 79 | 2 000 |
| Disciplina | Disc_idx_fk | indice(cod_curso) | carga | 0 | 0 | 51 | 51 | - |
| Curso | Curso_hashidx | organizacao | carga | 3 | 0 | 0 | 3 | 50 |
| Curso | Curso_hashidx | indice(codigo) | carga | 0 | 0 | 1 | 1 | - |
| Aluno | heap | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | AlunoC_bplus_fk | organizacao | carga | 1355 | 0 | 10 | 1365 | 20 000 |
| Aluno | AlunoC_idx_fk | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | AlunoC_idx_fk | indice(cod_curso) | carga | 0 | 0 | 65 | 65 | - |
| Inscricao_Aluno_Turma | heap | organizacao | carga | 715 | 0 | 0 | 715 | 100 000 |
| Aluno | Aluno_bplus | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Inscricao_Aluno_Turma | Insc_bplus_fk | organizacao | carga | 1137 | 0 | 8 | 1145 | 100 000 |
| Inscricao_Aluno_Turma | Insc_idx_fk | organizacao | carga | 715 | 0 | 0 | 715 | 100 000 |
| Inscricao_Aluno_Turma | Insc_idx_fk | indice(DRE) | carga | 0 | 0 | 20080 | 20080 | - |
| Aluno | Aluno_hashidx | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | Aluno_hashidx | indice(DRE) | carga | 0 | 0 | 142 | 142 | - |

![join_natural_juncao](completo/plots/join_natural_juncao.png) ![join_natural_medido_estimado](completo/plots/join_natural_medido_estimado.png) ![join_natural_ocupacao](completo/plots/join_natural_ocupacao.png)

## join_nonunique

| rotulo | reps | transf | est_transf | dif_rel | seeks | hit_rate | tuplas_saida | tempo_s | ok_sqlite |
|---|---|---|---|---|---|---|---|---|---|
| bnl caso_a MRU | 7 | 3 077 | 2 838 | 0.08421 | 130 | 0 | 71 828 | 2.5 | True |
| smj caso_a LRU | 7 | 14 784 | 7 650 | 0.9325 | 11 306 | 0.9571 | 71 828 | 31.9 | True |
| hash caso_a LRU | 3 | 7 265 | 4 634 | 0.5678 | 3 252 | 0.9015 | 71 828 | 4.6 | True |
| bnl caso_d bplus(prof_orientador,NU) MRU | 7 | 3 077 | 2 838 | 0.08421 | 130 | 0 | 71 828 | 1.9 | True |
| smj caso_d bplus(prof_orientador,NU) LRU | 3 | 14 784 | 7 650 | 0.9325 | 11 306 | 0.9571 | 71 828 | 22.5 | True |
| hash caso_d bplus(prof_orientador,NU) LRU | 7 | 7 265 | 4 634 | 0.5678 | 3 252 | 0.9015 | 71 828 | 4.2 | True |
| bnl caso_e bplus(professor,NU) bplus(prof_orientador,NU) MRU | 3 | 3 077 | 2 838 | 0.08421 | 130 | 0 | 71 828 | 2.2 | True |
| smj caso_e bplus(professor,NU) bplus(prof_orientador,NU) LRU | 3 | 14 784 | 7 650 | 0.9325 | 11 306 | 0.9571 | 71 828 | 20.9 | True |
| hash caso_e bplus(professor,NU) bplus(prof_orientador,NU) LRU | 3 | 7 265 | 4 634 | 0.5678 | 3 252 | 0.9015 | 71 828 | 3.9 | True |
| inl caso_d bplus(prof_orientador,NU) LRU | 3 | 82 989 | 88 050 | -0.05748 | 78 311 | 0.744 | 71 828 | 30.8 | True |
| inl caso_e bplus(professor,NU) bplus(prof_orientador,NU) LRU | 3 | 82 989 | 88 050 | -0.05748 | 78 311 | 0.744 | 71 828 | 30.3 | True |

### join_nonunique — ocupação (blocos)

| tabela | metodo | estrutura | momento | dados | overflow | indice | total | registros |
|---|---|---|---|---|---|---|---|---|
| Turma | Turma_bplus | organizacao | carga | 221 | 0 | 1 | 222 | 8 000 |
| Aluno | Aluno_bplus | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | Aluno_bplus_prof | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | Aluno_bplus_prof | indice(prof_orientador) | carga | 0 | 0 | 2032 | 2032 | - |
| Turma | Turma_bplus_prof | organizacao | carga | 221 | 0 | 1 | 222 | 8 000 |
| Turma | Turma_bplus_prof | indice(professor) | carga | 0 | 0 | 2033 | 2033 | - |

![join_nonunique_juncao](completo/plots/join_nonunique_juncao.png) ![join_nonunique_medido_estimado](completo/plots/join_nonunique_medido_estimado.png) ![join_nonunique_ocupacao](completo/plots/join_nonunique_ocupacao.png)

## join_unique

| rotulo | reps | transf | est_transf | dif_rel | seeks | hit_rate | tuplas_saida | tempo_s | ok_sqlite |
|---|---|---|---|---|---|---|---|---|---|
| bnl caso_a MRU | 3 | 8 766 | 8 550 | 0.02526 | 138 | 0 | 20 000 | 5.5 | True |
| smj caso_a LRU | 3 | 89 771 | 10 050 | 7.9 | 85 036 | 0.9562 | 20 000 | 106.8 | True |
| hash caso_a LRU | 3 | 9 531 | 6 074 | 0.5691 | 4 271 | 0.8993 | 20 000 | 6.4 | True |
| bnl caso_d hash(CPF) MRU | 3 | 8 766 | 8 550 | 0.02526 | 138 | 0 | 20 000 | 4.0 | True |
| smj caso_d hash(CPF) LRU | 3 | 89 771 | 10 050 | 7.9 | 85 036 | 0.9562 | 20 000 | 92.9 | True |
| hash caso_d hash(CPF) LRU | 3 | 9 531 | 6 074 | 0.5691 | 4 271 | 0.8993 | 20 000 | 5.6 | True |
| bnl caso_e hash(CPF) MRU | 7 | 8 766 | 8 550 | 0.02526 | 138 | 0 | 20 000 | 3.6 | True |
| smj caso_e hash(CPF) LRU | 7 | 89 771 | 10 050 | 7.9 | 85 036 | 0.9562 | 20 000 | 88.4 | True |
| hash caso_e hash(CPF) LRU | 3 | 9 531 | 6 074 | 0.5691 | 4 271 | 0.8993 | 20 000 | 4.4 | True |
| inl caso_d hash(CPF) LRU | 3 | 29 778 | 40 702 | -0.2684 | 29 777 | 0.7055 | 20 000 | 23.7 | True |
| inl caso_e hash(CPF) LRU | 3 | 29 778 | 40 702 | -0.2684 | 29 777 | 0.7055 | 20 000 | 23.9 | True |

### join_unique — ocupação (blocos)

| tabela | metodo | estrutura | momento | dados | overflow | indice | total | registros |
|---|---|---|---|---|---|---|---|---|
| Detalhes_do_Aluno | Det_heap | organizacao | carga | 702 | 0 | 0 | 702 | 20 000 |
| Aluno | Aluno_bplus | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | Aluno_bplus_hashCPF | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | Aluno_bplus_hashCPF | indice(CPF) | carga | 0 | 0 | 142 | 142 | - |
| Detalhes_do_Aluno | Det_hashCPF | organizacao | carga | 702 | 0 | 0 | 702 | 20 000 |
| Detalhes_do_Aluno | Det_hashCPF | indice(CPF) | carga | 0 | 0 | 150 | 150 | - |

![join_unique_juncao](completo/plots/join_unique_juncao.png) ![join_unique_medido_estimado](completo/plots/join_unique_medido_estimado.png) ![join_unique_ocupacao](completo/plots/join_unique_ocupacao.png)

## manutencao

| rotulo | reps | transf | est_transf | dif_rel | seeks | hit_rate | tuplas_saida | tempo_s | ok_sqlite |
|---|---|---|---|---|---|---|---|---|---|
| heap nr=20000 | 1 | 3 980 | - | - | 3 746 | 0.5025 | 1 000 | 2.2 | True |
| bplus(DRE) nr=20000 | 1 | 4 007 | - | - | 3 840 | 0.8457 | 1 000 | 2.1 | True |
| hash(DRE) nr=20000 | 1 | 4 000 | - | - | 3 989 | 0.75 | 1 000 | 2.3 | True |
| heap hash(CPF)+bplus(CR,NU) nr=20000 | 1 | 13 821 | - | - | 13 693 | 0.709 | 1 000 | 9.1 | True |
| bplus(DRE,NU) nr=100000 | 1 | 4 557 | - | - | 4 318 | 0.965 | 5 000 | 6.8 | True |
| hash(DRE,NU) nr=100000 | 1 | 4 549 | - | - | 4 251 | 0.9328 | 5 000 | 13.2 | True |

### manutencao — ocupação (blocos)

| tabela | metodo | estrutura | momento | dados | overflow | indice | total | registros |
|---|---|---|---|---|---|---|---|---|
| Aluno | heap | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap | organizacao | antes_manutencao | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap | organizacao | depois_manutencao | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | bplus_DRE | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | bplus_DRE | organizacao | antes_manutencao | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | bplus_DRE | organizacao | depois_manutencao | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | hash_DRE | organizacao | carga | 2500 | 0 | 0 | 2500 | 20 000 |
| Aluno | hash_DRE | organizacao | antes_manutencao | 2500 | 0 | 0 | 2500 | 20 000 |
| Aluno | hash_DRE | organizacao | depois_manutencao | 2500 | 0 | 0 | 2500 | 20 000 |
| Aluno | heap_hashCPF_bplusCR | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_hashCPF_bplusCR | indice(CPF) | carga | 0 | 0 | 150 | 150 | - |
| Aluno | heap_hashCPF_bplusCR | indice(CR) | carga | 0 | 0 | 20129 | 20129 | - |
| Aluno | heap_hashCPF_bplusCR | organizacao | antes_manutencao | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_hashCPF_bplusCR | indice(CPF) | antes_manutencao | 0 | 0 | 150 | 150 | - |
| Aluno | heap_hashCPF_bplusCR | indice(CR) | antes_manutencao | 0 | 0 | 20129 | 20129 | - |
| Aluno | heap_hashCPF_bplusCR | organizacao | depois_manutencao | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_hashCPF_bplusCR | indice(CPF) | depois_manutencao | 0 | 0 | 171 | 171 | - |
| Aluno | heap_hashCPF_bplusCR | indice(CR) | depois_manutencao | 0 | 0 | 20129 | 20129 | - |
| Inscricao_Aluno_Turma | Insc_bplus_DRE | organizacao | carga | 1137 | 0 | 8 | 1145 | 100 000 |
| Inscricao_Aluno_Turma | Insc_bplus_DRE | organizacao | antes_manutencao | 1137 | 0 | 8 | 1145 | 100 000 |
| Inscricao_Aluno_Turma | Insc_bplus_DRE | organizacao | depois_manutencao | 1137 | 0 | 8 | 1145 | 100 000 |
| Inscricao_Aluno_Turma | Insc_hash_DRE | organizacao | carga | 767 | 258 | 0 | 1025 | 100 000 |
| Inscricao_Aluno_Turma | Insc_hash_DRE | organizacao | antes_manutencao | 767 | 258 | 0 | 1025 | 100 000 |
| Inscricao_Aluno_Turma | Insc_hash_DRE | organizacao | depois_manutencao | 767 | 342 | 0 | 1109 | 100 000 |

![manutencao_ocupacao](completo/plots/manutencao_ocupacao.png)

## politicas_buffer

| rotulo | reps | transf | est_transf | dif_rel | seeks | hit_rate | tuplas_saida | tempo_s | ok_sqlite |
|---|---|---|---|---|---|---|---|---|---|
| juncao bnl caso_a heap nr=20000 ns=100000 LRU | 3 | 7 099 | 6 847 | 0.0368 | 138 | 0 | 100 000 | 7.2 | True |
| juncao bnl caso_a heap nr=20000 ns=100000 MRU | 3 | 7 099 | 6 847 | 0.0368 | 138 | 0 | 100 000 | 7.8 | True |
| juncao bnl caso_a heap nr=20000 ns=100000 FIFO | 3 | 7 099 | 6 847 | 0.0368 | 138 | 0 | 100 000 | 7.3 | True |
| juncao bnl caso_a heap nr=20000 ns=100000 CLOCK | 3 | 7 099 | 6 847 | 0.0368 | 138 | 0 | 100 000 | 7.1 | True |
| juncao inl caso_b bplus(DRE) nr=100000 ns=20000 LRU | 5 | 100 723 | 300 715 | -0.6651 | 100 722 | 0.7486 | 100 000 | 39.8 | True |
| juncao inl caso_b bplus(DRE) nr=100000 ns=20000 MRU | 7 | 97 466 | 300 715 | -0.6759 | 97 465 | 0.7568 | 100 000 | 36.9 | True |
| juncao inl caso_b bplus(DRE) nr=100000 ns=20000 FIFO | 3 | 100 723 | 300 715 | -0.6651 | 100 722 | 0.7486 | 100 000 | 35.1 | True |
| juncao inl caso_b bplus(DRE) nr=100000 ns=20000 CLOCK | 7 | 100 723 | 300 715 | -0.6651 | 100 722 | 0.7486 | 100 000 | 34.6 | True |
| selecao A6 bplus(CR,NU) nr=20000 sel=50.00% LRU | 7 | 20 048 | 10 002 | 1.0 | 20 048 | 0.000847 | 10 000 | 2.2 | True |
| selecao A6 bplus(CR,NU) nr=20000 sel=50.00% MRU | 3 | 19 545 | 10 002 | 0.9541 | 19 545 | 0.02592 | 10 000 | 2.2 | True |
| selecao A6 bplus(CR,NU) nr=20000 sel=50.00% FIFO | 3 | 20 048 | 10 002 | 1.0 | 20 048 | 0.000847 | 10 000 | 2.5 | True |
| selecao A6 bplus(CR,NU) nr=20000 sel=50.00% CLOCK | 3 | 20 048 | 10 002 | 1.0 | 20 048 | 0.000847 | 10 000 | 2.6 | True |

### politicas_buffer — ocupação (blocos)

| tabela | metodo | estrutura | momento | dados | overflow | indice | total | registros |
|---|---|---|---|---|---|---|---|---|
| Aluno | heap | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Inscricao_Aluno_Turma | heap | organizacao | carga | 715 | 0 | 0 | 715 | 100 000 |
| Aluno | Aluno_bplus | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | heap_bplusidx_CR | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_bplusidx_CR | indice(CR) | carga | 0 | 0 | 20129 | 20129 | - |

![politicas_buffer_hit_rate](completo/plots/politicas_buffer_hit_rate.png) ![politicas_buffer_juncao](completo/plots/politicas_buffer_juncao.png) ![politicas_buffer_medido_estimado](completo/plots/politicas_buffer_medido_estimado.png) ![politicas_buffer_ocupacao](completo/plots/politicas_buffer_ocupacao.png)

## sel_faixa

| rotulo | reps | transf | est_transf | dif_rel | seeks | hit_rate | tuplas_saida | tempo_s | ok_sqlite |
|---|---|---|---|---|---|---|---|---|---|
| A1_linear heap sel=1.00% | 5 | 1 022 | 1 022 | 0 | 1 | 0 | 200 | 0.8695 | True |
| A5 bplus(CR,NU) sel=1.00% | 7 | 16 | 17 | -0.05882 | 3 | 0.05882 | 200 | 0.009097 | True |
| A6 heap bplus(CR,NU) sel=1.00% | 7 | 402 | 202 | 0.9901 | 402 | 0.00495 | 200 | 0.07326 | True |
| A1_linear heap sel=50.00% | 7 | 1 022 | 1 022 | 0 | 1 | 0 | 10 000 | 1.0 | True |
| A5 bplus(CR,NU) sel=50.00% | 7 | 678 | 685 | -0.01022 | 1 | 0 | 10 000 | 0.9854 | True |
| A6 heap bplus(CR,NU) sel=50.00% | 7 | 20 047 | 10 002 | 1.0 | 20 047 | 0.000897 | 10 000 | 3.8 | True |
| A1_linear heap sel=1.00% #2 | 3 | 1 022 | 1 022 | 0 | 1 | 0 | 200 | 1.0 | True |
| A5 bplus(DRE) sel=1.00% | 7 | 16 | 17 | -0.05882 | 3 | 0.05882 | 200 | 0.008769 | True |
| A6 heap bplus(DRE) sel=1.00% | 7 | 292 | 202 | 0.4455 | 292 | 0.2772 | 200 | 0.05997 | True |
| A1_linear heap sel=50.00% #2 | 7 | 1 022 | 1 022 | 0 | 1 | 0 | 10 000 | 0.9437 | True |
| A5 bplus(DRE) sel=50.00% | 7 | 654 | 657 | -0.004566 | 3 | 0.001527 | 10 000 | 0.4355 | True |
| A6 heap bplus(DRE) sel=50.00% | 7 | 14 150 | 10 002 | 0.4147 | 14 150 | 0.2942 | 10 000 | 2.6 | True |

### sel_faixa — ocupação (blocos)

| tabela | metodo | estrutura | momento | dados | overflow | indice | total | registros |
|---|---|---|---|---|---|---|---|---|
| Aluno | heap | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | bplus_CR | organizacao | carga | 1354 | 0 | 10 | 1364 | 20 000 |
| Aluno | heap_bplusidx_CR | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_bplusidx_CR | indice(CR) | carga | 0 | 0 | 20129 | 20129 | - |
| Aluno | bplus_DRE | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | heap_bplusidx_DRE | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_bplusidx_DRE | indice(DRE) | carga | 0 | 0 | 20096 | 20096 | - |

![sel_faixa_medido_estimado](completo/plots/sel_faixa_medido_estimado.png) ![sel_faixa_ocupacao](completo/plots/sel_faixa_ocupacao.png)

## sel_igualdade

| rotulo | reps | transf | est_transf | dif_rel | seeks | hit_rate | tuplas_saida | tempo_s | ok_sqlite |
|---|---|---|---|---|---|---|---|---|---|
| A1_linear heap | 7 | 1 022 | 1 022 | 0 | 1 | 0 | 1 | 0.9457 | True |
| A1_chave heap | 7 | 163 | 511 | -0.681 | 1 | 0 | 1 | 0.1352 | True |
| A2 bplus(DRE) | 7 | 3 | 3 | 0 | 3 | 0.25 | 1 | 0.0004411 | True |
| HASH_PRIM hash(DRE) | 7 | 1 | 1 | 0 | 1 | 0.5 | 1 | 0.0001973 | True |
| HASH_SEC heap hash(DRE) | 7 | 2 | 2.5 | -0.2085 | 2 | 0 | 1 | 0.0009466 | True |
| A4 heap bplus(DRE) | 7 | 4 | 3 | 0.3333 | 4 | 0.2 | 1 | 0.00117 | True |

### sel_igualdade — ocupação (blocos)

| tabela | metodo | estrutura | momento | dados | overflow | indice | total | registros |
|---|---|---|---|---|---|---|---|---|
| Aluno | heap | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | bplus_DRE | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | hash_DRE | organizacao | carga | 2500 | 0 | 0 | 2500 | 20 000 |
| Aluno | heap_hashidx | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_hashidx | indice(DRE) | carga | 0 | 0 | 142 | 142 | - |
| Aluno | heap_bplusidx | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_bplusidx | indice(DRE) | carga | 0 | 0 | 20096 | 20096 | - |

![sel_igualdade_medido_estimado](completo/plots/sel_igualdade_medido_estimado.png) ![sel_igualdade_ocupacao](completo/plots/sel_igualdade_ocupacao.png)
