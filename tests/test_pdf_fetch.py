"""PDF export must not fetch anything a document points at.

WeasyPrint's default URL fetcher follows http(s):// and file:// references in the HTML it renders.
A document in DOCS_ROOT (Markdown passes raw HTML through; non-Markdown files were inserted as-is)
could therefore make the portal request internal URLs (SSRF) or pull local files into the PDF.
"""

from __future__ import annotations

import http.server
import threading
from pathlib import Path

import pytest

from conftest import TOKEN


class _CountingHandler(http.server.BaseHTTPRequestHandler):
    hits: list[str] = []

    def do_GET(self):  # noqa: N802 (stdlib name)
        _CountingHandler.hits.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.end_headers()

    def log_message(self, *args):  # keep test output quiet
        pass


@pytest.fixture()
def catcher():
    _CountingHandler.hits = []
    server = http.server.HTTPServer(("127.0.0.1", 0), _CountingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", _CountingHandler.hits
    finally:
        server.shutdown()
        server.server_close()


def _pdf(client, rel: str):
    return client.get(f"/p/proj-a/pdf/{rel}", headers={"Authorization": f"Bearer {TOKEN}"})


@pytest.mark.parametrize("name,body", [
    ("fetch-md.md", '# t\n\n<img src="{url}/md-img">\n'),
    ("fetch-html.html", '<img src="{url}/html-img"><link rel="stylesheet" href="{url}/html-css">'),
])
def test_pdf_export_makes_no_outbound_request(client, docs_tree: Path, catcher, name, body):
    url, hits = catcher
    (docs_tree / "proj-a" / "docs" / name).write_text(body.format(url=url), encoding="utf-8")
    r = _pdf(client, f"docs/{name}")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert hits == [], f"PDF export fetched {hits}"


def test_pdf_fetcher_refuses_file_and_network_urls(client):
    import app  # the fixture has imported it with the test environment

    fetcher = getattr(app, "_pdf_url_fetcher", None)
    assert callable(fetcher), "app._pdf_url_fetcher is missing"
    for url in ("file:///etc/passwd", "http://127.0.0.1:1/x", "https://example.com/x", "ftp://h/x"):
        with pytest.raises(ValueError, match="refuses"):
            fetcher(url)


def test_operator_opt_in_restores_fetching(monkeypatch, docs_tree: Path, catcher):
    """DOCS_PORTAL_PDF_FETCH=1 is the documented way back to WeasyPrint's default fetcher."""
    import sys

    from fastapi.testclient import TestClient

    from conftest import _load_app

    url, hits = catcher
    (docs_tree / "proj-a" / "docs" / "optin.md").write_text(f'<img src="{url}/optin-img">\n', encoding="utf-8")
    monkeypatch.setenv("DOCS_PORTAL_PDF_FETCH", "1")
    with TestClient(_load_app(monkeypatch, docs_tree, TOKEN)) as c:
        r = _pdf(c, "docs/optin.md")
    sys.modules.pop("app", None)
    assert r.status_code == 200
    assert hits == ["/optin-img"]


@pytest.mark.parametrize("value", ["0", "false", "true", "yes", "TRUE", "on", " 1", "1 ", "01", ""])
def test_pdf_fetch_opt_in_needs_the_exact_value_1(monkeypatch, docs_tree: Path, catcher, value):
    """Only DOCS_PORTAL_PDF_FETCH=1 turns fetching on; any other value keeps the refusing fetcher."""
    import sys

    from fastapi.testclient import TestClient

    from conftest import _load_app

    url, hits = catcher
    (docs_tree / "proj-a" / "docs" / "optval.md").write_text(f'<img src="{url}/optval-img">\n', encoding="utf-8")
    monkeypatch.setenv("DOCS_PORTAL_PDF_FETCH", value)
    with TestClient(_load_app(monkeypatch, docs_tree, TOKEN)) as c:
        r = _pdf(c, "docs/optval.md")
    sys.modules.pop("app", None)
    assert r.status_code == 200
    assert hits == [], f"DOCS_PORTAL_PDF_FETCH={value!r} enabled fetching: {hits}"


def test_pdf_header_escapes_the_file_name(monkeypatch, client, docs_tree: Path):
    """The PDF header puts the file name into HTML; a name made of markup must arrive escaped.

    The request path is well formed (docs/nice.md), but it is a symlink to a file inside the root
    whose real name is markup, and the header uses the resolved file's name.
    """
    import os

    import app

    captured: dict = {}
    real_html = app.HTML

    def spy(*args, **kwargs):
        captured["string"] = kwargs.get("string")
        return real_html(*args, **kwargs)

    monkeypatch.setattr(app, "HTML", spy)
    target = docs_tree / "proj-a" / 'x"><h2 id=INJ>p.md'
    target.write_text("body\n", encoding="utf-8")
    os.symlink(target, docs_tree / "proj-a" / "docs" / "nice.md")
    r = _pdf(client, "docs/nice.md")
    assert r.status_code == 200, r.text[:200]
    rendered = captured["string"]
    assert "<h2 id=INJ>" not in rendered
    assert "&lt;h2 id=INJ&gt;" in rendered
    assert "x&quot;&gt;" in rendered
