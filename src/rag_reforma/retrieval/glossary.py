"""Expansão da pergunta com o glossário: do jeito que o dono do negócio fala para o termo da lei.

A pessoa pergunta "o imposto do pecado vale para serviço?" e a lei fala em "Imposto Seletivo".
"Cashback" na lei é "devolução personalizada"; "nota fiscal" é "documento fiscal eletrônico".
Acrescentar esses termos à consulta do BM25 resolve boa parte da distância sem custo de LLM.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from rag_reforma.retrieval.bm25 import fold


class Glossary:
    def __init__(self, groups: list[list[str]]):
        self.groups = [[str(t).strip() for t in g if str(t).strip()] for g in groups]
        self._patterns = [
            [re.compile(rf"(?<![\w-]){re.escape(fold(term))}(?![\w-])") for term in group]
            for group in self.groups
        ]

    @classmethod
    def from_yaml(cls, path: Path) -> Glossary:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls(data.get("grupos", []))

    def synonyms_for(self, question: str) -> list[str]:
        """Termos dos grupos tocados pela pergunta, sem repetir o que já está nela."""
        folded = fold(question)
        extra: list[str] = []
        for group, patterns in zip(self.groups, self._patterns, strict=True):
            if any(p.search(folded) for p in patterns):
                for term, pattern in zip(group, patterns, strict=True):
                    if not pattern.search(folded) and term not in extra:
                        extra.append(term)
        return extra

    def expand(self, question: str) -> str:
        extra = self.synonyms_for(question)
        return f"{question} {' '.join(extra)}" if extra else question
