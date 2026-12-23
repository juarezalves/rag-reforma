"""Artigos -> trechos indexáveis, gravados em data/corpus/<fonte>.jsonl.

A unidade é o artigo: é o que a resposta cita e o que a pessoa confere na lei. Um artigo
longo (alguns têm dezenas de incisos) vira partes, cada uma com o rótulo do artigo.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from rag_reforma.fontes import Source
from rag_reforma.ingest.planalto import Article


@dataclass
class Chunk:
    id: str
    source_id: str
    sigla: str
    artigo: str
    rotulo: str
    caminho: str
    url: str
    texto: str
    parte: int = 1
    partes: int = 1

    @property
    def search_text(self) -> str:
        """Texto usado pela busca: rótulo e caminho (capítulo, seção) ajudam o BM25."""
        return f"{self.rotulo}. {self.caminho}\n{self.texto}"

    def to_dict(self) -> dict:
        return asdict(self)


def article_anchor(article_id: str) -> str:
    if article_id.startswith("Anexo"):
        roman = article_id.split()[-1]
        return f"#anexo{_roman_to_int(roman) or roman.lower()}"
    return "#art" + article_id.replace("-", "").lower()


def _roman_to_int(roman: str) -> int | None:
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    if not roman or any(c not in values for c in roman):
        return None
    total = 0
    for i, c in enumerate(roman):
        v = values[c]
        total += -v if i + 1 < len(roman) and values[roman[i + 1]] > v else v
    return total


def _label(source: Source, article: Article) -> str:
    if article.kind == "anexo":
        return f"{source.sigla}, {article.id}"
    return f"{source.sigla}, art. {article.id}"


def _split(article: Article, max_chars: int) -> list[tuple[list[str], str | None]]:
    """Divide as linhas em partes de até max_chars. Devolve (linhas, artigo citado na parte)."""
    parts: list[tuple[list[str], str | None]] = []
    lines: list[str] = []
    size = 0
    inner: str | None = None
    for i, line in enumerate(article.lines):
        starts_inner = i in article.quoted_starts
        too_big = lines and size + len(line) + 1 > max_chars
        # Começa parte nova num artigo citado, se a parte atual já tem corpo.
        if too_big or (starts_inner and lines and size > max_chars // 3):
            parts.append((lines, inner))
            lines, size = [], 0
            inner = None
        if starts_inner and inner is None:
            inner = article.quoted_starts[i]
        lines.append(line)
        size += len(line) + 1
    if lines:
        parts.append((lines, inner))
    return parts


def article_to_chunks(source: Source, article: Article, max_chars: int = 2500) -> list[Chunk]:
    label = _label(source, article)
    caminho = " > ".join(article.path)
    url = source.url + article_anchor(article.id)
    parts = _split(article, max_chars)
    chunks = []
    for n, (lines, inner) in enumerate(parts, start=1):
        rotulo = label
        if len(parts) > 1:
            rotulo = f"{label} (parte {n} de {len(parts)})"
        if inner:
            rotulo += f", texto do art. {inner} citado"
        chunks.append(
            Chunk(
                id=f"{source.id}:{article.id}:{n}",
                source_id=source.id,
                sigla=source.sigla,
                artigo=article.id,
                rotulo=rotulo,
                caminho=caminho,
                url=url,
                texto="\n".join(lines),
                parte=n,
                partes=len(parts),
            )
        )
    return chunks


def save_chunks(path: Path, chunks: list[Chunk]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")
    tmp.replace(path)


def load_chunks(corpus_dir: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(corpus_dir.glob("*.jsonl")):
        with path.open(encoding="utf-8") as f:
            chunks.extend(Chunk(**json.loads(line)) for line in f if line.strip())
    return chunks


def sequence_gaps(articles: list[Article]) -> list[str]:
    """Saltos na numeração dos artigos, para conferir se a leitura do HTML pulou algo.

    Artigos revogados ou vetados por inteiro somem do corpus e também aparecem aqui."""
    numbers = sorted({int(a.id.split("-")[0]) for a in articles if a.kind == "artigo"})
    gaps = []
    for prev, nxt in zip(numbers, numbers[1:], strict=False):
        if nxt - prev > 1:
            gaps.append(f"{prev + 1}" if nxt - prev == 2 else f"{prev + 1}-{nxt - 1}")
    return gaps
