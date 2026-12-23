"""Página estática para buscadores: conteúdo escapado, links só https, arquivos do Pages."""

from rag_reforma.cli import pages_url
from rag_reforma.fontes import Source
from rag_reforma.site import render_page, write_site

SOURCE = Source(
    id="lc214",
    sigla="LC 214/2025",
    titulo="Lei Complementar nº 214, de 16 de janeiro de 2025",
    assunto="Institui o IBS, a CBS e o Imposto Seletivo",
    url="https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214compilado.htm",
    incluir_citacoes=True,
)
READY = {
    "gerado_em": "2026-12-23T18:00:00+00:00",
    "respostas": [
        {
            "pergunta": "Quem é nanoempreendedor?",
            "resposta": "É quem fatura pouco [1].\n- **Não** paga IBS e CBS [1]\n<script>x</script>",
            "status": "answered",
            "fontes": [
                {"number": 1, "rotulo": "LC 214/2025, art. 26", "url": SOURCE.url},
                {"number": 2, "rotulo": "Falso", "url": "javascript:alert(1)"},
            ],
        }
    ],
}


def page(**kw):
    args = dict(
        ready=READY,
        examples=["Quem é nanoempreendedor?", "Outra pergunta?"],
        sources=[SOURCE],
        manifest={"lc214": {"baixado_em": "2026-12-23T10:00:00"}},
        site_url="https://juarezalves.github.io/rag-reforma/",
        demo_url="https://exemplo.streamlit.app",
        repo_url="https://github.com/juarezalves/rag-reforma",
    )
    args.update(kw)
    return render_page(**args)


def test_page_has_seo_tags_and_content():
    html = page()
    assert "<title>Tira-dúvidas da reforma tributária" in html
    assert '<meta name="description"' in html and 'rel="canonical"' in html
    assert "Quem é nanoempreendedor?" in html and "<strong>Não</strong>" in html
    assert "Outra pergunta?" in html  # exemplo ainda sem resposta pronta
    assert 'href="https://exemplo.streamlit.app"' in html
    assert "2026-12-23" in html


def test_page_escapes_model_text_and_drops_unsafe_links():
    html = page()
    assert "<script>x</script>" not in html and "&lt;script&gt;" in html
    assert "javascript:" not in html
    assert page(demo_url="javascript:alert(1)").count("javascript:") == 0


def test_write_site_creates_pages_files(tmp_path):
    files = write_site(tmp_path, page(), "https://juarezalves.github.io/rag-reforma/")
    names = {p.name for p in files}
    assert {"index.html", ".nojekyll", "robots.txt", "sitemap.xml"} <= names
    assert "rag-reforma/sitemap.xml" in (tmp_path / "robots.txt").read_text()


def test_pages_url_from_repo():
    assert pages_url("https://github.com/JuarezAlves/rag-reforma") == (
        "https://juarezalves.github.io/rag-reforma/"
    )
    assert pages_url("https://gitlab.com/x/y") == ""
