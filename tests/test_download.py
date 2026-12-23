import json

import httpx
import pytest

from rag_reforma.fontes import Source
from rag_reforma.ingest.pipeline import (
    BROWSER_HEADERS,
    DownloadError,
    download,
    fetch,
    import_file,
    looks_like_law,
    url_variants,
)
from rag_reforma.ingest.planalto import decode_html

from .conftest import FIXTURES

LAW = (FIXTURES / "lc214_amostra.html").read_bytes()
URL = "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214compilado.htm"
SRC = Source(id="lc214", sigla="LC 214/2025", titulo="LC 214", url=URL)
OTHER = Source(
    id="lc227", sigla="LC 227/2026", titulo="LC 227", url=URL.replace("214compilado", "227")
)


def client_with(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), headers=BROWSER_HEADERS)


def test_retries_after_connection_reset():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if len(calls) < 3:
            raise httpx.ReadError("[WinError 10054] conexão cancelada pelo host remoto")
        assert "Mozilla" in request.headers["user-agent"]
        return httpx.Response(200, content=LAW)

    waits = []
    assert fetch(client_with(handler), URL, sleep=waits.append) == LAW
    assert len(calls) == 3 and waits == [2.0, 5.0]


def test_falls_back_to_address_without_www():
    def handler(request):
        if request.url.host == "www.planalto.gov.br":
            raise httpx.ConnectError("reset")
        return httpx.Response(200, content=LAW)

    assert fetch(client_with(handler), URL, sleep=lambda s: None) == LAW
    assert url_variants(URL)[1].startswith("https://planalto.gov.br/")


def test_block_page_is_not_saved():
    def handler(request):
        return httpx.Response(200, content=b"<html>Acesso negado</html>")

    with pytest.raises(DownloadError, match="não parece"):
        fetch(client_with(handler), URL, sleep=lambda s: None)


def test_one_failing_source_does_not_stop_the_others(tmp_path):
    def handler(request):
        if "214" in request.url.path:
            raise httpx.ReadError("reset")
        return httpx.Response(200, content=LAW)

    status = download([SRC, OTHER], tmp_path, client=client_with(handler), sleep=lambda s: None)
    assert status["lc214"].startswith("FALHOU: ReadError")
    assert status["lc227"].startswith("ok")
    assert (tmp_path / "lc227.html").read_bytes() == LAW
    assert not (tmp_path / "lc214.html").exists()


def test_import_file_saved_by_browser(tmp_path):
    saved = tmp_path / "Lcp214compilado.htm"
    # Navegador que regrava a página em UTF-8 mas mantém a declaração windows-1252.
    saved.write_bytes(decode_html(LAW).encode("utf-8"))
    raw = tmp_path / "raw"
    assert import_file(raw, SRC, saved).startswith("ok")
    meta = json.loads((raw / "lc214.json").read_text())
    assert meta["origem"].startswith("arquivo salvo pelo navegador")
    assert "Contribuição Social" in decode_html((raw / "lc214.html").read_bytes())


def test_import_rejects_wrong_page(tmp_path):
    wrong = tmp_path / "x.htm"
    wrong.write_text("<html>outra coisa</html>")
    with pytest.raises(DownloadError):
        import_file(tmp_path, SRC, wrong)


def test_looks_like_law():
    assert looks_like_law(LAW)
    assert not looks_like_law(b"x" * 6000)
