"""Gráficos e resumo dos resultados — M12 (E17).

Lê os CSVs do runner (`results/<exp>.csv`, colunas `runner.COLUNAS`, 1 linha por repetição) e
grava figuras em `results/plots/` e tabelas-síntese em `results/RESUMO.md`.

Figuras por experimento (só as que fazem sentido para o conteúdo do CSV):
- `<exp>_medido_estimado.png` — transferências medidas × estimadas pelo modelo de custo
  (Silberschatz 15.2–15.5; fórmulas em `docs/REFERENCIA_LIVRO.md`), 1 par de barras por ponto;
- `<exp>_hit_rate.png` — hit rate por política de substituição (Silberschatz 13.5.1 / 12.8.2.2),
  quando o experimento varia a política;
- `<exp>_juncao.png` — transferências por algoritmo de junção × caso (a–e) × tamanho
  (Silberschatz 15.5), quando o CSV tem junções;
- `<exp>_ocupacao.png` — blocos ocupados por organização (dados/overflow/índice), a partir de
  `<exp>_ocupacao.csv` (Silberschatz 13.3, 14.3, 14.5).

CLI: `python -m src.bench.plots [pasta_csv] [--destino results/plots] [--resumo results/RESUMO.md]`.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Iterable, Optional, Sequence

import matplotlib

matplotlib.use("Agg")  # sem janela: gera só arquivos
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
DIR_RESULTADOS = RAIZ / "results"

# Paleta categórica em ordem fixa (cor acompanha a entidade, nunca a posição).
PALETA = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
COR_ALGORITMO = {"bnl": PALETA[0], "smj": PALETA[1], "hash": PALETA[2], "inl": PALETA[3]}
COR_POLITICA = {"LRU": PALETA[0], "MRU": PALETA[1], "FIFO": PALETA[2], "CLOCK": PALETA[3]}
COR_MEDIDO, COR_ESTIMADO = PALETA[0], PALETA[1]
COR_OCUPACAO = {"dados": PALETA[0], "overflow": PALETA[1], "indice": PALETA[2]}
TINTA, GRADE = "#333333", "#e3e3e3"
DPI = 120

# Colunas que identificam um ponto da matriz (tudo exceto a repetição e as medidas).
CONFIG = ("exp", "operacao", "algoritmo", "caminho", "org_r", "idx_r", "org_s", "idx_s",
          "tam_r", "tam_s", "seletividade", "politica", "M", "block_size")
MEDIDAS = ("leituras", "gravacoes", "transf", "seeks", "hit_rate", "est_transf", "est_seeks",
           "dif_rel", "tuplas_saida", "tempo_s")
ORDEM_CASOS = "abcde"


# =========================================================================== leitura
def carregar(csv: Path | str) -> pd.DataFrame:
    """Lê o CSV do runner; `ok_sqlite` vira bool (vazio → NA) e `transf` = leituras+gravações."""
    df = pd.read_csv(csv, keep_default_na=False, dtype={"idx_r": str, "idx_s": str,
                                                         "org_s": str, "tam_s": str,
                                                         "seletividade": str})
    df["ok_sqlite"] = df["ok_sqlite"].map(lambda v: {"True": True, "False": False}.get(str(v)))
    for c in ("leituras", "gravacoes", "seeks", "hit_rate", "tuplas_saida", "tempo_s"):
        df[c] = pd.to_numeric(df[c])
    for c in ("est_transf", "est_seeks", "dif_rel"):
        df[c] = pd.to_numeric(df[c].replace("", None), errors="coerce")
    df["transf"] = df["leituras"] + df["gravacoes"]
    # O runner grava os pontos em sequência, com `rep` recomeçando em 1. Dois pontos podem
    # ter as mesmas colunas de configuração (ex.: A1_linear com predicado em CR e em DRE,
    # cujo campo não vai para o CSV), então o ponto é identificado pela sequência.
    df["ponto"] = (pd.to_numeric(df["rep"]).diff().fillna(-1) <= 0).cumsum()
    return df


def agregar(df: pd.DataFrame) -> pd.DataFrame:
    """1 linha por ponto: média das repetições, nº de repetições e `ok` = todas validadas."""
    g = df.groupby(["ponto", *CONFIG], sort=False, dropna=False)
    out = g[list(MEDIDAS)].mean()
    out["reps"] = g.size()
    out["ok_sqlite"] = g["ok_sqlite"].agg(lambda s: bool(s.notna().all() and s.all()))
    out = out.reset_index().drop(columns="ponto")
    out["caso"] = [caso_juncao(r) for r in out.itertuples()]
    return out


def _sem_idx(idx: str) -> bool:
    return idx in ("", "-")


def caso_juncao(r) -> str:
    """Caso a–e do enunciado (estruturas de R mestre / S detalhe) a partir dos rótulos do CSV.

    No INL a externa (r) é o detalhe e a interna (s) o mestre, então os papéis se invertem.
    Devolve "" para seleções/manutenção e "?" para combinações fora dos casos a–e."""
    if r.operacao != "juncao":
        return ""
    caminho = str(getattr(r, "caminho", ""))
    if caminho.startswith("caso_") and len(caminho) == 6:
        return caminho[-1]  # o runner grava o caso declarado no YAML em `caminho`
    org_m, idx_m, org_d, idx_d = r.org_r, r.idx_r, r.org_s, r.idx_s
    if r.algoritmo == "inl":
        org_m, idx_m, org_d, idx_d = r.org_s, r.idx_s, r.org_r, r.idx_r
    heap_m, heap_d = org_m == "heap", org_d == "heap"
    if heap_m and _sem_idx(idx_m) and heap_d and _sem_idx(idx_d):
        return "a"
    if not heap_m and heap_d and _sem_idx(idx_d):
        return "b"
    if not heap_m and not heap_d:
        return "c"
    if not heap_m and heap_d:
        return "d"
    if heap_m and not _sem_idx(idx_m) and heap_d and not _sem_idx(idx_d):
        return "e"
    if heap_m and not _sem_idx(idx_m) and heap_d:
        return "b"  # INL caso b: mestre heap+índice na PK, detalhe heap
    return "?"


def _variam(ag: pd.DataFrame, colunas: Iterable[str]) -> list[str]:
    return [c for c in colunas if ag[c].astype(str).nunique() > 1]


def rotulos(ag: pd.DataFrame, colunas: Sequence[str] = CONFIG[1:]) -> list[str]:
    """Rótulo curto de cada ponto: só as colunas de configuração que variam no experimento."""
    var = _variam(ag, colunas)
    if not var:
        return _sem_repeticao([str(r["operacao"]) for _, r in ag.iterrows()])
    saida = []
    for _, r in ag.iterrows():
        partes = [_fmt(c, r[c]) for c in var if str(r[c]) not in ("", "-")]
        saida.append(" ".join(dict.fromkeys(partes)))  # seleção: algoritmo == caminho
    return _sem_repeticao(saida)


def _sem_repeticao(labs: list[str]) -> list[str]:
    """Pontos distintos com o mesmo rótulo (campo do predicado fora do CSV) ganham `#k`."""
    vistos: dict[str, int] = {}
    out = []
    for lab in labs:
        vistos[lab] = vistos.get(lab, 0) + 1
        out.append(lab if vistos[lab] == 1 else f"{lab} #{vistos[lab]}")
    return out


def _fmt(col: str, v) -> str:
    if col in ("tam_r", "tam_s"):
        return f"n{col[-1]}={v}"
    if col in ("M", "block_size"):
        return f"{'B' if col == 'block_size' else 'M'}={v}"
    if col == "seletividade":
        try:
            return f"sel={float(v):.2%}"
        except ValueError:
            return f"sel={v}"
    return str(v)


# =========================================================================== estilo
def _eixos(ax, titulo: str, ylabel: str) -> None:
    ax.set_title(titulo, color=TINTA, fontsize=11, loc="left")
    ax.set_ylabel(ylabel, color=TINTA)
    ax.grid(axis="y", color=GRADE, linewidth=0.8)
    ax.set_axisbelow(True)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    for lado in ("left", "bottom"):
        ax.spines[lado].set_color("#bbbbbb")
    ax.tick_params(colors=TINTA, labelsize=8)


def _salvar(fig, caminho: Path, rect=None) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(rect=rect) if rect else fig.tight_layout()
    fig.savefig(caminho, dpi=DPI)
    plt.close(fig)
    return caminho


def _barras(ax, xs, alturas, largura, cor, rotulo):
    return ax.bar(xs, alturas, largura, color=cor, label=rotulo, edgecolor="white",
                  linewidth=1.5)


def _largura_fig(n: int) -> float:
    return min(max(6.0, 0.55 * n + 2), 22.0)


# =========================================================================== figuras
def grafico_medido_estimado(ag: pd.DataFrame, destino: Path, exp: str) -> Optional[Path]:
    """Transferências medidas × estimadas (ignora pontos sem estimativa, ex.: manutenção)."""
    d = ag[ag["est_transf"].notna()].reset_index(drop=True)
    if d.empty:
        return None
    labs = rotulos(d)
    xs = range(len(d))
    fig, ax = plt.subplots(figsize=(_largura_fig(len(d)), 4.8))
    w = 0.4
    _barras(ax, [x - w / 2 for x in xs], d["transf"], w, COR_MEDIDO, "medido")
    _barras(ax, [x + w / 2 for x in xs], d["est_transf"], w, COR_ESTIMADO, "estimado")
    ax.set_xticks(list(xs), labs, rotation=60, ha="right")
    if d["transf"].max() > 0 and d[["transf", "est_transf"]].max().max() / max(
            d[["transf", "est_transf"]].replace(0, pd.NA).min().min(), 1) > 100:
        ax.set_yscale("log")
    _eixos(ax, f"{exp}: transferências medidas × estimadas", "blocos transferidos (média)")
    ax.legend(frameon=False, fontsize=9)
    return _salvar(fig, destino / f"{exp}_medido_estimado.png")


def grafico_hit_rate(ag: pd.DataFrame, destino: Path, exp: str) -> Optional[Path]:
    """Hit rate por política, agrupado pelos demais parâmetros (operação/algoritmo/caminho)."""
    if ag["politica"].nunique() < 2:
        return None
    outros = [c for c in _variam(ag, CONFIG[1:]) if c != "politica"]
    grupos = list(ag.groupby(outros, sort=False)) if outros else [((exp,), ag)]
    # Só compara políticas quando o mesmo ponto foi medido com mais de uma (ex.: no
    # join_nonunique a política acompanha o algoritmo: não é uma comparação de políticas).
    grupos = [(k, g) for k, g in grupos if g["politica"].nunique() > 1]
    if not grupos:
        return None
    politicas = [p for p in COR_POLITICA if p in set(ag["politica"])] + sorted(
        set(ag["politica"]) - set(COR_POLITICA))
    fig, ax = plt.subplots(figsize=(_largura_fig(len(grupos) * 2), 4.6))
    w = 0.8 / len(politicas)
    for i, pol in enumerate(politicas):
        hs = [float(g[g["politica"] == pol]["hit_rate"].mean() if (g["politica"] == pol).any()
                    else 0.0) for _, g in grupos]
        _barras(ax, [k + (i - (len(politicas) - 1) / 2) * w for k in range(len(grupos))], hs,
                w, COR_POLITICA.get(pol, PALETA[4 + i % 4]), pol)
    nomes = [" ".join(dict.fromkeys(
                 _fmt(c, v) for c, v in zip(outros, k if isinstance(k, tuple) else (k,))
                 if str(v) not in ("", "-"))) or exp
             for k, _ in grupos]
    ax.set_xticks(range(len(grupos)), nomes, rotation=20, ha="right")
    ax.set_ylim(0, 1)
    _eixos(ax, f"{exp}: hit rate por política de substituição", "hit rate (média)")
    ax.legend(frameon=False, fontsize=9, ncol=len(politicas))
    return _salvar(fig, destino / f"{exp}_hit_rate.png")


def grafico_juncao(ag: pd.DataFrame, destino: Path, exp: str) -> Optional[Path]:
    """Small multiples: 1 painel por tamanho (nr×ns); barras = caso × algoritmo."""
    d = ag[ag["operacao"] == "juncao"].copy()
    if d.empty:
        return None
    # Tamanho = par ordenado (menor ⋈ maior): independe de qual relação é a externa (no INL a
    # externa costuma ser o detalhe, mas nem sempre).
    pares = [tuple(sorted((int(a), int(b)))) for a, b in zip(d["tam_r"], d["tam_s"])]
    d["tamanho"] = [f"{a} ⋈ {b}" for a, b in pares]
    tamanhos = [f"{a} ⋈ {b}" for a, b in sorted(set(pares))]
    algs = [a for a in COR_ALGORITMO if a in set(d["algoritmo"])]
    fig, eixos = plt.subplots(1, len(tamanhos), figsize=(min(max(5.2 * len(tamanhos), 7.5), 20), 5.0),
                              squeeze=False)
    # Parâmetros que variam *dentro* de (algoritmo, caso, tamanho) entram no eixo x, para não
    # tirar a média entre eles (ex.: block_size, políticas). Se a política só acompanha o
    # algoritmo (MRU no BNL), ela não varia dentro do grupo e fica fora.
    chave = ["algoritmo", "caso", "tamanho"]
    extras = [c for c in ("politica", "M", "block_size")
              if d.groupby(chave)[c].nunique().max() > 1]
    d["x"] = ["caso " + " ".join([str(r["caso"])] + [_fmt(c, r[c]) for c in extras])
              for _, r in d.iterrows()]
    for ax, tam in zip(eixos[0], tamanhos):
        dt = d[d["tamanho"] == tam]
        casos = sorted(set(dt["x"]), key=lambda x: (ORDEM_CASOS.find(x[5:6]) % 99, x))
        w = 0.8 / max(len(algs), 1)
        for i, alg in enumerate(algs):
            hs = []
            for c in casos:
                sel = dt[(dt["x"] == c) & (dt["algoritmo"] == alg)]
                hs.append(float(sel["transf"].mean()) if not sel.empty else 0.0)
            _barras(ax, [k + (i - (len(algs) - 1) / 2) * w for k in range(len(casos))], hs, w,
                    COR_ALGORITMO[alg], alg.upper())
        ax.set_xticks(range(len(casos)), casos, rotation=30 if extras else 0,
                      ha="right" if extras else "center")
        ax.set_yscale("log")
        _eixos(ax, f"tamanhos {tam}", "blocos transferidos (média, log)")
    alcas, nomes = eixos[0][0].get_legend_handles_labels()
    # legenda embaixo: com 1 só painel, no topo ela colidia com o título (relatório M13)
    fig.legend(alcas, nomes, loc="lower center", bbox_to_anchor=(0.5, 0.0), ncol=len(algs),
               frameon=False, fontsize=9)
    fig.suptitle(f"{exp}: transferências por algoritmo × caso × tamanho", color=TINTA,
                 fontsize=11, x=0.01, ha="left")
    # rect: espaço para o título acima e a legenda abaixo dos painéis
    return _salvar(fig, destino / f"{exp}_juncao.png", rect=(0, 0.07, 1, 0.93))


def grafico_ocupacao(csv_ocup: Path, destino: Path, exp: str) -> Optional[Path]:
    """Barras empilhadas dados/overflow/índice por (tabela, método, momento)."""
    if not csv_ocup.exists():
        return None
    oc = pd.read_csv(csv_ocup)
    if oc.empty:
        return None
    oc = (oc.groupby(["tabela", "metodo", "momento"], sort=False)[["dados", "overflow", "indice"]]
          .sum().reset_index())
    labs = [f"{t}\n{m}" + ("" if mo == "carga" else f"\n({mo.replace('_manutencao', '')})")
            for t, m, mo in zip(oc["tabela"], oc["metodo"], oc["momento"])]
    fig, ax = plt.subplots(figsize=(_largura_fig(len(oc)), 5.0))
    base = pd.Series(0, index=oc.index, dtype=float)
    for parte, cor in COR_OCUPACAO.items():
        ax.bar(range(len(oc)), oc[parte], 0.7, bottom=base, color=cor, label=parte,
               edgecolor="white", linewidth=1.5)
        base += oc[parte]
    ax.set_xticks(range(len(oc)), labs, rotation=60, ha="right", fontsize=7)
    _eixos(ax, f"{exp}: ocupação por organização", "blocos ocupados")
    ax.legend(frameon=False, fontsize=9)
    return _salvar(fig, destino / f"{exp}_ocupacao.png")


def gerar_graficos(csv: Path | str, destino: Path | str | None = None) -> list[Path]:
    """Gera as figuras aplicáveis ao CSV de um experimento e devolve os caminhos criados."""
    csv = Path(csv)
    destino = Path(destino) if destino is not None else csv.parent / "plots"
    exp = csv.stem
    ag = agregar(carregar(csv))
    feitos = [grafico_medido_estimado(ag, destino, exp), grafico_hit_rate(ag, destino, exp),
              grafico_juncao(ag, destino, exp),
              grafico_ocupacao(csv.with_name(f"{exp}_ocupacao.csv"), destino, exp)]
    return [p for p in feitos if p is not None]


# =========================================================================== resumo
def tabela_md(df: pd.DataFrame) -> str:
    """DataFrame → tabela Markdown (sem depender do pacote `tabulate`)."""
    def cel(v) -> str:
        if isinstance(v, float):
            if v != v:  # NaN
                return "-"
            if v.is_integer():
                return f"{int(v):,}".replace(",", " ")
            return f"{v:.4g}" if abs(v) < 1 else f"{v:,.1f}".replace(",", " ")
        return str(v).replace("|", "\\|")
    linhas = ["| " + " | ".join(cel(c) for c in df.columns) + " |",
              "|" + "|".join("---" for _ in df.columns) + "|"]
    linhas += ["| " + " | ".join(cel(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(linhas)


def _rel(alvo: Path, base: Path) -> str:
    """Caminho de `alvo` relativo à pasta do resumo, com `/` (links do Markdown)."""
    return Path(os.path.relpath(Path(alvo).resolve(), Path(base).resolve())).as_posix()


def listar_csvs(pasta: Path | str) -> list[Path]:
    return sorted(p for p in Path(pasta).glob("*.csv") if not p.stem.endswith("_ocupacao"))


def gerar_resumo(pasta: Path | str, destino: Path | str | None = None, *,
                 titulo: str = "Resumo dos experimentos", nota: str = "",
                 pasta_plots: Path | str | None = None) -> Path:
    """`results/RESUMO.md`: validação SQLite + tabela-síntese (médias por ponto) por experimento."""
    pasta = Path(pasta)
    destino = Path(destino) if destino is not None else pasta / "RESUMO.md"
    pasta_plots = Path(pasta_plots) if pasta_plots is not None else pasta / "plots"
    csvs = listar_csvs(pasta)
    partes = [f"# {titulo}", ""]
    if nota:
        partes += [nota, ""]
    geral = []
    blocos = []
    for csv in csvs:
        df = carregar(csv)
        ag = agregar(df)
        geral.append({"experimento": csv.stem, "pontos": len(ag), "repetições": len(df),
                      "ok_sqlite": f"{int(ag['ok_sqlite'].sum())}/{len(ag)}",
                      "|dif_rel| médio": float(ag["dif_rel"].abs().mean())
                      if ag["dif_rel"].notna().any() else "-"})
        cols = ["rotulo", "reps", "transf", "est_transf", "dif_rel", "seeks", "hit_rate",
                "tuplas_saida", "tempo_s", "ok_sqlite"]
        t = ag.assign(rotulo=rotulos(ag))[cols]
        blocos += [f"## {csv.stem}", "", tabela_md(t), ""]
        oc = csv.with_name(f"{csv.stem}_ocupacao.csv")
        if oc.exists():
            blocos += [f"### {csv.stem} — ocupação (blocos)", "", tabela_md(pd.read_csv(oc)
                       .drop(columns=["exp"]).drop_duplicates()), ""]
        plots = sorted(pasta_plots.glob(f"{csv.stem}_*.png"))
        if plots:
            blocos += [" ".join(f"![{p.stem}]({_rel(p, destino.parent)})" for p in plots), ""]
    partes += ["## Visão geral", "", tabela_md(pd.DataFrame(geral)) if geral else "(sem CSVs)", ""]
    partes += ["Colunas: `transf` = leituras + gravações medidas (média das repetições); "
               "`est_transf` = estimativa do modelo de custo; `dif_rel` = (medido − estimado) / "
               "estimado; `ok_sqlite` = saída igual à do SQLite (contagem + checksum).", ""]
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join(partes + blocos), encoding="utf-8")
    return destino


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.bench.plots",
                                 description="Gráficos e RESUMO.md dos resultados (E17).")
    ap.add_argument("pasta", nargs="?", default=str(DIR_RESULTADOS), help="pasta com os CSVs")
    ap.add_argument("--destino", default=None, help="pasta das figuras (padrão <pasta>/plots)")
    ap.add_argument("--resumo", default=None, help="arquivo do resumo (padrão <pasta>/RESUMO.md)")
    ap.add_argument("--nota", default="", help="parágrafo inicial do resumo")
    args = ap.parse_args(argv)
    for csv in listar_csvs(args.pasta):
        for p in gerar_graficos(csv, args.destino):
            print(p)
    print(gerar_resumo(args.pasta, args.resumo, nota=args.nota, pasta_plots=args.destino))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
