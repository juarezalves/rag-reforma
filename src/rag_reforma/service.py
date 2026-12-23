"""Monta as dependências reais a partir da configuração e expõe `ask` e `ask_extractive`."""

from __future__ import annotations

import hashlib
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

from rag_reforma.config import Settings, get_settings
from rag_reforma.graph.build import RagDeps, Retriever, build_graph
from rag_reforma.graph.citations import Citation
from rag_reforma.graph.guards import (
    PLANNING_MESSAGE,
    PLANNING_REASON,
    asks_tax_planning,
    clean_question,
)
from rag_reforma.graph.prompts import ABSTAIN_MESSAGE
from rag_reforma.ingest.corpus import Chunk, load_chunks
from rag_reforma.llm import redact
from rag_reforma.retrieval.glossary import Glossary
from rag_reforma.retrieval.search import OpenGate, RerankerGate, SearchIndex

log = logging.getLogger(__name__)

EXTRACTIVE_INTRO = (
    "Agora não consigo escrever um resumo, mas estes são os artigos da lei que tratam da "
    "sua pergunta. O texto completo está no link de cada um."
)


def _dense_cache(settings: Settings, chunks: list[Chunk]) -> Path:
    # O vetor é calculado sobre search_text (rótulo, títulos e texto); o hash usa o mesmo.
    joined = "\x1f".join(c.id + "\x1e" + c.search_text for c in chunks)
    digest = hashlib.sha256(joined.encode()).hexdigest()[:12]
    slug = settings.dense_model.replace("/", "_")
    return settings.index_dir / f"denso-{slug}-{digest}.npy"


def make_index(settings: Settings) -> SearchIndex:
    chunks = load_chunks(settings.corpus_dir)
    if not chunks:
        raise RuntimeError(
            f"Corpus vazio em {settings.corpus_dir}. Rode `rag-reforma baixar` e "
            "`rag-reforma processar`."
        )
    if not settings.uses_dense:
        return SearchIndex(chunks)

    import numpy as np

    from rag_reforma.retrieval.search import FastEmbedDense

    dense = FastEmbedDense(settings.dense_model, threads=settings.onnx_threads)
    cache = _dense_cache(settings, chunks)
    if cache.exists():
        vectors = np.load(cache).tolist()
    else:
        vectors = dense.embed_documents([c.search_text for c in chunks])
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, np.asarray(vectors, dtype="float32"))
    return SearchIndex(chunks, dense=dense, dense_vectors=vectors)


def make_gate(settings: Settings):
    if not settings.uses_reranker:
        return OpenGate()
    return RerankerGate(
        settings.reranker_model,
        gate_k=settings.gate_k,
        max_chars=settings.rerank_max_chars,
        threads=settings.reranker_threads,
    )


def make_llm(settings: Settings):
    if not settings.llm_model:
        raise RuntimeError(
            "Defina LLM_MODEL no .env, no formato provedor:modelo "
            "(ex.: google_genai:gemini-3.5-flash-lite ou groq:openai/gpt-oss-120b)."
        )
    from langchain.chat_models import init_chat_model

    from rag_reforma.llm import RetryingLLM

    llm = init_chat_model(
        settings.llm_model,
        temperature=settings.llm_temperature,
        timeout=settings.llm_timeout_s,
        max_retries=0,  # as novas tentativas ficam com o RetryingLLM, que espera mais
    )
    return RetryingLLM(llm, waits=settings.retry_waits)


PROVIDER_SETUP = {
    # prefixo do LLM_MODEL: (pacote, extra do pip, variáveis de chave aceitas)
    "google_genai": ("langchain_google_genai", "gemini", ("GOOGLE_API_KEY", "GEMINI_API_KEY")),
    "groq": ("langchain_groq", "groq", ("GROQ_API_KEY",)),
    "openai": ("langchain_openai", "openai", ("OPENAI_API_KEY",)),
    "anthropic": ("langchain_anthropic", "anthropic", ("ANTHROPIC_API_KEY",)),
}


def check_setup(settings: Settings, call_model: bool = True) -> list[tuple[str, bool, str]]:
    """Confere o que o modo completo precisa, na ordem em que costuma falhar.

    Nunca mostra a chave: diz só se a variável existe e quantos caracteres tem.
    """
    import importlib.util
    import os

    checks: list[tuple[str, bool, str]] = []
    env_path = settings.model_config.get("env_file")
    model = (settings.llm_model or "").strip()
    has_env = bool(env_path and Path(env_path).exists())
    # Sem .env ainda dá para configurar por variável de ambiente (é o caso da demo publicada).
    checks.append((".env", has_env or bool(model), str(env_path) if has_env else "não existe"))
    checks.append(("LLM_MODEL", bool(model), model or "vazio: defina no .env"))
    if not model:
        return checks
    provider = model.split(":", 1)[0] if ":" in model else ""
    if provider not in PROVIDER_SETUP:
        checks.append(
            ("provedor", False, f"'{provider or model}': use provedor:modelo, ex. google_genai:...")
        )
        return checks
    package, extra, keys = PROVIDER_SETUP[provider]
    installed = importlib.util.find_spec(package) is not None
    checks.append(
        (
            "pacote do provedor",
            installed,
            package if installed else f'falta: pip install -e ".[{extra}]"',
        )
    )
    found = [k for k in keys if os.environ.get(k, "").strip()]
    detail = (
        f"{found[0]} com {len(os.environ[found[0]].strip())} caracteres"
        if found
        else f"nenhuma destas no .env: {', '.join(keys)}"
    )
    checks.append(("chave", bool(found), detail))
    if not (installed and found and call_model):
        return checks
    try:
        from langchain_core.messages import HumanMessage

        reply = make_llm(settings).invoke([HumanMessage("Responda só: OK")])
        text = reply.content if isinstance(reply.content, str) else str(reply.content)
        checks.append(("chamada ao modelo", True, text.strip()[:60]))
    except Exception as exc:
        detail = redact(f"{type(exc).__name__}: {str(exc)[:300]}")
        checks.append(("chamada ao modelo", False, detail))
    return checks


@lru_cache
def get_retriever() -> Retriever:
    settings = get_settings()
    return Retriever(
        index=make_index(settings),
        glossary=Glossary.from_yaml(settings.glossary_file),
        gate=make_gate(settings),
        retrieve_k=settings.retrieve_k,
        top_n=settings.top_n,
        min_relevance=settings.gate_min_relevance if settings.uses_reranker else 0.0,
        max_per_article=settings.max_per_article,
        source_ids=settings.source_ids,
        rerank_candidates=settings.rerank_candidates if settings.uses_reranker else 0,
    )


@lru_cache
def get_graph():
    settings = get_settings()
    deps = RagDeps(
        retriever=get_retriever(),
        llm=make_llm(settings),
        max_rewrites=settings.max_rewrites,
    )
    return build_graph(deps)


def ask(question: str, graph=None) -> dict[str, Any]:
    graph = graph or get_graph()
    # A trava dos modelos locais fica dentro do Retriever, só na busca e no porteiro.
    state = graph.invoke({"question": clean_question(question)})
    return {
        "pergunta": question,
        "resposta": state["answer"],
        "status": state["status"],
        "modo": "completo",
        "fontes": [c.model_dump() for c in state.get("citations", [])],
        "consulta_usada": state.get("query"),
        "relevancia": round(state.get("top_score", 0.0), 3),
        "motivo_da_recusa": state.get("abstain_reason"),
        "frases_cortadas": state.get("removed", []),
        # Artigos que foram ao LLM: separa erro de busca (artigo não veio) de erro de resposta.
        "contexto": [f"{h.chunk.source_id}:{h.chunk.artigo}" for h in state.get("context", [])],
        "tempos": {k: round(v, 3) for k, v in state.get("timings", {}).items()},
    }


def ask_extractive(question: str, retriever: Retriever | None = None, n: int = 3) -> dict:
    """Sem LLM: devolve os artigos mais relevantes, na íntegra até ~900 caracteres.

    É o que a demo mostra quando a cota do dia acaba ou o provedor do modelo falha. As mesmas
    travas valem: pedido de planejamento é recusado e o porteiro precisa aprovar a busca.
    """
    base = {"pergunta": question, "modo": "trechos", "fontes": []}
    if asks_tax_planning(question):
        return {
            **base,
            "resposta": PLANNING_MESSAGE,
            "status": "abstained",
            "motivo_da_recusa": PLANNING_REASON,
        }
    retriever = retriever or get_retriever()
    question = clean_question(question)
    _, candidates = retriever.search(question)
    score, context = retriever.judge(question, candidates)
    if not context:
        return {
            **base,
            "resposta": ABSTAIN_MESSAGE,
            "status": "abstained",
            "motivo_da_recusa": "nenhum trecho passou do limiar de relevância",
        }
    fontes = []
    for i, hit in enumerate(context[:n], start=1):
        c = hit.chunk
        fontes.append(
            Citation(
                number=i,
                source_id=c.source_id,
                rotulo=c.rotulo,
                sigla=c.sigla,
                artigo=c.artigo,
                caminho=c.caminho,
                url=c.url,
                trecho=c.texto[:900] + ("…" if len(c.texto) > 900 else ""),
            ).model_dump()
        )
    return {
        **base,
        "resposta": EXTRACTIVE_INTRO,
        "status": "answered",
        "relevancia": round(score, 3),
        "fontes": fontes,
    }
