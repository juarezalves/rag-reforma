"""Grafo LangGraph: travar, buscar, checar se a lei cobre, responder ou dizer que não sabe.

    START -> guard --(planejamento)--------------------------------------------> abstain
               |
               v
            retrieve -> gate --(lei cobre)--> generate --(citação e números ok)--> END
               ^           |                     |
               |      (fraco, ainda pode         +--(NAO_SEI, sem citação válida)--> abstain
               |       tentar)                                                        |
               +-- rewrite <+--(fraco, sem tentativas)------------------------------> abstain -> END

O fluxo é fixo de propósito, como no rag-acai: para quem toma decisão com dinheiro, um
caminho previsível e auditável vale mais do que um agente escolhendo ferramentas.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import wraps
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from rag_reforma.graph.citations import (
    Citation,
    clean_markup,
    format_context,
    is_abstention,
    validate_answer,
)
from rag_reforma.graph.guards import PLANNING_MESSAGE, PLANNING_REASON, asks_tax_planning
from rag_reforma.graph.prompts import (
    ABSTAIN_MESSAGE,
    ANSWER_SYSTEM,
    ANSWER_USER,
    OFF_TOPIC_TOKEN,
    REWRITE_SYSTEM,
    wrap_question,
)
from rag_reforma.retrieval.glossary import Glossary
from rag_reforma.retrieval.search import Gate, Hit, OpenGate, SearchIndex

Status = Literal["answered", "abstained"]

# O cross-encoder e o modelo denso não são feitos para chamadas paralelas. A trava cobre só
# a busca e o porteiro: as chamadas ao LLM ficam fora dela, para que uma pergunta lenta no
# provedor não deixe os outros visitantes da demo esperando.
_model_lock = threading.RLock()


def add_timings(left: dict[str, float] | None, right: dict[str, float] | None) -> dict[str, float]:
    merged = dict(left or {})
    for stage, seconds in (right or {}).items():
        merged[stage] = merged.get(stage, 0.0) + seconds
    return merged


def timed(stage: str, node: Callable[[dict], dict]) -> Callable[[dict], dict]:
    @wraps(node)
    def wrapper(state):
        start = time.perf_counter()
        update = node(state)
        return {**update, "timings": {stage: time.perf_counter() - start}}

    return wrapper


class RagState(TypedDict, total=False):
    question: str
    query: str
    sparse_query: str
    candidates: list[Hit]
    context: list[Hit]
    top_score: float
    attempts: int
    answer: str
    citations: list[Citation]
    removed: list[str]
    status: Status
    abstain_reason: str
    abstain_message: str
    timings: Annotated[dict[str, float], add_timings]


@dataclass
class Retriever:
    """Busca e porteiro, usados pelo grafo e também sem LLM (modo trechos e avaliação)."""

    index: SearchIndex
    glossary: Glossary
    gate: Gate = field(default_factory=OpenGate)
    retrieve_k: int = 30
    top_n: int = 5
    min_relevance: float = 0.05
    max_per_article: int = 0
    source_ids: tuple[str, ...] = ()
    rerank_candidates: int = 0  # >0: o reranker reordena os N primeiros (modo completo)

    def search(self, query: str) -> tuple[str, list[Hit]]:
        with _model_lock:
            return self._search(query)

    def _search(self, query: str) -> tuple[str, list[Hit]]:
        sparse_query = self.glossary.expand(query)
        hits = self.index.search(
            query,
            sparse_query=sparse_query,
            k=self.retrieve_k,
            max_per_article=self.max_per_article,
            source_ids=self.source_ids or None,
        )
        if self.rerank_candidates and hasattr(self.gate, "rerank"):
            hits = self.gate.rerank(query, hits, self.rerank_candidates)
        return sparse_query, hits

    def judge(self, query: str, candidates: list[Hit]) -> tuple[float, list[Hit]]:
        with _model_lock:
            score = self.gate.relevance(query, candidates)
        context = candidates[: self.top_n] if score >= self.min_relevance else []
        return score, context


@dataclass
class RagDeps:
    retriever: Retriever
    llm: object  # BaseChatModel
    max_rewrites: int = 1


def _text(message) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(part.get("text", "") for part in content if isinstance(part, dict))


def is_off_topic(line: str) -> bool:
    """A reescrita respondeu FORA, mesmo com pontuação ou markdown em volta.

    "Fora do Simples, como fica?" segue como consulta: só a palavra em maiúsculas abre a
    frase, e a linha que é só a palavra conta em qualquer caixa.
    """
    words = re.sub(r"[^\w\s]", " ", line).split()
    if not words:
        return False
    return words[0] == OFF_TOPIC_TOKEN or (len(words) == 1 and words[0].upper() == OFF_TOPIC_TOKEN)


def build_graph(deps: RagDeps):
    r = deps.retriever

    def guard(state: RagState) -> RagState:
        if asks_tax_planning(state["question"]):
            return {"abstain_reason": PLANNING_REASON, "abstain_message": PLANNING_MESSAGE}
        return {}

    def after_guard(state: RagState) -> Literal["retrieve", "abstain"]:
        return "abstain" if state.get("abstain_reason") else "retrieve"

    def retrieve(state: RagState) -> RagState:
        query = state.get("query") or state["question"]
        sparse_query, candidates = r.search(query)
        return {"query": query, "sparse_query": sparse_query, "candidates": candidates}

    def gate(state: RagState) -> RagState:
        score, context = r.judge(state["query"], state["candidates"])
        return {"context": context, "top_score": score}

    def grade(state: RagState) -> Literal["generate", "rewrite", "abstain"]:
        if state["context"]:
            return "generate"
        if state.get("attempts", 0) < deps.max_rewrites:
            return "rewrite"
        return "abstain"

    def rewrite(state: RagState) -> RagState:
        msg = deps.llm.invoke(
            [SystemMessage(REWRITE_SYSTEM), HumanMessage(wrap_question(state["question"]))]
        )
        text = _text(msg).strip()
        new_query = text.splitlines()[0].strip() if text else state["question"]
        update: RagState = {"query": new_query, "attempts": state.get("attempts", 0) + 1}
        if is_off_topic(new_query):
            update["abstain_reason"] = "reescrita julgou a pergunta fora do tema"
        return update

    def after_rewrite(state: RagState) -> Literal["retrieve", "abstain"]:
        return "abstain" if state.get("abstain_reason") else "retrieve"

    def generate(state: RagState) -> RagState:
        context = state["context"]
        msg = deps.llm.invoke(
            [
                SystemMessage(ANSWER_SYSTEM),
                HumanMessage(
                    ANSWER_USER.format(context=format_context(context), question=state["question"])
                ),
            ]
        )
        raw = clean_markup(_text(msg)).strip()
        if is_abstention(raw):
            reason = "modelo não achou resposta nos trechos"
            return {"status": "abstained", "abstain_reason": reason}
        answer, citations, removed = validate_answer(raw, context)
        if not citations:
            reason = "resposta sem citação válida"
            if removed and all(x.startswith("número") for x in removed):
                reason = "resposta com número que não está na lei"
            return {"status": "abstained", "abstain_reason": reason, "removed": removed}
        return {"answer": answer, "citations": citations, "status": "answered", "removed": removed}

    def after_generate(state: RagState) -> Literal["abstain", "__end__"]:
        return "abstain" if state.get("status") == "abstained" else END

    def abstain(state: RagState) -> RagState:
        reason = state.get("abstain_reason") or "nenhum trecho passou do limiar de relevância"
        return {
            "answer": state.get("abstain_message") or ABSTAIN_MESSAGE,
            "citations": [],
            "status": "abstained",
            "abstain_reason": reason,
        }

    graph = StateGraph(RagState)
    graph.add_node("guard", guard)
    graph.add_node("retrieve", timed("retrieve", retrieve))
    graph.add_node("gate", timed("gate", gate))
    graph.add_node("rewrite", timed("rewrite", rewrite))
    graph.add_node("generate", timed("generate", generate))
    graph.add_node("abstain", abstain)

    graph.add_edge(START, "guard")
    graph.add_conditional_edges("guard", after_guard, ["retrieve", "abstain"])
    graph.add_edge("retrieve", "gate")
    graph.add_conditional_edges("gate", grade, ["generate", "rewrite", "abstain"])
    graph.add_conditional_edges("rewrite", after_rewrite, ["retrieve", "abstain"])
    graph.add_conditional_edges("generate", after_generate, ["abstain", END])
    graph.add_edge("abstain", END)
    return graph.compile()
