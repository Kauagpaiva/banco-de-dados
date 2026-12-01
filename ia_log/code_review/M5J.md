# Code review — M5J (Sort-merge join + partition-hash join)

> Revisão técnica realizada sobre os arquivos integrados à `main`.
> Escopo: implementação, gerenciamento de memória, arquivos temporários, tratamento de valores nulos, duplicatas e testes.
> Os achados abaixo são de auto-revisão, não de revisão cruzada por outro integrante.

## 1. Arquivos analisados

- `src/executor/join_hash.py`
- `src/executor/join_smj.py`
- `tests/test_join_smj_hash.py`

## 2. Achados — Sort-Merge Join

### [Auto-revisão] SMJ-01 — Dependência indevida de módulo de testes

**Arquivo:** `src/executor/join_smj.py`

Foi identificada a importação:

```python
from tests.conftest import ctx
```

O módulo de produção não deve depender de fixtures ou arquivos da suíte de testes. Essa importação é desnecessária para a implementação e pode causar problemas quando o executor for utilizado fora do ambiente de testes.

**Recomendação:** remover a importação e manter as dependências de produção restritas aos módulos de `src`.

**Prioridade:** alta.

### [Auto-revisão] SMJ-02 — Documentação não corresponde integralmente à implementação

**Arquivo:** `src/executor/join_smj.py`

A documentação inicial menciona duas otimizações:

- Pular a ordenação quando a relação já possui ordem disponível por `find_ordered`.
- Utilizar fallback BNL para grupos maiores que a memória disponível.

Na implementação examinada, as duas relações são sempre ordenadas com `external_sort`, e os grupos de chaves iguais são armazenados em arquivos temporários.

**Recomendação:** implementar as otimizações prometidas ou atualizar a documentação para descrever o comportamento real.

**Prioridade:** média.

### [Auto-revisão] SMJ-03 — Possível vazamento de temporário durante coleta de grupos

**Arquivo:** `src/executor/join_smj.py`

Na função `_merge`, o grupo de R é criado antes do grupo de S. O bloco `try/finally` responsável pela exclusão dos dois grupos começa somente depois da criação de ambos.

Se a coleta do grupo de S falhar, o temporário de R poderá não ser excluído.

**Recomendação:** ampliar a proteção com `try/finally` para cobrir também a criação e coleta dos dois grupos.

**Teste recomendado:** simular uma falha durante a coleta do grupo de S e verificar se o temporário de R foi excluído.

**Prioridade:** média.

## 3. Achados — Partition-Hash Join

### [Auto-revisão] HASH-01 — Limite de partições na chamada inicial

**Arquivo:** `src/executor/join_hash.py`

Na função `_hash`, a quantidade inicial de partições é definida a partir de `nh` quando esse argumento é fornecido:

```python
quantidade = nh or min(
    mb.M - 1,
    ...
)
```

Diferentemente do cálculo recursivo, essa expressão não limita explicitamente `nh` a `M - 1`.

Assim, uma chamada com valor elevado de `nh` pode criar mais arquivos temporários do que o orçamento de memória sugere.

**Recomendação:** aplicar o mesmo limite utilizado no particionamento recursivo.

**Teste recomendado:** utilizar `M=3` e um `nh` muito elevado, verificando a quantidade de arquivos de partição criados.

**Prioridade:** alta.

### [Auto-revisão] HASH-02 — Falha parcial na criação de partições

**Arquivo:** `src/executor/join_hash.py`

A função `_criar_particoes` cria os arquivos temporários em sequência. Se a criação de um arquivo falhar no meio do processo, os arquivos já criados podem permanecer sem limpeza, pois a proteção de `_particionar` começa depois da chamada a `_criar_particoes`.

**Recomendação:** proteger também a etapa de criação e excluir os arquivos já criados em caso de falha.

**Teste recomendado:** simular uma falha na criação de uma partição intermediária e verificar a exclusão dos arquivos anteriores.

**Prioridade:** média.

## 4. Aspectos positivos identificados

### Sort-Merge Join

- Ordenação externa das relações antes da intercalação.
- Tratamento de chaves nulas.
- Preservação de combinações envolvendo chaves duplicadas.
- Armazenamento dos grupos em arquivos temporários, evitando manter grupos inteiros na memória.
- Exclusão dos arquivos temporários ao finalizar o processamento.
- Uso de `try/finally` para proteger a limpeza durante o processamento dos grupos.

### Partition-Hash Join

- Particionamento das duas relações com a mesma função de distribuição.
- Construção da tabela hash sobre a menor partição.
- Tratamento de chaves nulas.
- Tratamento de colisões por meio de listas de registros.
- Particionamento recursivo.
- Fallback para nested-loop em situações de skew.
- Controle de reservas de memória por `MemoryBudget`.
- Limpeza de partições temporárias em blocos `finally`.

## 5. Testes e validação

Resultados registrados durante o desenvolvimento:

| Validação | Resultado |
|---|---:|
| Testes específicos do M5J | 15 passed |
| Suíte completa | 449 passed |
| Testes esperadamente falhos | 70 xfailed |


### [E15] Correções (feitas pelo P1, a pedido do grupo) — SMJ e hash join
- **SMJ importava `tests.conftest` em código de produção** — src/executor/join_smj.py:22 (`from tests.conftest import ctx`) | Categoria: outro (arquitetura). Detectado em revisão. Removido.
- **SMJ medido até 36× o estimado** — src/executor/join_smj.py (`_coletar_grupo`/`_merge`) | Categoria: memória da junção / eficiência. Detectado por `test_smj_dentro_de_20pct` (M10) e `results/RESUMO.md` (M12). Código bruto (tag raw-E12): cada grupo de chave copiado para 2 TempFiles e `for rec_r ...: for bloco_s in grupo_s.scan_blocos()` relia o grupo de s por tupla de r; o `MemoryBudget` não era usado; B+ já ordenada era reordenada. Correção: grupo de s nas M−2 páginas de trabalho (contabilizado no `MemoryBudget`), fallback BNL por lotes de r só quando o grupo não cabe; entrada B+ ordenada pela chave lida por `find_ordered` (coerente com `custo_smj(ordenado_r/s)`). Medido agora dentro de 20% (asserção no lugar do xfail).
- **Hash join não reprodutível** — src/executor/join_hash.py:`_hash_particao` | Categoria: outro. Detectado no M12 (transferências variando entre execuções com chave str). Código bruto: `hash((nivel, chave)) % nh` (aleatorizado por PYTHONHASHSEED). Correção: FNV-1a 64 sobre `repr((nivel, chave))`.

## Checklist 7.1 — [RC por P1] (E15, 2026-11-30; no lugar de P4, a pedido do grupo)
Testes: `tests/revisao/test_rc_m3_m4_m5.py` (+ `test_rc_m1_p5.py`/`test_rc_m2_p1.py` para itens gerais). Teste normal = item comprovado.

| # | Item | Resultado | Teste que comprova |
|---|---|---|---|
| 1 | Blocos fora do BM | OK (executor só usa organizações/TempFile/contexto) | `tests/test_arquitetura.py`, `test_item1_*` |
| 2 | Pin/dirty | OK: nenhuma página pinada após junções/sort | `test_m5_item6_*` (assert_no_pins) |
| 3 | Busca binária sobre registros | OK: A2/A3/A5 descem a B+ (sem arquivo sequencial ordenado); leitura = altura+1 | `test_m3_m5_item3_igualdade_na_b_mais_le_so_o_caminho` |
| 4/5 | B+ / hash | N/A (M3/M4) | — |
| 6 | Estruturas Python ≤ M páginas | OK: BNL/SMJ/hash join e sort com M=3 e um grupo de chave de 400×300 pares (≫ M); `MemoryBudget` lança se exceder; resultado = produto ingênuo | `test_m5_item6_juncoes_com_M_minimo_e_grupo_grande[bnl|smj|hash]`, `test_m5_item6_sort_com_M_3` |
| 7 | Offsets | N/A (executor não lê bytes de página) | — |
| 8 | Eficiência | M5: OK. M5J: SMJ relia o grupo de s por tupla de r e importava `tests.conftest` — **corrigidos na E15** (ver entrada [E15] acima); `src/` não importa `tests` | `test_item_src_nao_importa_tests`, `test_smj_dentro_de_20pct` |
- **HASH-01 e HASH-02 corrigidos (E15, pelo P1):** `quantidade = min(nh, M−1)` também quando `nh` é informado (teste `test_hash_limita_quantidade_particoes` agora confere ≤ M−1 partições no 1º nível); `_criar_particoes` apaga os temporários já criados se a criação falhar no meio. SMJ-03 deixou de existir com a reescrita do merge (sem temporário por grupo; o de transbordo é apagado em `finally`).
