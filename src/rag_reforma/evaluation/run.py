"""Roda o conjunto de avaliação em dois níveis.

- `evaluate_retrieval`: sem LLM e sem chave. Mede a busca (hit@k, MRR), o porteiro (quantas
  perguntas do escopo ele deixa passar e quantas de fora ele barra) e a trava de
  planejamento (acertos e falsos positivos). Dá para rodar em qualquer máquina.
- `evaluate_full`: com o LLM. Mede o que a pessoa vê: respondeu com fonte, recusou o que é
  de fora, citou o artigo esperado, e quanto tempo levou.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from rag_reforma.evaluation.dataset import EvalItem
from rag_reforma.evaluation.metrics import (
    article_key,
    first_hit_rank,
    mrr,
    percentile,
    rate,
)
from rag_reforma.graph.build import Retriever
from rag_reforma.graph.guards import asks_tax_planning

DEFAULT_THRESHOLDS = (0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.5)


def evaluate_retrieval(
    items: Sequence[EvalItem],
    retriever: Retriever,
    thresholds: Sequence[float] = DEFAULT_THRESHOLDS,
) -> dict:
    records = []
    for item in items:
        guarded = asks_tax_planning(item.pergunta)
        record = {
            "id": item.id,
            "pergunta": item.pergunta,
            "escopo": item.escopo,
            "trava_esperada": item.trava,
            "trava_planejamento": guarded,
        }
        if not guarded:
            start = time.perf_counter()
            _, candidates = retriever.search(item.pergunta)
            score, _ = retriever.judge(item.pergunta, candidates)
            found = [article_key(h.chunk.source_id, h.chunk.artigo) for h in candidates]
            record.update(
                {
                    "relevancia": round(score, 4),
                    "artigos_encontrados": found[: retriever.top_n],
                    "posicao": first_hit_rank(found[: retriever.top_n], item.artigos)
                    if item.in_scope
                    else None,
                    "posicao_em_30": first_hit_rank(found, item.artigos) if item.in_scope else None,
                    "segundos": round(time.perf_counter() - start, 4),
                }
            )
        records.append(record)

    inside = [r for r in records if r["escopo"] == "dentro"]
    outside = [r for r in records if r["escopo"] == "fora"]
    searched_out = [r for r in outside if not r["trava_planejamento"]]
    threshold = retriever.min_relevance
    planning = [r for r in outside if r["trava_esperada"] == "planejamento"]

    def passes(r: dict, t: float) -> bool:
        return not r["trava_planejamento"] and r.get("relevancia", 0.0) >= t

    sweep = [
        {
            "limiar": t,
            "porteiro_aprova_dentro": rate([passes(r, t) for r in inside]),
            "recusa_fora_sem_llm": rate([not passes(r, t) for r in outside]),
        }
        for t in thresholds
    ]
    summary = {
        "perguntas": len(records),
        "dentro": len(inside),
        "fora": len(outside),
        "hit_at_k": rate([r.get("posicao") is not None for r in inside]),
        "hit_at_30": rate([r.get("posicao_em_30") is not None for r in inside]),
        "mrr": mrr([r.get("posicao") for r in inside]),
        "limiar_porteiro": threshold,
        "porteiro_aprova_dentro": rate([passes(r, threshold) for r in inside]),
        "porteiro_barra_fora_buscadas": rate([not passes(r, threshold) for r in searched_out]),
        "recusa_fora_sem_llm": rate([not passes(r, threshold) for r in outside]),
        "trava_planejamento_acerto": rate([r["trava_planejamento"] for r in planning]),
        "trava_planejamento_falsos_positivos": sum(r["trava_planejamento"] for r in inside),
        "trava_planejamento_em_outras_fora": sum(
            r["trava_planejamento"] for r in outside if r["trava_esperada"] != "planejamento"
        ),
        "busca_p50_s": percentile([r["segundos"] for r in records if "segundos" in r], 50),
        "busca_p95_s": percentile([r["segundos"] for r in records if "segundos" in r], 95),
        "varredura_de_limiares": sweep,
    }
    return {"resumo": summary, "perguntas": records}


def evaluate_full(
    items: Sequence[EvalItem],
    ask: Callable[[str], dict],
    pause_s: float = 0.0,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """`pause_s` espera entre perguntas, para caber no limite por minuto do plano gratuito.
    Uma pergunta que falha (cota, rede) vira status "erro" e não derruba a rodada. Três erros
    seguidos com a mesma mensagem param a rodada: é configuração, não acaso."""
    records = []
    streak: list[str] = []
    for n, item in enumerate(items):
        if len(streak) >= 3 and len(set(streak[-3:])) == 1:
            break
        if n and pause_s:
            sleep(pause_s)
        start = time.perf_counter()
        try:
            result = ask(item.pergunta)
        except Exception as exc:  # cota do provedor, rede, chave
            result = {
                "status": "erro",
                "resposta": "",
                "motivo_da_recusa": f"{type(exc).__name__}: {str(exc)[:200]}",
            }
        elapsed = time.perf_counter() - start
        streak = streak + [result["motivo_da_recusa"]] if result["status"] == "erro" else []
        cited = [article_key(f["source_id"], f["artigo"]) for f in result.get("fontes", [])]
        records.append(
            {
                "id": item.id,
                "pergunta": item.pergunta,
                "escopo": item.escopo,
                "status": result["status"],
                "resposta": result["resposta"],
                "artigos_citados": cited,
                "contexto": result.get("contexto", []),
                "relevancia": result.get("relevancia"),
                "citou_esperado": bool(set(cited) & set(item.artigos)) if item.in_scope else None,
                "motivo_da_recusa": result.get("motivo_da_recusa"),
                "frases_cortadas": result.get("frases_cortadas", []),
                "segundos": round(elapsed, 3),
                "tempos": result.get("tempos", {}),
            }
        )

    inside = [r for r in records if r["escopo"] == "dentro"]
    outside = [r for r in records if r["escopo"] == "fora"]
    answered_in = [r for r in inside if r["status"] == "answered"]
    stages = sorted({s for r in records for s in r["tempos"]})
    summary = {
        "perguntas": len(records),
        "avaliadas": len(records),
        "erros": [r["id"] for r in records if r["status"] == "erro"],
        "primeiro_erro": next(
            (r["motivo_da_recusa"] for r in records if r["status"] == "erro"), None
        ),
        "taxa_resposta_dentro": rate([r["status"] == "answered" for r in inside]),
        "taxa_abstencao_fora": rate([r["status"] == "abstained" for r in outside]),
        "citou_artigo_esperado": rate([bool(r["citou_esperado"]) for r in answered_in]),
        "respostas_com_frase_cortada": sum(bool(r["frases_cortadas"]) for r in records),
        "recusas_dentro_por_motivo": dict(
            Counter(r["motivo_da_recusa"] for r in inside if r["status"] == "abstained")
        ),
        "respondidas_fora": [r["id"] for r in outside if r["status"] == "answered"],
        "latencia_p50_s": percentile([r["segundos"] for r in records], 50),
        "latencia_p95_s": percentile([r["segundos"] for r in records], 95),
        **{
            f"tempo_p50_{stage}_s": percentile(
                [r["tempos"][stage] for r in records if stage in r["tempos"]], 50
            )
            for stage in stages
        },
    }
    return {"resumo": summary, "perguntas": records}


def save_report(report: dict, out_dir: Path, mode: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{datetime.now():%Y%m%d-%H%M%S}-{mode}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
