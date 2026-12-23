from rag_reforma.config import PROJECT_ROOT
from rag_reforma.evaluation.dataset import load_dataset
from rag_reforma.evaluation.metrics import article_key
from rag_reforma.retrieval.bm25 import BM25, Tokenizer, fold
from rag_reforma.retrieval.search import Hit, OpenGate, SearchIndex


def test_tokenizer_folds_and_stems():
    tok = Tokenizer()
    assert fold("Contribuição") == "contribuicao"
    assert tok("alíquotas") == tok("aliquota")
    assert "0,9%" in tok("alíquota de 0,9% em 2026")
    assert "2026" in tok("alíquota de 0,9% em 2026")
    assert tok("o art. 26 da lei") == ["26"]


def test_bm25_prefers_rare_terms():
    bm = BM25(["regime regular do IBS", "nanoempreendedor não é contribuinte", "regime do IBS"])
    assert bm.top("quem é nanoempreendedor", 1)[0][0] == 1


def test_glossary_expands_popular_terms(glossary):
    expanded = glossary.expand("O imposto do pecado vai incidir sobre o quê?")
    assert "Imposto Seletivo" in expanded
    assert "devolução personalizada" in glossary.expand("como funciona o cashback?")
    assert glossary.expand("pergunta sem termo do glossário") == "pergunta sem termo do glossário"


def test_search_on_sample_finds_expected_articles(sample_chunks, glossary):
    """Teste de fumaça na amostra de 34 artigos: não é o número do README, que vem do corpus
    inteiro. Serve para pegar regressão na busca e no glossário."""
    index = SearchIndex(sample_chunks)
    available = {article_key(c.source_id, c.artigo) for c in sample_chunks}
    items = [
        i
        for i in load_dataset(PROJECT_ROOT / "eval" / "perguntas.yaml")
        if i.in_scope and available & set(i.artigos)
    ]
    hits = 0
    for item in items:
        found = index.search(item.pergunta, sparse_query=glossary.expand(item.pergunta), k=5)
        keys = [article_key(h.chunk.source_id, h.chunk.artigo) for h in found]
        hits += bool(set(keys) & set(item.artigos))
    assert len(items) >= 25
    assert hits / len(items) >= 0.85


class FakeDense:
    def embed_documents(self, texts):
        return [[float("saúde" in t), float("locação" in t), 1.0] for t in texts]

    def embed_query(self, text):
        return [float("clínica" in text), float("aluguel" in text), 0.1]


def test_hybrid_search_fuses_dense_results(sample_chunks):
    index = SearchIndex(sample_chunks, dense=FakeDense())
    hits = index.search("clínica", k=5)
    assert hits and all(isinstance(h, Hit) for h in hits)
    assert any("saúde" in h.chunk.texto for h in hits)
    assert OpenGate().relevance("x", hits) == 1.0
    assert OpenGate().relevance("x", []) == 0.0


def test_repeated_terms_do_not_double_the_weight():
    bm = BM25(["ano ano ano ano alíquota", "alíquota da CBS em 2026"])
    assert bm.scores("alíquota CBS 2026 ano ano") == bm.scores("alíquota CBS 2026 ano")


def test_year_does_not_pull_generic_terms(glossary):
    expanded = glossary.expand("Qual a alíquota da CBS em 2026?")
    assert expanded == "Qual a alíquota da CBS em 2026?"
    assert "antes do fornecimento" in glossary.expand(
        "Se o cliente pagar antes de eu prestar o serviço?"
    )
