"""Métricas de busca, de travas e de resposta."""

from __future__ import annotations

import statistics
from collections.abc import Sequence


def article_key(source_id: str, artigo: str) -> str:
    return f"{source_id}:{artigo}"


def first_hit_rank(found: Sequence[str], expected: Sequence[str]) -> int | None:
    """Posição (1..n) do primeiro trecho de um artigo esperado; None se não aparece."""
    wanted = set(expected)
    for rank, key in enumerate(found, start=1):
        if key in wanted:
            return rank
    return None


def rate(values: Sequence[bool]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None


def mrr(ranks: Sequence[int | None]) -> float | None:
    if not ranks:
        return None
    return round(sum(1 / r for r in ranks if r) / len(ranks), 3)


def percentile(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return round(values[0], 3)
    return round(statistics.quantiles(values, n=100, method="inclusive")[int(q) - 1], 3)
