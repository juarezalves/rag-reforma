from __future__ import annotations

from pathlib import Path

import pytest

from rag_reforma.config import PROJECT_ROOT
from rag_reforma.fontes import Source
from rag_reforma.graph.build import Retriever
from rag_reforma.ingest.corpus import article_to_chunks
from rag_reforma.ingest.planalto import decode_html, html_to_blocks, parse_articles
from rag_reforma.retrieval.glossary import Glossary
from rag_reforma.retrieval.search import SearchIndex

FIXTURES = Path(__file__).parent / "fixtures"
LC214 = Source(
    id="lc214",
    sigla="LC 214/2025",
    titulo="Lei Complementar nº 214, de 16 de janeiro de 2025",
    url="https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214compilado.htm",
)


@pytest.fixture(scope="session")
def sample_articles():
    html = decode_html((FIXTURES / "lc214_amostra.html").read_bytes())
    blocks, _ = html_to_blocks(html)
    return parse_articles(blocks)


@pytest.fixture(scope="session")
def sample_chunks(sample_articles):
    return [c for a in sample_articles for c in article_to_chunks(LC214, a)]


@pytest.fixture(scope="session")
def glossary():
    return Glossary.from_yaml(PROJECT_ROOT / "data" / "glossario.yaml")


@pytest.fixture()
def retriever(sample_chunks, glossary):
    return Retriever(
        index=SearchIndex(sample_chunks), glossary=glossary, top_n=5, min_relevance=0.0
    )


class FakeMessage:
    def __init__(self, content: str):
        self.content = content


class FakeLLM:
    """Responde em ordem; registra as mensagens recebidas."""

    def __init__(self, *answers: str):
        self.answers = list(answers)
        self.calls: list = []

    def invoke(self, messages):
        self.calls.append(messages)
        return FakeMessage(self.answers.pop(0) if self.answers else "NAO_SEI")


class FailingLLM:
    def invoke(self, messages):
        raise RuntimeError("429 quota exceeded")


@pytest.fixture()
def fake_llm():
    return FakeLLM
