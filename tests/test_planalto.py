from rag_reforma.fontes import Source
from rag_reforma.ingest.corpus import article_anchor, article_to_chunks, sequence_gaps
from rag_reforma.ingest.planalto import clean_line, decode_html, html_to_blocks, parse_articles

SRC = Source(id="ec132", sigla="EC 132/2023", titulo="EC", url="https://x/emc132.htm")


def parse(html: str, include_quotes: bool = True):
    blocks, struck = html_to_blocks(html)
    return parse_articles(blocks, include_quotes=include_quotes), struck


def test_decodes_windows_1252():
    raw = '<meta charset="windows-1252"><p>Art. 1º Contribuição</p>'.encode("cp1252")
    assert "Contribuição" in decode_html(raw)


def test_sample_reads_every_article(sample_articles):
    ids = [a.id for a in sample_articles]
    assert ids[:4] == ["1", "2", "4", "5"]
    assert "341-C" in ids and "341-F" in ids and ids[-1] == "409"
    assert len(ids) == 34


def test_struck_text_and_notes_are_dropped(sample_articles):
    art4 = next(a for a in sample_articles if a.id == "4").text
    assert art4.count("§ 4º") == 1
    assert "atividade econômica não habitual" in art4
    assert "Redação dada" not in art4


def test_vetoed_paragraph_is_dropped(sample_articles):
    art26 = next(a for a in sample_articles if a.id == "26").text
    assert "VETADO" not in art26 and "§ 5º" not in art26
    assert "nanoempreendedor" in art26 and "25% (vinte e cinco por cento)" in art26


def test_bold_dot_in_article_number(sample_articles):
    art2 = next(a for a in sample_articles if a.id == "2")
    assert art2.lines[0].startswith("Art. 2º O IBS e a CBS")


def test_heading_path(sample_articles):
    art11 = next(a for a in sample_articles if a.id == "11")
    assert art11.path[-1] == "Seção IV – Do Local da Operação"
    art130 = next(a for a in sample_articles if a.id == "130")
    assert art130.path[-1] == "Dos Serviços de Saúde"
    art129 = next(a for a in sample_articles if a.id == "129")
    assert "Dos Serviços de Saúde" not in art129.text


def test_signature_ends_last_article(sample_articles):
    assert "Brasília" not in sample_articles[-1].text
    assert "não substitui" not in sample_articles[-1].text


def test_clean_line():
    assert clean_line("§ 8º (Revogado).") == ""
    assert clean_line("Art. 30. (VETADO).") == ""
    assert clean_line("III - isenção; (Incluído pela Lei Complementar nº 227, de 2026)") == (
        "III - isenção;"
    )
    assert clean_line("Art. 266. Ficam estabelecidos os prazos: Produção de efeitos") == (
        "Art. 266. Ficam estabelecidos os prazos:"
    )


QUOTED = """
<p>Art. 500. A Lei Complementar nº 123, de 2006, passa a vigorar com as seguintes alterações:</p>
<blockquote><blockquote>
<p>“Art. 26. ....................................</p>
<p>§ 9º É facultado ao optante apurar o tributo pelo regime regular.</p>
<p>Art. 27. Texto novo do artigo vinte e sete.” (NR)</p>
</blockquote></blockquote>
<p>“Art. 41. ............................</p>
<p>Art. 42. Outro texto citado sem recuo.” (NR)</p>
<p>Art. 501. Esta Lei entra em vigor na data de sua publicação.</p>
"""


def test_quoted_articles_stay_inside_the_amending_article():
    articles, _ = parse(QUOTED)
    assert [a.id for a in articles] == ["500", "501"]
    assert "§ 9º É facultado" in articles[0].text
    assert "Outro texto citado" in articles[0].text
    assert articles[0].quoted_starts  # rótulos para dividir em partes


def test_quoted_text_can_be_left_out():
    articles, _ = parse(QUOTED, include_quotes=False)
    assert [a.id for a in articles] == ["500", "501"]
    assert "facultado" not in articles[0].text


def test_annex_after_articles():
    html = (
        "<p>Art. 1º Texto.</p><p>Brasília, 1 de janeiro de 2025.</p>"
        "<p>ANEXO I</p><p>PRODUTOS DA CESTA BÁSICA</p><table><tr><td>1</td><td>Arroz</td></tr></table>"
    )
    articles, _ = parse(html)
    assert [a.id for a in articles] == ["1", "Anexo I"]
    assert "Arroz" in articles[1].text
    assert article_anchor("Anexo III") == "#anexo3"
    assert article_anchor("7-A") == "#art7a"


def test_long_article_is_split_with_labels():
    lines = "".join(
        f"<p>{r} - inciso com texto suficiente para ocupar espaço na parte.</p>"
        for r in ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
    )
    html = (
        "<p>Art. 1º A Constituição Federal passa a vigorar com as seguintes alterações:</p>"
        f"{lines}<blockquote><p>“Art. 156-A. Lei complementar instituirá imposto sobre bens e serviços.</p>"
        f"{lines}<p>§ 1º Texto final.” (NR)</p></blockquote>"
    )
    articles, _ = parse(html)
    chunks = article_to_chunks(SRC, articles[0], max_chars=600)
    assert len(chunks) > 2
    assert chunks[0].rotulo.startswith("EC 132/2023, art. 1 (parte 1 de")
    assert any("texto do art. 156-A citado" in c.rotulo for c in chunks)
    assert all(c.url.endswith("#art1") for c in chunks)


def test_unclosed_strike_is_visible_in_report():
    _, struck = parse(
        "<p>Art. 1º Texto.</p><p><strike>antigo antigo antigo</p><p>Art. 2º Novo.</p>"
    )
    assert struck > 0


def test_sequence_gaps(sample_articles):
    gaps = sequence_gaps(sample_articles)
    assert gaps[0] == "3" and "6-7" in gaps
