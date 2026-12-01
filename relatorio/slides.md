---
marp: true
paginate: true
title: Bancada de Teste de SBD — Avaliação 2
---

# Bancada de Teste de SBD
## Indexação e Processamento de Consultas — CDB 2026.2 / UFRJ

Kauã Gomes de Paiva da Costa · Emanuel Cardoso · Davi Richards Nascimento ·
Rodrigo Melo Dias · Ramon Silva Ramirez · Matheus de Sousa Oliveira

---

## O problema

- Comparar configurações do **Gerente de Armazenamento**: organização primária (Heap, B+, Hash),
  índices secundários, política de buffer, algoritmos de seleção e junção.
- Métrica: **blocos transferidos** entre um disco simulado e o buffer pool (+ seeks), não tempo.
- Cada resultado é comparado com o **modelo de custo do livro** (Silberschatz, cap. 15) e
  **validado contra o SQLite** (contagem + checksum): **580/580 pontos corretos**.

---

## Arquitetura — 4 camadas

```
src/bench     runner, gerador da base, modelo de custo, gráficos, referência SQLite
   ↓
src/executor  seleção A1–A6/hash, sort externo, BNL, INL, SMJ, hash join (MemoryBudget = M páginas)
   ↓
src/access    registro, slotted page, Heap, B+, Hash, índices secundários, catálogo
   ↓
src/storage   FileManager (disco simulado) + BufferManager (único que lê/grava blocos)
```

- Cada camada importa só a de baixo — verificado por teste de imports.
- Contratos congelados (`contracts.py`) + fakes → 6 pessoas em paralelo.

---

## Decisões-chave

| Decisão | Por quê |
|---|---|
| Bloco 4 KB, extents de 8, bloco 0 = cabeçalho | unidade fixa para contar transferências |
| Braço global: sequencial só se (fid, b−1) foi o último acesso | conta seeks entre estruturas |
| Buffer em áreas fixas (catálogo, índice, dados, trabalho) | varredura de dados não expulsa índice |
| LRU / MRU / FIFO / Clock + toss-immediate | comparar padrões de acesso (13.5.2) |
| B+ com ocupação mínima por **bytes** | registros de tamanho variável |
| Hash estático FNV-1a, nB = ⌈nr / (fr·0,8)⌉, overflow encadeado | enunciado: hashing estático |
| Índice secundário guarda chave primária sobre B+ | RIDs da B+ mudam em split (14.4.2) |

---

## Seleção: igualdade e faixa

![w:900](../results/completo/plots/sel_faixa_medido_estimado.png)

Igualdade: **hash primário 1** · hash sec. 2 · B+ 3 · varredura 1 022.
Faixa 50%: B+ primária **678** · varredura 1 022 · B+ secundária **10 047** (1 bloco por registro).

---

## Junções grande ⋈ grande (Aluno 20 mil ⋈ Inscrição 100 mil)

| Caso | BNL | SMJ | Hash |
|---|---:|---:|---:|
| a — sem ordem | **6 847** | 8 995 | 14 717 |
| b — uma ordenada | 8 527 | **5 004** | 13 172 |
| c — ambas ordenadas | 14 157 | **2 439** | 13 594 |

BNL e SMJ a ≤ 4% do livro. INL com externa ordenada: **2 445** (o buffer segura a raiz).

---

## Junções por caso e tamanho

![w:1100](../results/completo/plots/join_natural_juncao.png)

Pequena ⋈ grande: BNL (1 025). Grande ⋈ grande: SMJ nos casos b–d; INL só compensa com externa ordenada (caso c).

---

## Medido × estimado

![w:900](../results/completo/plots/join_unique_medido_estimado.png)

Hash join 1,2–2,8× o modelo: particiona mesmo quando cabe em memória e o teste
"a partição cabe?" usa o maior registro (conservador). INL abaixo do pior caso do livro.

---

## Políticas de buffer

![w:850](../results/completo/plots/politicas_buffer_hit_rate.png)

BNL: indiferente (6 847 em todas). Sondas repetidas: **MRU** vence
(INL 97 464 × 100 721; A6 50% 9 545 × 10 048).

---

## Tamanho de bloco e manutenção

![w:800](../results/completo/plots/block_size_juncao.png)

BNL com M = 10: 366 638 (2 KB) → 86 732 (4 KB) → **19 232 (8 KB)**.
Manutenção: dois índices secundários **mais que dobram** o custo (3 980 → 9 428).

---

## Recomendações

| Carga | Use |
|---|---|
| Igualdade pela chave | **Hash primário** |
| Faixa (1% ou 50%) | **B+ primária** no campo; secundário só se muito seletivo |
| Menor relação cabe em M − 2 | **BNL** |
| Grande ⋈ grande, entradas ordenadas | **SMJ** (br + bs) |
| Índice na interna + externa ordenada | **INL** |
| Sondas / varreduras > buffer | **MRU** |
| Pouca memória de trabalho | bloco de 8 KB |

---

## Lições do code review da IA

- 29 defeitos no código gerado por IA, 16 nos testes (`relatorio/relatorio_ia.md`).
- **Os piores davam resultado certo e custo errado**: Heap varria o arquivo a cada insert,
  rascunho de memória gravava no disco, SMJ relia o grupo por tupla (até 36×),
  índice gastava 1 página por chave (A6 em dobro).
- Só apareceram comparando **medido × estimado** — o SQLite não os vê.
- Revisão cruzada com teste por item do checklist 7.1 → 0 `xfail` na suíte final (915+ testes).

---

## Reprodução

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m src.bench.runner --perfil completo --exp todos
.venv/Scripts/python -m src.bench.plots results/completo --resumo results/RESUMO.md
```

Relatório técnico, relatório de IA e POST_MORTEM em `relatorio/` e na raiz.
