# RC — Code review cruzado

- **Dono:** todos (ver `PROGRESS.md`) · **Fase:** 2 · **Branch:** `mod/RC-review`
- Escopo, arquivos e dependências: `docs/MODULOS.md` › `### RC`

## Etapas
| Etapa | Descrição | Status |
|---|---|---|
| E15 | Cada pessoa revisa o módulo indicado em MODULOS.md | concluída (P5→M1, P1→M2; M3/M4/M5/M5J revisados pelo P1 a pedido do grupo) |

## Pedidos de mudança de contrato
<!-- descreva aqui; o líder (M0) decide e altera via PR -->

## Notas de handoff
<!-- ### Exx — AAAA-MM-DD  (≤ 8 linhas: feito, decisões, pendências, próximo passo se WIP) -->
### E15 (P5 → M1) — 2026-11-28
- `tests/revisao/test_rc_m1_p5.py`: 15 testes (10 comprovam itens, 5 xfail strict = 2 defeitos do M1).
- Achados em `ia_log/code_review/M1.md` › "Checklist 7.1 — [RC por P5]": lista livre O(n) (`pop(0)`/`insert(0)`) e prefetch que expulsa o que acabou de ler.
- Correção é do P1 (`fix(E15)`); ao corrigir, o xfail vira XPASS e a suíte falha → remover o marcador.
- Pendente na E15: revisões de P2 (M3), P3 (M4) e P4 (M5/M5J).
### E15 (P1 → M2) — 2026-11-29
- `tests/revisao/test_rc_m2_p1.py`: 13 testes (9 comprovam itens, 4 xfail strict = 4 defeitos do M2).
- Achados em `ia_log/code_review/M2.md` › "Checklist 7.1 — [RC por P1]": insert do Heap varre todos os blocos (carga O(n·b)); lista de blocos no cabeçalho estoura o bloco 0; SlottedPage decodifica a página inteira a cada operação; `ArquivoTemporario.close` faz `flush_all`.
- Correção é do P2 (`fix(E15)`); ao corrigir, remover o marcador xfail. Corrigir o insert do Heap muda I/O medido de cargas → antes da matriz final do M12.
### E15 (P1 → M3, M4, M5, M5J) — 2026-11-30
- Feito pelo P1 no lugar de P2/P3/P4 (pedido do grupo). `tests/revisao/test_rc_m3_m4_m5.py`: 12 testes, nenhum defeito novo nos itens 7.1.
- Defeitos de eficiência do M5J (SMJ) e M8 apontados pela integração/M12 foram corrigidos na E15 (logs [E15] em M5J.md/M8.md).
- Todos os `ia_log/code_review/Mx.md` revisados têm "Checklist 7.1". E15 concluída.
