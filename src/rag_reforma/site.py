"""Página estática para buscadores, publicada no GitHub Pages a partir de docs/.

A demo é um app Streamlit: a página chega vazia e é montada por JavaScript, então os
buscadores quase não veem o conteúdo dela. Esta página é HTML puro, com título, descrição,
as perguntas de exemplo com as respostas prontas (as mesmas da demo, geradas com
`rag-reforma gerar-exemplos`) e os artigos citados, e leva para a demo.

Tudo o que vem de arquivo (respostas do modelo, rótulos, endereços) passa por html.escape;
link só para endereço https.
"""

from __future__ import annotations

import html
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from rag_reforma.fontes import Source

TITLE = "Tira-dúvidas da reforma tributária: IBS, CBS e Imposto Seletivo com o texto da lei"
DESCRIPTION = (
    "Tire dúvidas sobre IBS, CBS e Imposto Seletivo (Simples Nacional, MEI, split payment, "
    "cashback) com respostas só da LC 214/2025 e da EC 132/2023, citando o artigo. Grátis."
)

CSS = """
:root { --verde: #1f6f50; --fundo: #f7faf8; --cartao: #ffffff; --borda: #cfe0d6;
        --texto: #1b2a23; --suave: #52645b; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--fundo); color: var(--texto); line-height: 1.6;
       font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
main { max-width: 760px; margin: 0 auto; padding: 2.5rem 1.25rem 3rem; }
.selos span { display: inline-block; font-size: .8rem; font-weight: 600; color: var(--verde);
              background: #e3f0e9; border-radius: 999px; padding: .15rem .65rem;
              margin: 0 .3rem .3rem 0; }
h1 { font-size: 2.1rem; line-height: 1.2; margin: .6rem 0 .8rem; }
h2 { font-size: 1.35rem; margin: 2.2rem 0 .8rem; }
h3 { font-size: 1.05rem; margin: 0 0 .5rem; }
.lead { font-size: 1.12rem; color: var(--suave); }
.botao { display: inline-block; background: var(--verde); color: #fff; font-weight: 600;
         text-decoration: none; padding: .75rem 1.3rem; border-radius: .6rem; margin: .6rem 0; }
.botao:hover { filter: brightness(1.1); }
.cartao { background: var(--cartao); border: 1px solid var(--borda); border-radius: .8rem;
          padding: 1.1rem 1.25rem; margin: 0 0 1rem; }
.colunas { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
@media (max-width: 640px) { .colunas { grid-template-columns: 1fr; } h1 { font-size: 1.7rem; } }
.fontes { font-size: .9rem; color: var(--suave); margin: .6rem 0 0; padding-left: 1.1rem; }
a { color: var(--verde); }
footer { font-size: .85rem; color: var(--suave); border-top: 1px solid var(--borda);
         margin-top: 2.5rem; padding-top: 1rem; }
"""


def _e(text: object) -> str:
    return html.escape(str(text or ""), quote=True)


def _https(url: object) -> str | None:
    url = str(url or "").strip()
    return url if re.match(r"^https://[^\s\"'<>]+$", url) else None


def _answer_html(text: str) -> str:
    """Markdown mínimo (parágrafos, listas com "- " e negrito), depois de escapar tudo."""
    blocks: list[str] = []
    items: list[str] = []
    for line in html.escape(text or "").splitlines():
        line = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", line.strip())
        if line.startswith(("- ", "* ")):
            items.append(f"<li>{line[2:]}</li>")
            continue
        if items:
            blocks.append("<ul>" + "".join(items) + "</ul>")
            items = []
        if line:
            blocks.append(f"<p>{line}</p>")
    if items:
        blocks.append("<ul>" + "".join(items) + "</ul>")
    return "\n".join(blocks)


def _qa_html(item: dict) -> str:
    parts = [f'<article class="cartao">\n<h3>{_e(item.get("pergunta"))}</h3>']
    parts.append(_answer_html(item.get("resposta", "")))
    fontes = []
    for f in item.get("fontes") or []:
        label = f"[{_e(f.get('number'))}] {_e(f.get('rotulo'))}"
        url = _https(f.get("url"))
        fontes.append(f'<li><a href="{_e(url)}">{label}</a></li>' if url else f"<li>{label}</li>")
    if fontes:
        parts.append('<ol class="fontes">' + "".join(fontes) + "</ol>")
    parts.append("</article>")
    return "\n".join(parts)


def render_page(
    ready: dict,
    examples: list[str],
    sources: list[Source],
    manifest: dict,
    site_url: str,
    demo_url: str,
    repo_url: str = "",
    author: str = "",
) -> str:
    site_url = _https(site_url) or ""
    demo = _https(demo_url)
    repo = _https(repo_url)
    by_question = {item.get("pergunta"): item for item in ready.get("respostas", [])}
    answered = [by_question[q] for q in examples if q in by_question]
    pending = [q for q in examples if q not in by_question]
    generated = str(ready.get("gerado_em") or "")[:10]

    qa = "\n".join(_qa_html(item) for item in answered)
    if pending:
        qa += "\n<ul>" + "".join(f"<li>{_e(q)}</li>" for q in pending) + "</ul>"
    when = f" Respostas geradas em {_e(generated)}." if generated else ""

    normas = []
    for s in sources:
        meta = manifest.get(s.id, {})
        date = str(meta.get("baixado_em") or "")[:10]
        got = f" (texto obtido em {_e(date)})" if date else ""
        url = _https(s.url)
        name = f'<a href="{_e(url)}">{_e(s.titulo)}</a>' if url else _e(s.titulo)
        normas.append(f"<li>{name}: {_e(s.assunto)}{got}</li>")

    cta = f'<p><a class="botao" href="{_e(demo)}">Fazer uma pergunta</a></p>' if demo else ""
    repo_link = f' Código no <a href="{_e(repo)}">GitHub</a>.' if repo else ""
    by = f" Projeto de {_e(author)}." if author else ""
    ld = {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "Tira-dúvidas da reforma tributária",
        "description": DESCRIPTION,
        "url": demo or site_url,
        "applicationCategory": "BusinessApplication",
        "operatingSystem": "Web",
        "inLanguage": "pt-BR",
        "isAccessibleForFree": True,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "BRL"},
    }
    if repo:
        ld["codeRepository"] = repo
    # "</" não pode aparecer dentro de <script>; o json.dumps não escapa a barra.
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    canonical = f'<link rel="canonical" href="{_e(site_url)}">\n' if site_url else ""
    og_url = f'<meta property="og:url" content="{_e(site_url)}">\n' if site_url else ""

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(TITLE)}</title>
<meta name="description" content="{_e(DESCRIPTION)}">
{canonical}<meta property="og:type" content="website">
<meta property="og:locale" content="pt_BR">
<meta property="og:title" content="{_e(TITLE)}">
<meta property="og:description" content="{_e(DESCRIPTION)}">
{og_url}<meta name="twitter:card" content="summary">
<script type="application/ld+json">{ld_json}</script>
<style>{CSS}</style>
</head>
<body>
<main>
<div class="selos"><span>IBS</span><span>CBS</span><span>Imposto Seletivo</span><span>LC 214/2025</span><span>EC 132/2023</span></div>
<h1>Tira-dúvidas da reforma tributária com o texto da lei</h1>
<p class="lead">Para donos de pequenos negócios e prestadores de serviço: pergunte do seu jeito sobre o IBS, a CBS, o Imposto Seletivo e a transição. A resposta vem só do texto oficial da lei e mostra o artigo de onde saiu.</p>
{cta}
<div class="colunas">
<section class="cartao"><h3>O que faz</h3><ul>
<li>Responde com base no texto oficial da LC 214/2025 e da EC 132/2023</li>
<li>Mostra o artigo e o link para o site do Planalto</li>
<li>Diz quando a lei não cobre a pergunta</li></ul></section>
<section class="cartao"><h3>O que não faz</h3><ul>
<li>Não faz planejamento tributário para o seu caso</li>
<li>Não inventa alíquota que a lei ainda não fixou</li>
<li>Não substitui um contador</li></ul></section>
</div>
<h2>Perguntas e respostas de exemplo</h2>
<p>Respostas do próprio sistema, com os artigos citados.{when} Para outra pergunta, use o tira-dúvidas.</p>
{qa}
{cta}
<h2>Normas usadas</h2>
<ul>{"".join(normas)}</ul>
<h2>Como funciona</h2>
<p>O sistema busca os artigos da lei que tratam da pergunta, confere se eles cobrem o assunto e só então pede a um modelo de linguagem que responda usando esses artigos. Toda alíquota, valor ou ano da resposta precisa estar escrito no artigo citado; se não estiver, a frase sai. Pedidos de planejamento tributário são recusados.</p>
<footer>Resposta informativa, com base no texto da lei. Não é consultoria e não substitui um contador.{by}{repo_link}</footer>
</main>
</body>
</html>
"""


def write_site(out_dir: Path, page: str, site_url: str) -> list[Path]:
    """Grava index.html, robots.txt, sitemap.xml e .nojekyll em out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    site = _https(site_url)
    files = {"index.html": page, ".nojekyll": ""}
    if site:
        base = site if site.endswith("/") else site + "/"
        today = datetime.now(UTC).date().isoformat()
        files["robots.txt"] = f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n"
        files["sitemap.xml"] = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"  <url><loc>{_e(base)}</loc><lastmod>{today}</lastmod></url>\n"
            "</urlset>\n"
        )
    written = []
    for name, content in files.items():
        path = out_dir / name
        path.write_text(content, encoding="utf-8")
        written.append(path)
    return written
