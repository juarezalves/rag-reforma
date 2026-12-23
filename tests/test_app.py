"""Roda a demo do Streamlit de ponta a ponta, sem modelo: cai no modo trechos."""

import pytest

from rag_reforma import config, service
from rag_reforma.ingest.corpus import save_chunks

streamlit_testing = pytest.importorskip("streamlit.testing.v1")


@pytest.fixture()
def demo_env(tmp_path, monkeypatch, sample_chunks):
    corpus = tmp_path / "corpus"
    save_chunks(corpus / "lc214.jsonl", sample_chunks)
    monkeypatch.setenv("CORPUS_DIR", str(corpus))
    monkeypatch.setenv("RERANKER_MODEL", "nenhum")
    monkeypatch.setenv("LLM_MODEL", "")
    monkeypatch.setenv("DEMO_STATE_DIR", str(tmp_path / "estado"))
    monkeypatch.setenv("READY_ANSWERS_FILE", str(tmp_path / "prontas.json"))
    for cached in (config.get_settings, service.get_retriever, service.get_graph):
        cached.cache_clear()
    yield
    for cached in (config.get_settings, service.get_retriever, service.get_graph):
        cached.cache_clear()


def test_demo_answers_with_articles_without_llm(demo_env):
    app = streamlit_testing.AppTest.from_file("../streamlit_app.py", default_timeout=30)
    app.run()
    assert not app.exception
    app.text_input[0].input("Quem é considerado nanoempreendedor?")
    app.button(key="perguntar").click().run()
    assert not app.exception
    text = " ".join(m.value for m in app.markdown)
    assert "artigos da lei" in text
    assert any("LC 214/2025, art. 26" in e.label for e in app.expander)


def test_demo_refuses_planning(demo_env):
    app = streamlit_testing.AppTest.from_file("../streamlit_app.py", default_timeout=30)
    app.run()
    app.text_input[0].input("Vale a pena sair do Simples Nacional por causa da reforma?")
    app.button(key="perguntar").click().run()
    text = " ".join(m.value for m in app.markdown)
    assert "planejamento tributário" in text


def test_edit_after_example_is_kept(demo_env):
    app = streamlit_testing.AppTest.from_file("../streamlit_app.py", default_timeout=30)
    app.run()
    app.button(key="ex0").click().run()  # primeiro exemplo
    assert app.text_input[0].value == app.button(key="ex0").label
    app.text_input[0].input("Quem é considerado nanoempreendedor?")
    app.button(key="perguntar").click().run()
    assert not app.exception
    assert not any("Escreva uma pergunta" in w.value for w in app.warning)
    assert any("art. 26" in e.label for e in app.expander)


def test_money_is_not_rendered_as_math(demo_env):
    app = streamlit_testing.AppTest.from_file("../streamlit_app.py", default_timeout=30)
    app.run()
    app.text_input[0].input("Qual o redutor social no aluguel residencial?")
    app.button(key="perguntar").click().run()
    shown = " ".join(m.value for m in app.markdown)
    assert "R\\$" in shown and "R$" not in shown.replace("R\\$", "")


def test_example_answers_without_pressing_ask(demo_env):
    app = streamlit_testing.AppTest.from_file("../streamlit_app.py", default_timeout=30)
    app.run()
    app.button(key="ex2").click().run()
    assert not app.exception
    assert app.text_input[0].value == app.button(key="ex2").label
    shown = " ".join(m.value for m in app.markdown)
    assert "Artigos da lei, sem resumo" in shown or "Sem base na lei" in shown
