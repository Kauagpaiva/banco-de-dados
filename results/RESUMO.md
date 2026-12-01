# Resumo dos experimentos

Perfil completo regenerado em 30/11/2026 (E15/E17) após as correções da revisão cruzada (M1 rascunho sem I/O, M2 Heap, M5J SMJ e hash join determinístico, M8 referência única na folha). Todos os pontos validados contra o SQLite (contagem + checksum). 8 experimentos em paralelo (D-M12-6): transferências, seeks e hit rate são determinísticos; tempo_s é só indicativo.

## Visão geral

| experimento | pontos | repetições | ok_sqlite | \|dif_rel\| médio |
|---|---|---|---|---|
| block_size | 6 | 30 | 6/6 | 0.04183 |
| join_natural | 57 | 278 | 57/57 | 0.6212 |
| join_nonunique | 11 | 53 | 11/11 | 0.1112 |
| join_unique | 11 | 54 | 11/11 | 0.1467 |
| manutencao | 6 | 6 | 6/6 | - |
| politicas_buffer | 12 | 57 | 12/12 | 0.2275 |
| sel_faixa | 12 | 60 | 12/12 | 0.1055 |
| sel_igualdade | 6 | 42 | 6/6 | 0.1483 |

Colunas: `transf` = leituras + gravações medidas (média das repetições); `est_transf` = estimativa do modelo de custo; `dif_rel` = (medido − estimado) / estimado; `ok_sqlite` = saída igual à do SQLite (contagem + checksum).

## block_size

| rotulo | reps | transf | est_transf | dif_rel | seeks | hit_rate | tuplas_saida | tempo_s | ok_sqlite |
|---|---|---|---|---|---|---|---|---|---|
| selecao A1_linear sel=1.00% LRU B=2048 | 3 | 2 075 | 2 075 | 0 | 1 | 0 | 200 | 1.1 | True |
| selecao A1_linear sel=1.00% LRU B=4096 | 7 | 1 022 | 1 022 | 0 | 1 | 0 | 200 | 0.9345 | True |
| selecao A1_linear sel=1.00% LRU B=8192 | 7 | 507 | 507 | 0 | 1 | 0 | 200 | 0.8908 | True |
| juncao bnl caso_a heap ns=100000 MRU B=2048 | 3 | 366 638 | 372 854 | -0.01667 | 358 | 0.01667 | 100 000 | 153.5 | True |
| juncao bnl caso_a heap ns=100000 MRU B=4096 | 3 | 86 732 | 92 695 | -0.06433 | 180 | 0.06433 | 100 000 | 60.3 | True |
| juncao bnl caso_a heap ns=100000 MRU B=8192 | 7 | 19 232 | 23 170 | -0.17 | 90 | 0.17 | 100 000 | 28.7 | True |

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
| bnl caso_a heap nr=50 ns=2000 MRU | 7 | 82 | 82 | 0 | 2 | 0 | 2 000 | 0.07441 | True |
| smj caso_a heap nr=50 ns=2000 LRU | 3 | 249 | 246 | 0.01219 | 11 | 0.9254 | 2 000 | 0.3488 | True |
| hash caso_a heap nr=50 ns=2000 LRU | 3 | 374 | 82 | 3.6 | 84 | 0.926 | 2 000 | 0.3582 | True |
| bnl caso_b bplus(codigo) heap nr=50 ns=2000 MRU | 7 | 83 | 84 | -0.01191 | 2 | 0 | 2 000 | 0.06595 | True |
| smj caso_b bplus(codigo) heap nr=50 ns=2000 LRU | 3 | 244 | 242 | 0.008264 | 11 | 0.9246 | 2 000 | 0.3095 | True |
| hash caso_b bplus(codigo) heap nr=50 ns=2000 LRU | 3 | 375 | 84 | 3.5 | 84 | 0.9256 | 2 000 | 0.333 | True |
| bnl caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=2000 MRU | 7 | 109 | 111 | -0.01802 | 2 | 0 | 2 000 | 0.07182 | True |
| smj caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=2000 LRU | 7 | 109 | 111 | -0.01802 | 8 | 0 | 2 000 | 0.07556 | True |
| hash caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=2000 LRU | 3 | 403 | 111 | 2.6 | 42 | 0.9144 | 2 000 | 0.3273 | True |
| bnl caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=2000 MRU | 7 | 83 | 84 | -0.01191 | 2 | 0 | 2 000 | 0.07635 | True |
| smj caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=2000 LRU | 7 | 244 | 242 | 0.008264 | 11 | 0.9246 | 2 000 | 0.3229 | True |
| hash caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=2000 LRU | 3 | 375 | 84 | 3.5 | 84 | 0.9256 | 2 000 | 0.333 | True |
| bnl caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=2000 MRU | 7 | 82 | 82 | 0 | 2 | 0 | 2 000 | 0.09515 | True |
| smj caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=2000 LRU | 7 | 249 | 246 | 0.01219 | 11 | 0.9254 | 2 000 | 0.4267 | True |
| hash caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=2000 LRU | 7 | 374 | 82 | 3.6 | 84 | 0.926 | 2 000 | 0.3296 | True |
| inl caso_b heap bplus(codigo) nr=2000 ns=50 LRU | 7 | 84 | 4 079 | -0.9794 | 3 | 0.9862 | 2 000 | 0.6717 | True |
| inl caso_c bplus(cod_curso,NU) bplus(codigo) nr=2000 ns=50 LRU | 7 | 110 | 4 106 | -0.9732 | 9 | 0.982 | 2 000 | 0.5426 | True |
| inl caso_d heap bplus(cod_curso,NU) bplus(codigo) nr=2000 ns=50 LRU | 7 | 84 | 4 079 | -0.9794 | 3 | 0.9862 | 2 000 | 0.5891 | True |
| inl caso_e heap bplus(cod_curso,NU) hash(codigo) nr=2000 ns=50 LRU | 7 | 83 | 4 079 | -0.9797 | 6 | 0.9797 | 2 000 | 0.8303 | True |
| bnl caso_a heap nr=50 ns=20000 MRU | 3 | 1 025 | 1 025 | 0 | 2 | 0 | 20 000 | 1.3 | True |
| smj caso_a heap nr=50 ns=20000 LRU | 7 | 5 306 | 5 119 | 0.03653 | 2 037 | 0.9281 | 20 000 | 8.9 | True |
| hash caso_a heap nr=50 ns=20000 LRU | 3 | 3 869 | 3 107 | 0.2453 | 1 697 | 0.9064 | 20 000 | 4.6 | True |
| bnl caso_b bplus(codigo) heap nr=50 ns=20000 MRU | 3 | 1 026 | 1 027 | -0.000974 | 2 | 0 | 20 000 | 0.9597 | True |
| smj caso_b bplus(codigo) heap nr=50 ns=20000 LRU | 7 | 5 301 | 5 115 | 0.03636 | 2 037 | 0.9281 | 20 000 | 7.0 | True |
| hash caso_b bplus(codigo) heap nr=50 ns=20000 LRU | 7 | 3 870 | 3 113 | 0.2432 | 1 697 | 0.9064 | 20 000 | 3.5 | True |
| bnl caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=20000 MRU | 4 | 1 359 | 1 370 | -0.008029 | 2 | 0 | 20 000 | 0.6829 | True |
| smj caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=20000 LRU | 3 | 1 359 | 1 370 | -0.008029 | 8 | 0 | 20 000 | 0.8681 | True |
| hash caso_c bplus(codigo) bplus(cod_curso,NU) nr=50 ns=20000 LRU | 5 | 4 653 | 4 154 | 0.1201 | 1 942 | 0.8913 | 20 000 | 3.3 | True |
| bnl caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=20000 MRU | 7 | 1 026 | 1 027 | -0.000974 | 2 | 0 | 20 000 | 1.1 | True |
| smj caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=20000 LRU | 3 | 5 301 | 5 115 | 0.03636 | 2 037 | 0.9281 | 20 000 | 5.6 | True |
| hash caso_d bplus(codigo) heap bplus(cod_curso,NU) nr=50 ns=20000 LRU | 3 | 3 870 | 3 113 | 0.2432 | 1 697 | 0.9064 | 20 000 | 3.4 | True |
| bnl caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=20000 MRU | 7 | 1 025 | 1 025 | 0 | 2 | 0 | 20 000 | 0.9432 | True |
| smj caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=20000 LRU | 3 | 5 306 | 5 119 | 0.03653 | 2 037 | 0.9281 | 20 000 | 6.8 | True |
| hash caso_e heap hash(codigo) bplus(cod_curso,NU) nr=50 ns=20000 LRU | 7 | 3 869 | 3 107 | 0.2453 | 1 697 | 0.9064 | 20 000 | 3.9 | True |
| inl caso_b heap bplus(codigo) nr=20000 ns=50 LRU | 7 | 1 027 | 41 022 | -0.975 | 6 | 0.9832 | 20 000 | 5.0 | True |
| inl caso_c bplus(cod_curso,NU) bplus(codigo) nr=20000 ns=50 LRU | 3 | 1 360 | 41 365 | -0.9671 | 9 | 0.9778 | 20 000 | 5.4 | True |
| inl caso_d heap bplus(cod_curso,NU) bplus(codigo) nr=20000 ns=50 LRU | 3 | 1 027 | 41 022 | -0.975 | 6 | 0.9832 | 20 000 | 5.3 | True |
| inl caso_e heap bplus(cod_curso,NU) hash(codigo) nr=20000 ns=50 LRU | 3 | 1 026 | 41 022 | -0.975 | 5 | 0.975 | 20 000 | 7.5 | True |
| bnl caso_a heap nr=20000 ns=100000 MRU | 7 | 6 847 | 6 847 | 0 | 12 | 0 | 100 000 | 6.9 | True |
| smj caso_a heap nr=20000 ns=100000 LRU | 3 | 8 995 | 8 685 | 0.03569 | 4 407 | 0.9786 | 100 000 | 33.9 | True |
| hash caso_a heap nr=20000 ns=100000 LRU | 7 | 14 717 | 5 235 | 1.8 | 10 433 | 0.9823 | 100 000 | 94.4 | True |
| bnl caso_b bplus(DRE) heap nr=20000 ns=100000 MRU | 7 | 8 527 | 8 563 | -0.004204 | 12 | 0 | 100 000 | 4.2 | True |
| smj caso_b bplus(DRE) heap nr=20000 ns=100000 LRU | 3 | 5 004 | 4 883 | 0.02478 | 2 684 | 0.9831 | 100 000 | 22.1 | True |
| hash caso_b bplus(DRE) heap nr=20000 ns=100000 LRU | 3 | 13 172 | 6 093 | 1.2 | 7 739 | 0.9737 | 100 000 | 24.0 | True |
| bnl caso_c bplus(DRE) bplus(DRE,NU) nr=20000 ns=100000 MRU | 3 | 14 157 | 14 225 | -0.00478 | 20 | 0 | 100 000 | 5.1 | True |
| smj caso_c bplus(DRE) bplus(DRE,NU) nr=20000 ns=100000 LRU | 3 | 2 439 | 2 453 | -0.005707 | 2 273 | 0 | 100 000 | 1.8 | True |
| hash caso_c bplus(DRE) bplus(DRE,NU) nr=20000 ns=100000 LRU | 7 | 13 594 | 7 395 | 0.8383 | 7 821 | 0.972 | 100 000 | 21.3 | True |
| bnl caso_d bplus(DRE) heap bplus(DRE,NU) nr=20000 ns=100000 MRU | 3 | 8 527 | 8 563 | -0.004204 | 12 | 0 | 100 000 | 3.2 | True |
| smj caso_d bplus(DRE) heap bplus(DRE,NU) nr=20000 ns=100000 LRU | 7 | 5 004 | 4 883 | 0.02478 | 2 684 | 0.9831 | 100 000 | 15.5 | True |
| hash caso_d bplus(DRE) heap bplus(DRE,NU) nr=20000 ns=100000 LRU | 3 | 13 172 | 6 093 | 1.2 | 7 739 | 0.9737 | 100 000 | 17.1 | True |
| bnl caso_e heap hash(DRE) bplus(DRE,NU) nr=20000 ns=100000 MRU | 3 | 6 847 | 6 847 | 0 | 12 | 0 | 100 000 | 2.5 | True |
| smj caso_e heap hash(DRE) bplus(DRE,NU) nr=20000 ns=100000 LRU | 7 | 8 995 | 8 685 | 0.03569 | 4 407 | 0.9786 | 100 000 | 16.1 | True |
| hash caso_e heap hash(DRE) bplus(DRE,NU) nr=20000 ns=100000 LRU | 3 | 14 717 | 5 235 | 1.8 | 10 433 | 0.9823 | 100 000 | 49.1 | True |
| inl caso_b heap bplus(DRE) nr=100000 ns=20000 LRU | 3 | 100 721 | 300 715 | -0.6651 | 100 721 | 0.7486 | 100 000 | 15.6 | True |
| inl caso_c bplus(DRE,NU) bplus(DRE) nr=100000 ns=20000 LRU | 3 | 2 445 | 301 145 | -0.9919 | 2 277 | 0.9939 | 100 000 | 13.2 | True |
| inl caso_d heap bplus(DRE,NU) bplus(DRE) nr=100000 ns=20000 LRU | 3 | 100 721 | 300 715 | -0.6651 | 100 721 | 0.7486 | 100 000 | 15.1 | True |
| inl caso_e heap bplus(DRE,NU) hash(DRE) nr=100000 ns=20000 LRU | 3 | 137 446 | 200 715 | -0.3152 | 137 446 | 0.3241 | 100 000 | 46.9 | True |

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
| bnl caso_a MRU | 7 | 2 825 | 2 838 | -0.004581 | 4 | 0 | 71 828 | 2.9 | True |
| smj caso_a LRU | 7 | 6 257 | 7 650 | -0.1821 | 2 417 | 0.9324 | 71 828 | 11.3 | True |
| hash caso_a LRU | 3 | 5 481 | 4 634 | 0.1828 | 2 270 | 0.9014 | 71 828 | 6.4 | True |
| bnl caso_d bplus(prof_orientador,NU) MRU | 3 | 2 825 | 2 838 | -0.004581 | 4 | 0 | 71 828 | 1.9 | True |
| smj caso_d bplus(prof_orientador,NU) LRU | 3 | 6 257 | 7 650 | -0.1821 | 2 417 | 0.9324 | 71 828 | 9.1 | True |
| hash caso_d bplus(prof_orientador,NU) LRU | 7 | 5 481 | 4 634 | 0.1828 | 2 270 | 0.9014 | 71 828 | 5.1 | True |
| bnl caso_e bplus(professor,NU) bplus(prof_orientador,NU) MRU | 7 | 2 825 | 2 838 | -0.004581 | 4 | 0 | 71 828 | 1.7 | True |
| smj caso_e bplus(professor,NU) bplus(prof_orientador,NU) LRU | 7 | 6 257 | 7 650 | -0.1821 | 2 417 | 0.9324 | 71 828 | 7.3 | True |
| hash caso_e bplus(professor,NU) bplus(prof_orientador,NU) LRU | 3 | 5 481 | 4 634 | 0.1828 | 2 270 | 0.9014 | 71 828 | 4.7 | True |
| inl caso_d bplus(prof_orientador,NU) LRU | 3 | 82 987 | 88 050 | -0.0575 | 78 310 | 0.744 | 71 828 | 30.0 | True |
| inl caso_e bplus(professor,NU) bplus(prof_orientador,NU) LRU | 3 | 82 987 | 88 050 | -0.0575 | 78 310 | 0.744 | 71 828 | 31.1 | True |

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
| bnl caso_a MRU | 3 | 8 514 | 8 550 | -0.004211 | 12 | 0 | 20 000 | 6.1 | True |
| smj caso_a LRU | 3 | 9 240 | 10 050 | -0.0806 | 4 575 | 0.9357 | 20 000 | 16.3 | True |
| hash caso_a LRU | 3 | 7 740 | 6 074 | 0.2743 | 4 306 | 0.8994 | 20 000 | 8.8 | True |
| bnl caso_d hash(CPF) MRU | 7 | 8 514 | 8 550 | -0.004211 | 12 | 0 | 20 000 | 5.0 | True |
| smj caso_d hash(CPF) LRU | 3 | 9 240 | 10 050 | -0.0806 | 4 575 | 0.9357 | 20 000 | 9.6 | True |
| hash caso_d hash(CPF) LRU | 3 | 7 740 | 6 074 | 0.2743 | 4 306 | 0.8994 | 20 000 | 6.3 | True |
| bnl caso_e hash(CPF) MRU | 4 | 8 514 | 8 550 | -0.004211 | 12 | 0 | 20 000 | 4.9 | True |
| smj caso_e hash(CPF) LRU | 7 | 9 240 | 10 050 | -0.0806 | 4 575 | 0.9357 | 20 000 | 11.7 | True |
| hash caso_e hash(CPF) LRU | 7 | 7 740 | 6 074 | 0.2743 | 4 306 | 0.8994 | 20 000 | 7.3 | True |
| inl caso_d hash(CPF) LRU | 7 | 29 776 | 40 702 | -0.2684 | 29 776 | 0.7055 | 20 000 | 34.8 | True |
| inl caso_e hash(CPF) LRU | 7 | 29 776 | 40 702 | -0.2684 | 29 776 | 0.7055 | 20 000 | 32.0 | True |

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
| heap nr=20000 | 1 | 3 980 | - | - | 3 746 | 0.5025 | 1 000 | 2.3 | True |
| bplus(DRE) nr=20000 | 1 | 4 007 | - | - | 3 840 | 0.8457 | 1 000 | 2.3 | True |
| hash(DRE) nr=20000 | 1 | 4 000 | - | - | 3 989 | 0.75 | 1 000 | 2.5 | True |
| heap hash(CPF)+bplus(CR,NU) nr=20000 | 1 | 9 428 | - | - | 9 277 | 0.7554 | 1 000 | 8.9 | True |
| bplus(DRE,NU) nr=100000 | 1 | 4 557 | - | - | 4 318 | 0.965 | 5 000 | 6.1 | True |
| hash(DRE,NU) nr=100000 | 1 | 4 549 | - | - | 4 251 | 0.9328 | 5 000 | 11.6 | True |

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
| Aluno | heap_hashCPF_bplusCR | indice(CR) | carga | 0 | 0 | 129 | 129 | - |
| Aluno | heap_hashCPF_bplusCR | organizacao | antes_manutencao | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_hashCPF_bplusCR | indice(CPF) | antes_manutencao | 0 | 0 | 150 | 150 | - |
| Aluno | heap_hashCPF_bplusCR | indice(CR) | antes_manutencao | 0 | 0 | 129 | 129 | - |
| Aluno | heap_hashCPF_bplusCR | organizacao | depois_manutencao | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_hashCPF_bplusCR | indice(CPF) | depois_manutencao | 0 | 0 | 171 | 171 | - |
| Aluno | heap_hashCPF_bplusCR | indice(CR) | depois_manutencao | 0 | 0 | 129 | 129 | - |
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
| juncao bnl caso_a heap nr=20000 ns=100000 LRU | 3 | 6 847 | 6 847 | 0 | 12 | 0 | 100 000 | 7.7 | True |
| juncao bnl caso_a heap nr=20000 ns=100000 MRU | 7 | 6 847 | 6 847 | 0 | 12 | 0 | 100 000 | 6.4 | True |
| juncao bnl caso_a heap nr=20000 ns=100000 FIFO | 3 | 6 847 | 6 847 | 0 | 12 | 0 | 100 000 | 6.5 | True |
| juncao bnl caso_a heap nr=20000 ns=100000 CLOCK | 7 | 6 847 | 6 847 | 0 | 12 | 0 | 100 000 | 5.3 | True |
| juncao inl caso_b bplus(DRE) nr=100000 ns=20000 LRU | 3 | 100 721 | 300 715 | -0.6651 | 100 721 | 0.7486 | 100 000 | 38.0 | True |
| juncao inl caso_b bplus(DRE) nr=100000 ns=20000 MRU | 7 | 97 464 | 300 715 | -0.6759 | 97 464 | 0.7568 | 100 000 | 36.6 | True |
| juncao inl caso_b bplus(DRE) nr=100000 ns=20000 FIFO | 7 | 100 721 | 300 715 | -0.6651 | 100 721 | 0.7486 | 100 000 | 33.9 | True |
| juncao inl caso_b bplus(DRE) nr=100000 ns=20000 CLOCK | 3 | 100 721 | 300 715 | -0.6651 | 100 721 | 0.7486 | 100 000 | 32.2 | True |
| selecao A6 bplus(CR,NU) nr=20000 sel=50.00% LRU | 7 | 10 048 | 10 002 | 0.004599 | 10 048 | 0.001689 | 10 000 | 1.3 | True |
| selecao A6 bplus(CR,NU) nr=20000 sel=50.00% MRU | 3 | 9 545 | 10 002 | -0.04569 | 9 545 | 0.05166 | 10 000 | 1.1 | True |
| selecao A6 bplus(CR,NU) nr=20000 sel=50.00% FIFO | 3 | 10 048 | 10 002 | 0.004599 | 10 048 | 0.001689 | 10 000 | 1.2 | True |
| selecao A6 bplus(CR,NU) nr=20000 sel=50.00% CLOCK | 4 | 10 048 | 10 002 | 0.004599 | 10 048 | 0.001689 | 10 000 | 1.5 | True |

### politicas_buffer — ocupação (blocos)

| tabela | metodo | estrutura | momento | dados | overflow | indice | total | registros |
|---|---|---|---|---|---|---|---|---|
| Aluno | heap | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Inscricao_Aluno_Turma | heap | organizacao | carga | 715 | 0 | 0 | 715 | 100 000 |
| Aluno | Aluno_bplus | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | heap_bplusidx_CR | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_bplusidx_CR | indice(CR) | carga | 0 | 0 | 129 | 129 | - |

![politicas_buffer_hit_rate](completo/plots/politicas_buffer_hit_rate.png) ![politicas_buffer_juncao](completo/plots/politicas_buffer_juncao.png) ![politicas_buffer_medido_estimado](completo/plots/politicas_buffer_medido_estimado.png) ![politicas_buffer_ocupacao](completo/plots/politicas_buffer_ocupacao.png)

## sel_faixa

| rotulo | reps | transf | est_transf | dif_rel | seeks | hit_rate | tuplas_saida | tempo_s | ok_sqlite |
|---|---|---|---|---|---|---|---|---|---|
| A1_linear heap sel=1.00% | 7 | 1 022 | 1 022 | 0 | 1 | 0 | 200 | 0.9345 | True |
| A5 bplus(CR,NU) sel=1.00% | 7 | 16 | 17 | -0.05882 | 3 | 0.05882 | 200 | 0.01204 | True |
| A6 heap bplus(CR,NU) sel=1.00% | 3 | 202 | 202 | 0 | 202 | 0.009804 | 200 | 0.03144 | True |
| A1_linear heap sel=50.00% | 7 | 1 022 | 1 022 | 0 | 1 | 0 | 10 000 | 1.1 | True |
| A5 bplus(CR,NU) sel=50.00% | 3 | 678 | 685 | -0.01022 | 1 | 0 | 10 000 | 0.9897 | True |
| A6 heap bplus(CR,NU) sel=50.00% | 3 | 10 047 | 10 002 | 0.004499 | 10 047 | 0.001788 | 10 000 | 1.8 | True |
| A1_linear heap sel=1.00% #2 | 7 | 1 022 | 1 022 | 0 | 1 | 0 | 200 | 1.2 | True |
| A5 bplus(DRE) sel=1.00% | 3 | 16 | 17 | -0.05882 | 3 | 0.05882 | 200 | 0.01129 | True |
| A6 heap bplus(DRE) sel=1.00% | 3 | 92 | 202 | -0.5446 | 92 | 0.549 | 200 | 0.02032 | True |
| A1_linear heap sel=50.00% #2 | 3 | 1 022 | 1 022 | 0 | 1 | 0 | 10 000 | 0.8791 | True |
| A5 bplus(DRE) sel=50.00% | 7 | 654 | 657 | -0.004566 | 3 | 0.001527 | 10 000 | 0.4709 | True |
| A6 heap bplus(DRE) sel=50.00% | 7 | 4 150 | 10 002 | -0.5851 | 4 150 | 0.5869 | 10 000 | 1.1 | True |

### sel_faixa — ocupação (blocos)

| tabela | metodo | estrutura | momento | dados | overflow | indice | total | registros |
|---|---|---|---|---|---|---|---|---|
| Aluno | heap | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | bplus_CR | organizacao | carga | 1354 | 0 | 10 | 1364 | 20 000 |
| Aluno | heap_bplusidx_CR | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_bplusidx_CR | indice(CR) | carga | 0 | 0 | 129 | 129 | - |
| Aluno | bplus_DRE | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | heap_bplusidx_DRE | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_bplusidx_DRE | indice(DRE) | carga | 0 | 0 | 96 | 96 | - |

![sel_faixa_medido_estimado](completo/plots/sel_faixa_medido_estimado.png) ![sel_faixa_ocupacao](completo/plots/sel_faixa_ocupacao.png)

## sel_igualdade

| rotulo | reps | transf | est_transf | dif_rel | seeks | hit_rate | tuplas_saida | tempo_s | ok_sqlite |
|---|---|---|---|---|---|---|---|---|---|
| A1_linear heap | 7 | 1 022 | 1 022 | 0 | 1 | 0 | 1 | 0.9583 | True |
| A1_chave heap | 7 | 163 | 511 | -0.681 | 1 | 0 | 1 | 0.156 | True |
| A2 bplus(DRE) | 7 | 3 | 3 | 0 | 3 | 0.25 | 1 | 0.000559 | True |
| HASH_PRIM hash(DRE) | 7 | 1 | 1 | 0 | 1 | 0.5 | 1 | 0.000316 | True |
| HASH_SEC heap hash(DRE) | 7 | 2 | 2.5 | -0.2085 | 2 | 0 | 1 | 0.0009939 | True |
| A4 heap bplus(DRE) | 7 | 3 | 3 | 0 | 3 | 0.25 | 1 | 0.0003533 | True |

### sel_igualdade — ocupação (blocos)

| tabela | metodo | estrutura | momento | dados | overflow | indice | total | registros |
|---|---|---|---|---|---|---|---|---|
| Aluno | heap | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | bplus_DRE | organizacao | carga | 1302 | 0 | 6 | 1308 | 20 000 |
| Aluno | hash_DRE | organizacao | carga | 2500 | 0 | 0 | 2500 | 20 000 |
| Aluno | heap_hashidx | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_hashidx | indice(DRE) | carga | 0 | 0 | 142 | 142 | - |
| Aluno | heap_bplusidx | organizacao | carga | 1022 | 0 | 0 | 1022 | 20 000 |
| Aluno | heap_bplusidx | indice(DRE) | carga | 0 | 0 | 96 | 96 | - |

![sel_igualdade_medido_estimado](completo/plots/sel_igualdade_medido_estimado.png) ![sel_igualdade_ocupacao](completo/plots/sel_igualdade_ocupacao.png)
