"""Compara configurações de busca numa passada só (`rag-reforma comparar`).

A primeira medição no corpus inteiro achou o artigo certo entre os 30 primeiros em 92% das
perguntas, mas entre os 5 que vão para o LLM em só 78%. Antes de gastar cota com o modelo,
vale descobrir o que está empurrando o artigo certo para baixo. Cada variante muda uma coisa:

- texto citado: a LC 214 altera outras leis (CTN, LC 123, LC 116...) e traz o texto delas
  entre aspas; esses artigos longos falam de Simples, crédito e ISS e podem roubar lugar;
- normas: a EC 132 e a LC 227 também concorrem com a LC 214;
- partes: um artigo longo dividido em partes pode ocupar vários dos 5 lugares;
- e, opcionalmente, vetor denso e reranker reordenando os primeiros.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from rag_reforma.config import Settings
from rag_reforma.evaluation.dataset import EvalItem
from rag_reforma.evaluation.run import evaluate_retrieval
from rag_reforma.fontes import Source
from rag_reforma.graph.build import Retriever
from rag_reforma.ingest.corpus import Chunk, article_to_chunks, load_chunks
from rag_reforma.ingest.pipeline import raw_path
from rag_reforma.ingest.planalto import decode_html, html_to_blocks, parse_articles
from rag_reforma.retrieval.glossary import Glossary
from rag_reforma.retrieval.search import OpenGate, SearchIndex


@dataclass
class Variant:
    name: str
    corpus: str
    max_per_article: int = 0
    source_ids: tuple[str, ...] = ()
    dense: bool = False
    rerank_candidates: int = 0
    extra: dict = field(default_factory=dict)


def lc214_without_quotes(settings: Settings, sources: Sequence[Source]) -> list[Chunk] | None:
    source = next((s for s in sources if s.id == "lc214"), None)
    path = raw_path(settings.raw_dir, source) if source else None
    if not path or not path.exists():
        return None
    blocks, _ = html_to_blocks(decode_html(path.read_bytes()))
    articles = parse_articles(blocks, include_quotes=False)
    return [c for a in articles for c in article_to_chunks(source, a, settings.chunk_max_chars)]


def build_corpora(settings: Settings, sources: Sequence[Source]) -> dict[str, list[Chunk]]:
    current = load_chunks(settings.corpus_dir)
    corpora = {"atual": current}
    clean = lc214_without_quotes(settings, sources)
    if clean is not None:
        corpora["sem citado"] = [c for c in current if c.source_id != "lc214"] + clean
    return corpora


BASE_VARIANTS = [
    Variant("atual", "atual"),
    Variant("1 parte por artigo", "atual", max_per_article=1),
    Variant("só LC 214", "atual", source_ids=("lc214",)),
    Variant("sem texto citado", "sem citado"),
    Variant("sem citado + 1 parte", "sem citado", max_per_article=1),
    Variant("sem citado + só LC 214", "sem citado", source_ids=("lc214",)),
    Variant(
        "sem citado + só LC 214 + 1 parte", "sem citado", max_per_article=1, source_ids=("lc214",)
    ),
]


def _score(summary: dict) -> tuple:
    return (summary["hit_at_k"] or 0, summary["mrr"] or 0, summary["hit_at_30"] or 0)


def compare(
    items: Sequence[EvalItem],
    settings: Settings,
    sources: Sequence[Source],
    gate=None,
    dense_model: str | None = None,
    rerank_candidates: Sequence[int] | int = (),
) -> dict:
    """Roda as variantes e devolve um resumo por variante e as perguntas que erraram na melhor.

    Sem `gate`, mede só a busca (rápido). Com o porteiro, mede também quanto ele aprova e
    barra; as notas ficam em cache e os pares repetidos não custam de novo.
    """
    glossary = Glossary.from_yaml(settings.glossary_file)
    corpora = build_corpora(settings, sources)
    indexes = {name: SearchIndex(chunks) for name, chunks in corpora.items()}

    def run(variant: Variant, index: SearchIndex) -> dict:
        retriever = Retriever(
            index=index,
            glossary=glossary,
            gate=gate or OpenGate(),
            retrieve_k=settings.retrieve_k,
            top_n=settings.top_n,
            min_relevance=settings.gate_min_relevance if gate else 0.0,
            max_per_article=variant.max_per_article,
            source_ids=variant.source_ids,
            rerank_candidates=variant.rerank_candidates,
        )
        report = evaluate_retrieval(items, retriever)
        if gate is None:
            for key in (
                "porteiro_aprova_dentro",
                "porteiro_barra_fora_buscadas",
                "recusa_fora_sem_llm",
            ):
                report["resumo"][key] = None
        return report

    results: dict[str, dict] = {}
    for variant in BASE_VARIANTS:
        if variant.corpus in indexes:
            results[variant.name] = {
                "variante": variant.__dict__,
                **run(variant, indexes[variant.corpus]),
            }

    best_name = max(results, key=lambda n: _score(results[n]["resumo"]))
    best = next(v for v in BASE_VARIANTS if v.name == best_name)

    if dense_model:
        from rag_reforma.retrieval.search import FastEmbedDense

        encoder = FastEmbedDense(dense_model, threads=settings.onnx_threads)
        dense_index = SearchIndex(corpora[best.corpus], dense=encoder)
        variant = Variant(
            f"{best.name} + denso", best.corpus, best.max_per_article, best.source_ids, dense=True
        )
        results[variant.name] = {"variante": variant.__dict__, **run(variant, dense_index)}
    if isinstance(rerank_candidates, int):
        rerank_candidates = (rerank_candidates,) if rerank_candidates else ()
    if gate is not None and hasattr(gate, "rerank"):
        # As notas do reranker ficam em cache entre as variantes, então o tempo da rodada não
        # vale como latência. O tempo de cada N é medido à parte, sem cache, em algumas
        # perguntas (`tempo_sem_cache_s`, coluna s/perg).
        for n in sorted(set(rerank_candidates)):
            variant = Variant(
                f"{best.name} + reranker reordena {n}",
                best.corpus,
                best.max_per_article,
                best.source_ids,
                rerank_candidates=n,
            )
            results[variant.name] = {
                "variante": variant.__dict__,
                **run(variant, indexes[best.corpus]),
            }
            results[variant.name]["resumo"]["tempo_sem_cache_s"] = _uncached_time(
                gate, glossary, indexes[best.corpus], items, settings, variant
            )

    best_name = max(results, key=lambda n: _score(results[n]["resumo"]))
    return {"melhor": best_name, "variantes": results}


def _uncached_time(gate, glossary, index, items, settings, variant, sample: int = 6) -> float:
    """Tempo médio de busca + reordenação + porteiro sem cache, em algumas perguntas."""
    import time

    retriever = Retriever(
        index=index,
        glossary=glossary,
        gate=gate,
        retrieve_k=settings.retrieve_k,
        top_n=settings.top_n,
        max_per_article=variant.max_per_article,
        source_ids=variant.source_ids,
        rerank_candidates=variant.rerank_candidates,
    )
    questions = [i.pergunta for i in items if i.in_scope][:sample]
    saved = dict(getattr(gate, "_cache", {}))
    if hasattr(gate, "_cache"):
        gate._cache.clear()
    start = time.perf_counter()
    for q in questions:
        _, hits = retriever.search(q)
        retriever.judge(q, hits)
    elapsed = (time.perf_counter() - start) / max(len(questions), 1)
    if hasattr(gate, "_cache"):
        gate._cache.update(saved)
    return round(elapsed, 2)


def misses(report: dict) -> list[dict]:
    """Perguntas do escopo cujo artigo esperado ficou fora dos 5 primeiros."""
    out = []
    for r in report["perguntas"]:
        if r["escopo"] == "dentro" and r.get("posicao") is None:
            out.append(
                {
                    "id": r["id"],
                    "posicao_em_30": r.get("posicao_em_30"),
                    "encontrados": r.get("artigos_encontrados", [])[:3],
                }
            )
    return out


def format_table(result: dict) -> str:
    header = f"{'variante':42} {'hit@5':>6} {'hit@30':>7} {'MRR':>6} {'aprova':>7} {'recusa':>7} {'s/perg':>7}"
    lines = [header, "-" * len(header)]

    def fmt(x):
        return "  -  " if x is None else f"{x:.3f}"

    for name, data in result["variantes"].items():
        s = data["resumo"]
        mark = " *" if name == result["melhor"] else ""
        lines.append(
            f"{(name + mark)[:42]:42} {fmt(s['hit_at_k']):>6} {fmt(s['hit_at_30']):>7} "
            f"{fmt(s['mrr']):>6} {fmt(s['porteiro_aprova_dentro']):>7} {fmt(s['recusa_fora_sem_llm']):>7}"
            f" {fmt(s.get('tempo_sem_cache_s', s['busca_p50_s'])):>7}"
        )
    return "\n".join(lines)
