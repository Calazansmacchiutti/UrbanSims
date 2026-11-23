"""Gera docs/diagramas.html com todos os blocos Mermaid de docs/*.md.

Fonte única: os diagramas vivem nos .md; este HTML é só para visualizar no navegador.
Uso: uv run python scripts/render_diagrams.py
"""

import html
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
BLOCK = re.compile(r"^#+\s+(.+?)$|```mermaid\n(.*?)```", re.S | re.M)

PAGE = """<!doctype html>
<html lang="pt-br"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Diagramas UrbanSim</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 24px auto; max-width: 1400px; padding: 0 16px; background: #fafaf8; color: #222; }}
  h1 {{ font-size: 22px; }} h2 {{ font-size: 16px; color: #555; margin-top: 40px; }}
  .mermaid {{ background: #fff; border: 1px solid #ddd; border-radius: 8px; padding: 16px; overflow-x: auto; }}
</style></head><body>
<h1>Diagramas do projeto</h1>
<p>Gerado de <code>docs/*.md</code> por <code>scripts/render_diagrams.py</code>. Edite os .md, não este arquivo.</p>
{sections}
<script type="module">
  import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.esm.min.mjs";
  mermaid.initialize({{ startOnLoad: true, theme: "neutral", flowchart: {{ curve: "basis" }} }});
</script>
</body></html>
"""


def main() -> None:
    sections = []
    for md in sorted(DOCS.glob("*.md")):
        heading = md.stem
        for m in BLOCK.finditer(md.read_text(encoding="utf-8")):
            if m.group(1):
                heading = m.group(1)
            else:
                sections.append(
                    f"<h2>{html.escape(md.name)} · {html.escape(heading)}</h2>\n"
                    f'<pre class="mermaid">\n{html.escape(m.group(2))}</pre>'
                )
    out = DOCS / "diagramas.html"
    out.write_text(PAGE.format(sections="\n".join(sections)), encoding="utf-8")
    print(f"{len(sections)} diagramas -> {out}")


if __name__ == "__main__":
    main()
