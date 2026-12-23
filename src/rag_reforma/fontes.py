"""Catálogo das normas indexadas (data/fontes.yaml)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel


class Source(BaseModel):
    id: str
    sigla: str
    titulo: str
    assunto: str = ""
    url: str
    incluir_citacoes: bool = True


def load_sources(path: Path) -> list[Source]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [Source(**item) for item in data["fontes"]]
