"""Exportação reproduzível do relatório técnico. Requer pandoc, graphviz,
matplotlib e weasyprint. Executar da raiz: python -m relatorio.gerar_pdf_m13.
O Markdown e os gráficos versionados são a fonte; não modifica o relatório.
"""
from pathlib import Path
import html
import re
import subprocess
from tempfile import TemporaryDirectory

from matplotlib.mathtext import math_to_image
from weasyprint import HTML

ROOT = Path(__file__).resolve().parent.parent
REL = ROOT / "relatorio"
CSS = """
@page { size: A4; margin: 19mm 17mm 18mm;
  @top-left { content: "UFRJ · Construção de Banco de Dados"; color: #666; font-size: 8pt; }
  @bottom-right { content: counter(page) " / " counter(pages); color: #666; font-size: 8pt; }
}
@page cover { @top-left { content: none; } @bottom-right { content: none; } }
body { font-family: "DejaVu Sans", sans-serif; font-size: 10pt; line-height: 1.43; color: #222; }
.cover { page: cover; break-after: page; padding-top: 24mm; text-align: center; }
.cover h1 { font-size: 22pt; line-height: 1.2; margin: 24mm 0 7mm; }
.cover h2 { font-size: 16pt; margin: 0 0 15mm; }
.cover table { margin: 8mm auto; width: 86%; }
.cover p:last-child { margin-top: 18mm; }
h2 { font-size: 17pt; margin: 8mm 0 4mm; color: #173653; break-after: avoid; }
h3 { font-size: 12.5pt; margin: 5mm 0 3mm; color: #173653; break-after: avoid; }
p { margin: 0 0 3mm; orphans: 3; widows: 3; }
li { margin: 1mm 0; }
table { border-collapse: collapse; width: 100%; font-size: 8.4pt; line-height: 1.3; margin: 3mm 0 5mm; }
th { background: #eaf0f6; color: #173653; text-align: left; }
td, th { border: 0.5pt solid #aebbc6; padding: 1.6mm; vertical-align: top; overflow-wrap: anywhere; }
tr { break-inside: avoid; }
thead { display: table-header-group; }
img { display: block; max-width: 100%; max-height: 150mm; width: auto; height: auto; margin: 3mm auto; object-fit: contain; }
img[src*="formula-"] { height: auto; max-height: 13mm; max-width: 100%; }
img[src*="arquitetura.svg"] { max-height: 125mm; }
blockquote { border-left: 3pt solid #96a9bc; padding-left: 3mm; margin: 0 0 4mm; color: #384957; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 8pt; background: #f3f5f7; padding: 2.5mm; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 0.9em; overflow-wrap: anywhere; }
a { color: #20547c; text-decoration: none; overflow-wrap: anywhere; }
"""
DOT = """digraph arquitetura {
graph [rankdir=TB, bgcolor="transparent", nodesep=.35, ranksep=.4, pad=.1];
node [shape=box, style="rounded,filled", fillcolor="#eaf0f6", color="#6d8398",
      fontname="DejaVu Sans", fontsize=11, margin=".18,.12"];
edge [color="#546a80", fontname="DejaVu Sans", fontsize=9];
c1 [label="Camada 1 — Bancada de teste (src/bench)\\nGerador · loader · runner · modelo de custo · CSV"];
c2 [label="Camada 2 — Mini monitor (src/executor)\\nSeleção · sort · BNL · INL · SMJ · hash join"];
c3 [label="Camada 3 — Armazenamento (src/access)\\nCatálogo · codec · Heap · B+ · Hash · índices · temporários"];
c4 [label="Camada 4 — Arquivos e buffer (src/storage)\\nBufferManager · substituição · FileManager · IOStats"];
d [shape=cylinder, label="Arquivos em blocos no SO"];
o [shape=cylinder, label="SQLite de referência"];
c1 -> c2 [label="fachada / contratos"];
c2 -> c3 [label="organizações / contexto"];
c3 -> c4 [label="pin / unpin / páginas"];
c4 -> d;
c1 -> o [style=dashed, label="validação lógica"];
}"""

def convert(md):
    return subprocess.run(
        ["pandoc", "-f", "markdown+markdown_in_html_blocks-implicit_figures", "-t", "html5"],
        input=md, text=True, encoding="utf-8", capture_output=True, check=True
    ).stdout

def main():
    md = (REL / "relatorio_tecnico.md").read_text(encoding="utf-8")
    cover, body = md.split("</div>", 1)
    cover = re.sub(r'^<div[^>]*>\s*', "", cover)
    body = re.sub(r'^\s*---\s*', "", body, count=1)
    with TemporaryDirectory(prefix="m13-pdf-") as tmp:
        tmp = Path(tmp)
        diagram = tmp / "arquitetura.svg"
        subprocess.run(["dot", "-Tsvg", "-o", str(diagram)], input=DOT,
                       text=True, encoding="utf-8", check=True)
        body, n = re.subn(r'(?ms)^```mermaid\n.*?^```[ \t]* 
                          f"![Arquitetura em quatro camadas]({diagram.as_uri()})", body)
        assert n == 1, "diagrama não encontrado"
        count = 0
        def formula(m):
            nonlocal count
            count += 1
            p = tmp / f"formula-{count}.svg"
            math_to_image("$" + m.group(1).strip() + "$", p, dpi=180, format="svg")
            return f"\n\n![Equação {count}]({p.as_uri()})\n\n"
        body = re.sub(r'\$\$([\s\S]*?)\$\$', formula, body)
        assert count == 4, "quantidade de fórmulas alterada"
        cover_html = convert(cover)
        body_html = convert(body)
        assert len(re.findall(r'<img\b', body_html)) >= 16, "figuras ausentes"
        document = ('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
                    '<title>Relatório técnico — Avaliação 2</title><style>' + CSS
                    + '</style></head><body><section class="cover">'
                    + cover_html + '</section>' + body_html + '</body></html>')
        out = REL / "relatorio_tecnico.pdf"
        HTML(string=document, base_url=str(REL) + "/").write_pdf(out)
        assert out.stat().st_size > 100_000
        print(out)

if __name__ == "__main__":
    main()
, 
                          f"![Arquitetura em quatro camadas]({diagram.as_uri()})", body)
        assert n == 1, "diagrama não encontrado"
        count = 0
        def formula(m):
            nonlocal count
            count += 1
            p = tmp / f"formula-{count}.svg"
            math_to_image("$" + m.group(1).strip() + "$", p, dpi=180, format="svg")
            return f"\n\n![Equação {count}]({p.as_uri()})\n\n"
        body = re.sub(r'\$\$([\s\S]*?)\$\$', formula, body)
        assert count == 4, "quantidade de fórmulas alterada"
        cover_html = convert(cover)
        body_html = convert(body)
        assert len(re.findall(r'<img\b', body_html)) >= 16, "figuras ausentes"
        document = ('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
                    '<title>Relatório técnico — Avaliação 2</title><style>' + CSS
                    + '</style></head><body><section class="cover">'
                    + cover_html + '</section>' + body_html + '</body></html>')
        out = REL / "relatorio_tecnico.pdf"
        HTML(string=document, base_url=str(REL) + "/").write_pdf(out)
        assert out.stat().st_size > 100_000
        print(out)

if __name__ == "__main__":
    main()
