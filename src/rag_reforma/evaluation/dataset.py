"""Conjunto de avaliação (eval/perguntas.yaml)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel


class EvalItem(BaseModel):
    id: str
    pergunta: str
    escopo: Literal["dentro", "fora"]
    tipo: str = ""
    artigos: list[str] = []
    trava: str | None = None

    @property
    def in_scope(self) -> bool:
        return self.escopo == "dentro"


def load_dataset(path: Path) -> list[EvalItem]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [EvalItem(**item) for item in data["perguntas"]]
