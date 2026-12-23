"""Busca: BM25 sempre, vetor denso opcional, fundidos por RRF; e o porteiro de relevância."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from rag_reforma.ingest.corpus import Chunk
from rag_reforma.retrieval.bm25 import BM25

RRF_K = 60


@dataclass
class Hit:
    chunk: Chunk
    score: float  # posição na busca (RRF ou BM25); só ordena
    bm25: float = 0.0
    dense: float = 0.0


class DenseEncoder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


class SearchIndex:
    """Índice em memória. Com `dense`, a busca densa roda junto e as listas são fundidas."""

    def __init__(
        self,
        chunks: Sequence[Chunk],
        dense: DenseEncoder | None = None,
        dense_vectors: Sequence[Sequence[float]] | None = None,
    ):
        self.chunks = list(chunks)
        self.bm25 = BM25([c.search_text for c in self.chunks])
        self.dense = dense
        self.vectors = dense_vectors
        if dense is not None and self.vectors is None:
            self.vectors = dense.embed_documents([c.search_text for c in self.chunks])

    def __len__(self) -> int:
        return len(self.chunks)

    def search(
        self,
        query: str,
        sparse_query: str | None = None,
        k: int = 30,
        max_per_article: int = 0,
        source_ids: Sequence[str] | None = None,
    ) -> list[Hit]:
        """Busca. `max_per_article` limita quantas partes do mesmo artigo entram (0 = sem
        limite): um artigo longo, dividido em partes, não pode ocupar os 5 lugares sozinho.
        `source_ids` restringe a busca a algumas normas."""
        allowed = set(source_ids) if source_ids else None
        pool = k * 4 if (max_per_article or allowed) else k
        hits = self._rank(query, sparse_query, pool)
        out: list[Hit] = []
        per_article: dict[str, int] = {}
        for hit in hits:
            if allowed and hit.chunk.source_id not in allowed:
                continue
            key = f"{hit.chunk.source_id}:{hit.chunk.artigo}"
            if max_per_article and per_article.get(key, 0) >= max_per_article:
                continue
            per_article[key] = per_article.get(key, 0) + 1
            out.append(hit)
            if len(out) == k:
                break
        return out

    def _rank(self, query: str, sparse_query: str | None, k: int) -> list[Hit]:
        lexical = self.bm25.top(sparse_query or query, k)
        if self.dense is None or not self.vectors:
            return [Hit(self.chunks[i], s, bm25=s) for i, s in lexical]

        qv = self.dense.embed_query(query)
        sims = [cosine(qv, v) for v in self.vectors]
        semantic = sorted(range(len(sims)), key=lambda i: sims[i], reverse=True)[:k]
        fused: dict[int, float] = {}
        for rank, (i, _) in enumerate(lexical):
            fused[i] = fused.get(i, 0.0) + 1 / (RRF_K + rank + 1)
        for rank, i in enumerate(semantic):
            fused[i] = fused.get(i, 0.0) + 1 / (RRF_K + rank + 1)
        bm25_of = dict(lexical)
        order = sorted(fused, key=lambda i: fused[i], reverse=True)[:k]
        return [
            Hit(self.chunks[i], fused[i], bm25=bm25_of.get(i, 0.0), dense=sims[i]) for i in order
        ]


class Gate(Protocol):
    def relevance(self, query: str, hits: Sequence[Hit]) -> float: ...


class OpenGate:
    """Sem porteiro: toda busca com resultado passa, e as outras travas decidem."""

    def relevance(self, query: str, hits: Sequence[Hit]) -> float:
        return 1.0 if hits else 0.0


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


class RerankerGate:
    """O cross-encoder pontua só os `gate_k` primeiros trechos e devolve a maior nota (0..1).

    A ordem dos trechos que vão para o LLM continua a da busca. No rag-acai, medido num
    notebook só com CPU, esse arranjo separou as perguntas fora do escopo a uma fração do
    custo de reordenar tudo (0,8 s contra 3,2 s), e respondeu mais perguntas legítimas.

    `rerank` reordena os N primeiros pela nota do cross-encoder (modo completo). As notas
    ficam em cache por pergunta e trecho, para a comparação de configurações não pagar duas
    vezes o mesmo par.
    """

    def __init__(
        self,
        model_name: str,
        gate_k: int = 3,
        max_chars: int = 600,
        threads: int | None = None,
    ):
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self._model = TextCrossEncoder(model_name, threads=threads)
        self.gate_k = gate_k
        self.max_chars = max_chars
        self._cache: dict[tuple[str, str], float] = {}

    def scores(self, query: str, hits: Sequence[Hit]) -> list[float]:
        missing = [h for h in hits if (query, h.chunk.id) not in self._cache]
        if missing:
            texts = [h.chunk.search_text[: self.max_chars] for h in missing]
            logits = list(self._model.rerank(query, texts, batch_size=min(len(texts), 16)))
            for h, x in zip(missing, logits, strict=True):
                self._cache[(query, h.chunk.id)] = sigmoid(x)
        return [self._cache[(query, h.chunk.id)] for h in hits]

    def relevance(self, query: str, hits: Sequence[Hit]) -> float:
        judged = hits[: self.gate_k]
        return max(self.scores(query, judged), default=0.0)

    def rerank(self, query: str, hits: Sequence[Hit], n: int) -> list[Hit]:
        head, tail = list(hits[:n]), list(hits[n:])
        scored = sorted(zip(self.scores(query, head), head, strict=True), key=lambda x: -x[0])
        return [h for _, h in scored] + tail


class FastEmbedDense:
    """Vetor denso local (ONNX). Modelos E5 pedem os prefixos 'query:' e 'passage:'."""

    def __init__(self, model_name: str, threads: int | None = None):
        from fastembed import TextEmbedding

        self.model_name = model_name
        self._model = TextEmbedding(model_name, threads=threads)
        self._e5 = "e5" in model_name.lower()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        prefixed = [f"passage: {t}" if self._e5 else t for t in texts]
        return [v.tolist() for v in self._model.embed(prefixed, batch_size=32)]

    def embed_query(self, text: str) -> list[float]:
        prefixed = f"query: {text}" if self._e5 else text
        return next(iter(self._model.embed([prefixed]))).tolist()
