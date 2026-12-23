import shutil

from rag_reforma.config import PROJECT_ROOT, Settings
from rag_reforma.evaluation.compare import compare, format_table, misses
from rag_reforma.evaluation.dataset import load_dataset
from rag_reforma.fontes import load_sources
from rag_reforma.graph.build import Retriever
from rag_reforma.ingest.corpus import Chunk, save_chunks
from rag_reforma.retrieval.search import Hit, SearchIndex

from .conftest import FIXTURES


def chunk(source, artigo, parte, texto):
    return Chunk(
        id=f"{source}:{artigo}:{parte}",
        source_id=source,
        sigla=source,
        artigo=artigo,
        rotulo=f"{source}, art. {artigo}",
        caminho="",
        url="https://x",
        texto=texto,
        parte=parte,
        partes=3,
    )


CHUNKS = [
    chunk("lc214", "10", 1, "split payment split payment pagamento"),
    chunk("lc214", "10", 2, "split payment liquidação"),
    chunk("lc214", "10", 3, "split payment cartão"),
    chunk("lc214", "31", 1, "split payment recolhimento"),
    chunk("lc227", "5", 1, "split payment comitê gestor"),
]


def test_one_part_per_article():
    index = SearchIndex(CHUNKS)
    keys = [h.chunk.id for h in index.search("split payment", k=5)]
    assert sum(k.startswith("lc214:10:") for k in keys) == 3
    keys = [h.chunk.id for h in index.search("split payment", k=5, max_per_article=1)]
    assert sum(k.startswith("lc214:10:") for k in keys) == 1
    assert "lc214:31:1" in keys


def test_source_filter():
    index = SearchIndex(CHUNKS)
    hits = index.search("split payment comitê", k=5, source_ids=["lc214"])
    assert hits and all(h.chunk.source_id == "lc214" for h in hits)


class ReorderGate:
    def relevance(self, query, hits):
        return 0.9

    def rerank(self, query, hits, n):
        head = sorted(hits[:n], key=lambda h: h.chunk.artigo != "31")
        return head + list(hits[n:])


def test_reranker_reorders_first_candidates(glossary):
    r = Retriever(SearchIndex(CHUNKS), glossary, gate=ReorderGate(), rerank_candidates=5)
    _, hits = r.search("split payment")
    assert isinstance(hits[0], Hit) and hits[0].chunk.artigo == "31"


def test_compare_on_sample(tmp_path, sample_chunks):
    raw, corpus = tmp_path / "raw", tmp_path / "corpus"
    raw.mkdir()
    shutil.copy(FIXTURES / "lc214_amostra.html", raw / "lc214.html")
    save_chunks(corpus / "lc214.jsonl", sample_chunks)
    settings = Settings(raw_dir=raw, corpus_dir=corpus)
    items = load_dataset(PROJECT_ROOT / "eval" / "perguntas.yaml")
    result = compare(items, settings, load_sources(settings.sources_file))
    names = list(result["variantes"])
    assert names[0] == "atual" and "sem texto citado" in names
    table = format_table(result)
    assert "hit@5" in table and result["melhor"] in table
    assert isinstance(misses(result["variantes"]["atual"]), list)


class CachingGate(ReorderGate):
    def __init__(self):
        self._cache = {}

    def rerank(self, query, hits, n):
        self._cache[(query, "x")] = 1.0
        return list(hits)


def test_compare_reorder_variants_report_time(tmp_path, sample_chunks):
    raw, corpus = tmp_path / "raw", tmp_path / "corpus"
    raw.mkdir()
    shutil.copy(FIXTURES / "lc214_amostra.html", raw / "lc214.html")
    save_chunks(corpus / "lc214.jsonl", sample_chunks)
    settings = Settings(raw_dir=raw, corpus_dir=corpus)
    items = load_dataset(PROJECT_ROOT / "eval" / "perguntas.yaml")
    result = compare(
        items,
        settings,
        load_sources(settings.sources_file),
        gate=CachingGate(),
        rerank_candidates=[10, 5],
    )
    reorder = [n for n in result["variantes"] if "reordena" in n]
    assert [n.split()[-1] for n in reorder] == ["5", "10"]
    assert all("tempo_sem_cache_s" in result["variantes"][n]["resumo"] for n in reorder)
    assert "s/perg" in format_table(result)
