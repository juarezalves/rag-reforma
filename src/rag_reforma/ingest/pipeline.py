"""Baixar as normas do Planalto e gerar o corpus (data/corpus/*.jsonl + manifesto)."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from rag_reforma.fontes import Source
from rag_reforma.ingest.corpus import article_to_chunks, save_chunks, sequence_gaps
from rag_reforma.ingest.planalto import decode_html, html_to_blocks, parse_articles

log = logging.getLogger(__name__)

# O site do Planalto derruba a conexão de clientes que não se parecem com um navegador
# (WinError 10054 / ConnectionResetError). Com os cabeçalhos de um navegador comum e algumas
# novas tentativas com espera, o download costuma passar.
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.5",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}
RETRY_WAITS = (2.0, 5.0, 10.0)
RETRY_STATUS = {403, 429, 500, 502, 503, 504}


class DownloadError(RuntimeError):
    pass


def raw_path(raw_dir: Path, source: Source) -> Path:
    return raw_dir / f"{source.id}.html"


def url_variants(url: str) -> list[str]:
    """O Planalto responde com e sem "www."; se um endereço falha, o outro às vezes passa."""
    variants = [url]
    if "://www.planalto.gov.br" in url:
        variants.append(url.replace("://www.planalto.gov.br", "://planalto.gov.br"))
    elif "://planalto.gov.br" in url:
        variants.append(url.replace("://planalto.gov.br", "://www.planalto.gov.br"))
    return variants


def looks_like_law(raw: bytes) -> bool:
    """Confere se veio a lei, não uma página de bloqueio ou de erro com status 200."""
    text = decode_html(raw)
    return len(raw) > 5000 and bool(re.search(r"Art\s*\.?\s*1\s*[º°o]", text))


def fetch(client: httpx.Client, url: str, sleep=time.sleep) -> bytes:
    """Baixa com novas tentativas. Levanta DownloadError com o último motivo."""
    last = ""
    for attempt, candidate in enumerate(
        [u for u in url_variants(url) for _ in range(len(RETRY_WAITS) + 1)]
    ):
        if attempt:
            sleep(RETRY_WAITS[min(attempt - 1, len(RETRY_WAITS) - 1)])
        try:
            response = client.get(candidate)
        except httpx.TransportError as exc:
            last = f"{type(exc).__name__}: {exc}"
            log.warning("tentativa %d falhou em %s (%s)", attempt + 1, candidate, last)
            continue
        if response.status_code in RETRY_STATUS:
            last = f"HTTP {response.status_code}"
            log.warning("tentativa %d: %s em %s", attempt + 1, last, candidate)
            continue
        if response.status_code >= 400:
            raise DownloadError(f"HTTP {response.status_code} em {candidate}")
        if not looks_like_law(response.content):
            last = "a página não parece o texto da lei (bloqueio ou erro)"
            continue
        return response.content
    raise DownloadError(last or "sem resposta")


def save_raw(raw_dir: Path, source: Source, content: bytes, origin: str) -> Path:
    """Grava o HTML num temporário e troca no fim, com a data e o hash ao lado."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    path = raw_path(raw_dir, source)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(content)
    tmp.replace(path)
    meta = {
        "url": source.url,
        "origem": origin,
        "baixado_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content),
    }
    path.with_suffix(".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return path


def download(
    sources: list[Source],
    raw_dir: Path,
    force: bool = False,
    client: httpx.Client | None = None,
    sleep=time.sleep,
) -> dict[str, str]:
    """Baixa cada norma para data/raw/. Uma fonte que falha não impede as outras."""
    status: dict[str, str] = {}
    own = client is None
    client = client or httpx.Client(headers=BROWSER_HEADERS, timeout=90, follow_redirects=True)
    try:
        for source in sources:
            if raw_path(raw_dir, source).exists() and not force:
                status[source.id] = "já existia (use --forcar para baixar de novo)"
                continue
            try:
                content = fetch(client, source.url, sleep=sleep)
            except DownloadError as exc:
                status[source.id] = f"FALHOU: {exc}"
                continue
            save_raw(raw_dir, source, content, "download")
            status[source.id] = f"ok, {len(content) // 1024} KB"
    finally:
        if own:
            client.close()
    return status


def import_file(raw_dir: Path, source: Source, file: Path) -> str:
    """Usa um HTML salvo pelo navegador (Ctrl+S) no lugar do download."""
    content = file.read_bytes()
    if not looks_like_law(content):
        raise DownloadError(f"{file} não parece o texto da lei: confira se salvou a página certa")
    save_raw(raw_dir, source, content, f"arquivo salvo pelo navegador: {file.name}")
    return f"ok, {len(content) // 1024} KB"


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
    # Um .jsonl que sobrou de outra rodada continua sendo buscado pela demo, mas não entra
    # no manifesto que ela mostra. Avisa em vez de apagar: pode ser o único corpus que há.
    generated = {corpus_dir / f"{source_id}.jsonl" for source_id in manifest}
    for stale in sorted(set(corpus_dir.glob("*.jsonl")) - generated):
        log.warning(
            "%s não foi gerado nesta rodada e ainda será buscado; apague-o se a norma saiu",
            stale.name,
        )
        report.setdefault("_avisos", {}).setdefault("trechos_antigos", []).append(stale.name)
    if manifest:
        corpus_dir.mkdir(parents=True, exist_ok=True)
        (corpus_dir / "manifesto.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return report
