"""Baixar as normas do Planalto e gerar o corpus (data/corpus/*.jsonl + manifesto)."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import httpx

from rag_reforma.fontes import Source
from rag_reforma.ingest.corpus import article_to_chunks, save_chunks, sequence_gaps
from rag_reforma.ingest.planalto import decode_html, html_to_blocks, parse_articles

log = logging.getLogger(__name__)
USER_AGENT = "rag-reforma/0.1 (projeto de codigo aberto; leitura de legislacao publica)"


def raw_path(raw_dir: Path, source: Source) -> Path:
    return raw_dir / f"{source.id}.html"


def download(sources: list[Source], raw_dir: Path, force: bool = False) -> dict[str, str]:
    """Baixa cada página para data/raw/. Grava num arquivo temporário e troca no fim, para um
    download cortado não deixar meia lei no lugar da inteira."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    status: dict[str, str] = {}
    with httpx.Client(
        headers={"User-Agent": USER_AGENT}, timeout=120, follow_redirects=True
    ) as client:
        for source in sources:
            path = raw_path(raw_dir, source)
            if path.exists() and not force:
                status[source.id] = "já existia"
                continue
            response = client.get(source.url)
            response.raise_for_status()
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(response.content)
            tmp.replace(path)
            meta = {
                "url": source.url,
                "baixado_em": datetime.now(UTC).isoformat(timespec="seconds"),
                "sha256": hashlib.sha256(response.content).hexdigest(),
                "bytes": len(response.content),
            }
            path.with_suffix(".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
            status[source.id] = f"{len(response.content) // 1024} KB"
    return status


def process(
    sources: list[Source], raw_dir: Path, corpus_dir: Path, max_chars: int = 2500
) -> dict[str, dict]:
    """HTML -> artigos -> trechos. Devolve, por fonte, números para conferir a leitura."""
    report: dict[str, dict] = {}
    manifest: dict[str, dict] = {}
    for source in sources:
        path = raw_path(raw_dir, source)
        if not path.exists():
            log.warning("HTML ausente para %s; rode `rag-reforma baixar`", source.id)
            continue
        html = decode_html(path.read_bytes())
        blocks, struck = html_to_blocks(html)
        articles = parse_articles(blocks, include_quotes=source.incluir_citacoes)
        chunks = [c for a in articles for c in article_to_chunks(source, a, max_chars)]
        save_chunks(corpus_dir / f"{source.id}.jsonl", chunks)
        meta_path = path.with_suffix(".json")
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        numbered = [a for a in articles if a.kind == "artigo"]
        report[source.id] = {
            "artigos": len(numbered),
            "anexos": len(articles) - len(numbered),
            "trechos": len(chunks),
            "ultimo_artigo": numbered[-1].id if numbered else None,
            "caracteres_riscados": struck,
            "saltos_na_numeracao": sequence_gaps(articles)[:20],
        }
        manifest[source.id] = {
            "sigla": source.sigla,
            "url": source.url,
            "baixado_em": meta.get("baixado_em"),
            "sha256": meta.get("sha256"),
            **{k: report[source.id][k] for k in ("artigos", "anexos", "trechos")},
        }
    if manifest:
        corpus_dir.mkdir(parents=True, exist_ok=True)
        (corpus_dir / "manifesto.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return report
