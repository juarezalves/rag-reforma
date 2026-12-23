"""Contexto numerado para o LLM e as duas travas sobre a resposta: citação e números.

1. Citação: frase que cita um trecho que não existe sai inteira; resposta sem nenhuma
   citação válida não é entregue (herdado do rag-acai).
2. Números: alíquota, valor em reais, percentual ou ano que a frase afirma precisa estar
   escrito nos trechos que ela cita. Se não estiver, a frase sai. Numa lei de impostos, um
   número errado é o pior erro possível, e checar isso não depende do modelo obedecer.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from pydantic import BaseModel

from rag_reforma.retrieval.bm25 import fold
from rag_reforma.retrieval.search import Hit

CITATION = re.compile(r"\[(\d+(?:\s*[-–,]\s*\d+)*)\]")
_SENTENCE_SPLIT = re.compile(r"((?<=[.!?])[ \t]+|\n)")
_MAX_RANGE = 20
ABSTAIN_TOKEN = "NAO_SEI"

# Percentual (0,9%, 60 %), valor em reais (R$ 600,00), pontos percentuais e anos de 1990 a 2099.
NUMBER_FACT = re.compile(
    r"R\$\s*\d{1,3}(?:\.\d{3})*(?:,\d+)?"
    r"|\d+(?:[.,]\d+)?\s*(?:%|por cento|p\.\s?p\.|pontos? percentua(?:l|is))"
    r"|\b(?:19[9]\d|20\d{2})\b"
)


class Citation(BaseModel):
    number: int
    source_id: str
    rotulo: str
    sigla: str
    artigo: str
    caminho: str
    url: str
    trecho: str


_MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK = re.compile(r"\[([^\]]+)\]\((?:[^)]*)\)")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_HTML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")


def clean_markup(text: str) -> str:
    """Tira da resposta do modelo imagens, links, endereços e marcação HTML.

    A demo mostra a resposta como Markdown. Sem isso, uma pergunta com instrução embutida
    poderia fazer aparecer um link para um site falso, ou uma imagem externa, numa página
    que se apresenta como o texto da lei. As citações [1], [2] não têm parênteses depois e
    ficam como estão.
    """
    text = _MD_IMAGE.sub("", text)
    text = _MD_LINK.sub(r"\1", text)
    text = _URL.sub("", text)
    return _HTML_TAG.sub("", text)


def format_context(hits: Sequence[Hit]) -> str:
    parts = []
    for i, h in enumerate(hits, start=1):
        c = h.chunk
        where = f" ({c.caminho})" if c.caminho else ""
        parts.append(f"[{i}] {c.rotulo}{where}\n{c.texto}")
    return "\n\n".join(parts)


def _support(hit: Hit) -> str:
    c = hit.chunk
    return f"{c.rotulo}\n{c.caminho}\n{c.texto}"


def is_abstention(answer: str) -> bool:
    return ABSTAIN_TOKEN in answer.upper().replace("Ã", "A")


def _expand(group: str) -> list[int]:
    numbers: list[int] = []
    for part in group.split(","):
        bounds = [int(x) for x in re.split(r"\s*[-–]\s*", part.strip())]
        lo, hi = bounds[0], bounds[-1]
        if len(bounds) == 2 and lo <= hi and hi - lo <= _MAX_RANGE:
            numbers.extend(range(lo, hi + 1))
        else:
            numbers.extend(bounds)
    return numbers


def _number_key(fact: str) -> str:
    """'R$ 600,00' -> '600'; '0,9 %' -> '0,9%'; '60 por cento' -> '60%'; '2027' -> '2027'."""
    f = fold(fact).replace(" ", "")
    if f.startswith("r$"):
        value = f[2:]
        return re.sub(r",0+$", "", value)
    m = re.match(r"(\d+(?:[.,]\d+)?)", f)
    number = m.group(1) if m else f
    if "%" in f or "porcento" in f:
        return number + "%"
    if "p.p" in f or "pontopercentual" in f or "pontospercentuais" in f:
        return number + "pp"
    return number


def _source_numbers(text: str) -> set[str]:
    keys = set()
    folded = fold(text)
    for m in NUMBER_FACT.finditer(text):
        keys.add(_number_key(m.group(0)))
    # Números soltos também contam ("reduzida em 0,1 (um décimo) ponto percentual").
    for m in re.finditer(r"\d+(?:\.\d{3})*(?:,\d+)?", folded):
        raw = m.group(0)
        keys.add(raw)
        keys.add(re.sub(r",0+$", "", raw))
        tail = folded[m.end() : m.end() + 40]
        if re.match(r"\s*(\([^)]*\)\s*)?(ponto percentual|pontos percentuais|p\.\s?p\.)", tail):
            keys.add(raw + "pp")
    return keys


def unsupported_numbers(sentence: str, sources: Sequence[str]) -> list[str]:
    """Números que a frase afirma e que não aparecem em nenhum dos textos de apoio."""
    facts = [m.group(0) for m in NUMBER_FACT.finditer(sentence)]
    if not facts:
        return []
    available: set[str] = set()
    for text in sources:
        available |= _source_numbers(text)
    return [f for f in facts if _number_key(f) not in available]


def validate_answer(answer: str, hits: Sequence[Hit]) -> tuple[str, list[Citation], list[str]]:
    """Aplica as travas de citação e de números. Devolve (resposta, citações, frases cortadas)."""
    used: list[int] = []
    removed: list[str] = []
    pieces = _SENTENCE_SPLIT.split(answer)
    kept: list[str] = []
    for i in range(0, len(pieces), 2):
        sentence = pieces[i]
        separator = pieces[i + 1] if i + 1 < len(pieces) else ""
        groups = [_expand(m.group(1)) for m in CITATION.finditer(sentence)]
        cited = [n for g in groups for n in g]
        if any(not 1 <= n <= len(hits) for n in cited):
            if sentence.strip():
                removed.append(f"citação inexistente: {sentence.strip()}")
            continue
        # O rótulo entra no apoio: "LC 214/2025, art. 26" traz o ano da lei, que o modelo
        # repete ("pela LC 214/2025...") sem que o texto do artigo diga 2025.
        support = [_support(hits[n - 1]) for n in cited] or [_support(h) for h in hits]
        missing = unsupported_numbers(CITATION.sub("", sentence), support)
        if missing:
            removed.append(f"número fora dos trechos ({', '.join(missing)}): {sentence.strip()}")
            continue
        for n in cited:
            if n not in used:
                used.append(n)
        sentence = CITATION.sub(lambda m: "".join(f"[{n}]" for n in _expand(m.group(1))), sentence)
        kept.append(sentence + separator)

    cleaned = "".join(kept)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    citations = []
    for n in sorted(used):
        c = hits[n - 1].chunk
        citations.append(
            Citation(
                number=n,
                source_id=c.source_id,
                rotulo=c.rotulo,
                sigla=c.sigla,
                artigo=c.artigo,
                caminho=c.caminho,
                url=c.url,
                trecho=c.texto[:400],
            )
        )
    return cleaned, citations, removed
