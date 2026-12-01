# Bancada de Teste de SBD — Avaliação 2 (CDB 2026.2 / UFRJ)

Bancada em Python que mede **blocos transferidos entre disco simulado e buffer pool** para
comparar configurações do Gerente de Armazenamento (organização primária, índices, política de
buffer, algoritmos de seleção e junção).

## Arquitetura (4 camadas)
`src/bench` → `src/executor` → `src/access` → `src/storage` (+ `src/common`, livre).
Cada camada importa só a imediatamente inferior; verificado por `tests/test_arquitetura.py`.

## Como rodar (Windows)
```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pytest -q              # suíte rápida
.venv/Scripts/python -m pytest -q -m stress    # testes de estresse
```
Linux/macOS: troque `.venv/Scripts/python` por `.venv/bin/python`.

## Reproduzir os resultados do zero
A base é **gerada automaticamente** pelo runner (gerador determinístico, semente em `config/base.yaml`) e
exportada para o SQLite de referência; cada ponto é conferido contra o SQLite (contagem + checksum).
```bash
# 1) gerar a base + rodar todos os experimentos (perfil completo, ~1–3 h em sequência)
.venv/Scripts/python -m src.bench.runner --perfil completo --exp todos
#    (perfis menores: --perfil teste | medio; um experimento: --exp config/experimentos/sel_faixa.yaml)
# 2) mover os CSVs para a pasta do perfil e gerar gráficos + resumo
mkdir -p results/completo && mv results/*.csv results/completo/
.venv/Scripts/python -m src.bench.plots results/completo --resumo results/RESUMO.md
```
Os números de `results/completo/` foram gerados assim (8 experimentos em paralelo, cada um com a sua
pasta de dados; ver `docs/decisoes/M12.md`, D-M12-6). Transferências, seeks e hit rate são determinísticos;
só `tempo_s` varia com a máquina.

## Documentos da entrega
- `relatorio/relatorio_tecnico.md` — relatório técnico (arquitetura, decisões, metodologia, resultados, recomendações)
- `relatorio/relatorio_ia.md` + `POST_MORTEM.md` — relatório de uso de IA e post-mortem
- `relatorio/slides.md` — slides (Marp)

## Configuração
`config/base.yaml` (bloco, buffer e áreas, políticas, hash, B+, perfis de volume).
No código: `from src.common.config import load_config; cfg = load_config("teste", {"buffer.policy": "MRU"})`.

## Pastas
- `config/` parâmetros e experimentos · `src/` código · `tests/` testes
- `data/` bases geradas (fora do git) · `results/` CSVs e gráficos
- `docs/` plano, interfaces, decisões, referência do livro · `ia_log/` prompts e code review
- `relatorio/` relatórios e slides
