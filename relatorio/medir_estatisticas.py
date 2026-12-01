"""Diagnóstico E18: cargas isoladas, sem repetir a matriz de consultas.

Execute na raiz: python -m relatorio.medir_estatisticas
Saídas em results/diagnostico_m13/. Não altera CSVs experimentais existentes.
"""
from __future__ import annotations

import csv
import json
import tempfile
from dataclasses import asdict
from pathlib import Path

from src.access.record import RecordCodec
from src.bench import datagen, loader, runner
from src.common.config import load_config
from src.executor.fachada import ESQUEMAS, criar_contexto

OUT = Path("results/diagnostico_m13")
PERFIL = "completo"


def registros():
    cfg = load_config(PERFIL)
    rows = []
    for nome, esq in ESQUEMAS.items():
        codec = RecordCodec(esq)
        n = soma = maior = 0
        menor = None
        for rec in datagen.gerar_tabela(cfg, nome):
            l = len(codec.encode(rec))
            n += 1
            soma += l
            menor = l if menor is None else min(menor, l)
            maior = max(maior, l)
        rows.append(dict(tabela=nome, nr=n, bytes_total=soma,
                         min_bytes=menor, max_observado_bytes=maior,
                         media_bytes=soma/n if n else 0))
    with (OUT / "registros.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def arquivos(ctx, pasta, B):
    # Diagnóstico externo à medição: usa os cabeçalhos do FileManager.
    # Cada .dat tem bloco 0 + os blocos reservados; verifica também st_size.
    ctx.bm.flush_all()
    fm = ctx._fm
    rows = []
    for p in sorted(pasta.glob("*.dat")):
        nome = p.stem
        fid = fm.fid_de(nome)
        abriu = fid is None
        if abriu:
            fid = fm.open(nome)
        try:
            h = fm.header(fid)
            ativos = h["proximo"] - 1 - h["num_livres"]
            reservados = 1 + h["num_alocados"]
            assert p.stat().st_size == B * reservados, p
            rows.append(dict(arquivo=p.name, tipo=h["tipo_org"],
                             ativos=ativos, livres=h["num_livres"],
                             extents=h["extents"], reservados_incl_header=reservados,
                             bytes_reservados=p.stat().st_size))
        finally:
            if abriu:
                fm.close(fid)
    return rows


def instantaneo(ctx, pasta, cfg, nome, am, fase):
    info = runner.info_tabela(ctx, nome, am)
    cat = ctx.catalog.tabela(nome)
    indices = []
    for i in info.indices:
        obj = am.tabela if i.primario else am.indices[i.campo]
        dados = dict(campo=i.campo, tipo=i.tipo, primario=i.primario,
                     altura=i.altura, fanout=obj.fanout() if hasattr(obj, "fanout") else None,
                     blocos=i.num_blocks)
        if hasattr(obj, "estatisticas"):
            dados["hash"] = obj.estatisticas()
        indices.append(dados)
    return dict(fase=fase, nr=info.nr, br=info.br, fr=info.fr,
                tam_registro=cat.tam_registro, V=cat.V, indices=indices,
                ocupacao=runner.ocupacoes(nome, am),
                arquivos=arquivos(ctx, pasta, cfg.block_size))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    registros()
    tarefas = {}
    for path in sorted(Path("config/experimentos").glob("*.yaml")):
        if path.name.startswith("_"):
            continue
        exp = runner.carregar_experimento(path, PERFIL)
        for p in runner.expandir_pontos(exp):
            over = dict(p["overrides"])
            # A campanha configura as áreas de buffer nos overrides; M identifica
            # a memória de trabalho. A carga diagnóstica preserva esses overrides.
            for nome, metodo in runner._tabelas_do_ponto(p):
                frac = p.get("frac") if p["operacao"] == "manutencao" else None
                k = (nome, metodo, json.dumps(over, sort_keys=True), frac)
                tarefas.setdefault(k, set()).add(path.stem)
    with (OUT / "fisico.jsonl").open("w", encoding="utf-8") as f:
        for j, ((nome, metodo, over_json, frac), exps) in enumerate(tarefas.items(), 1):
            cfg = load_config(PERFIL, overrides=json.loads(over_json))
            with tempfile.TemporaryDirectory(prefix="m13-") as tmp:
                pasta = Path(tmp)
                ctx = criar_contexto(cfg, pasta)
                try:
                    am = loader.carregar(ctx, nome, metodo)
                    dados = dict(tabela=nome, metodo=asdict(metodo),
                                 experimentos=sorted(exps), overrides=json.loads(over_json),
                                 block_size=cfg.block_size,
                                 antes=instantaneo(ctx, pasta, cfg, nome, am, "carga"))
                    if frac is not None:
                        runner.manutencao(ctx, am, runner.Backend(), frac)
                        am.atualizar_catalogo(ctx)
                        dados["depois"] = instantaneo(ctx, pasta, cfg, nome, am, "manutencao")
                    f.write(json.dumps(dados, ensure_ascii=False, default=str) + "\n")
                    f.flush()
                    print(f"{j}/{len(tarefas)} {nome} {metodo.nome} B={cfg.block_size}", flush=True)
                finally:
                    ctx.close()


if __name__ == "__main__":
    main()
