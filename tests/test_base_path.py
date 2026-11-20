"""DOCS_BASE_PATH: every URL the portal writes starts with it, and only configuration sets it.

A reverse proxy can serve the portal under a prefix and strip that prefix before the request reaches
the app (the bulletproofsoftware stack serves it at /api/docs-portal/). The app still routes at its
own root; the base path goes in front of every href, src, action and Location the portal writes.
Without one, the links are exactly the ones v0.2.6 wrote.
"""

from __future__ import annotations

import http.server
import re
import sys
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import BASE_PATH, TOKEN, _load_app

AUTH = {"Authorization": f"Bearer {TOKEN}"}
URL_ATTR_RE = re.compile(r"""\b(?:href|src|srcset|action|formaction)\s*=\s*["']?([^"'\s>]*)""", re.I)

# Every URL attribute on every portal page for the `pages` tree below, in page order, as v0.2.6
# wrote them (taken from the v0.2.6 output for the same tree).
V026_LINKS = {
    "/": ["/", "/p/linked", "/p/proj-a"],
    "/p/proj-a": [
        "/", "/", "/p/proj-a/zip", "/p/proj-a/d/README.md", "/p/proj-a/d/docs/guide.md",
        "/p/proj-a/d/docs/leak.md", "/p/proj-a/d/docs/page.html",
    ],
    "/p/empty-proj": ["/", "/"],
    "/p/proj-a/d/README.md": [
        "/", "/", "/p/proj-a", "/p/proj-a/pdf/README.md", "/p/proj-a/raw/README.md",
    ],
    "/p/proj-a/d/docs/guide.md": [
        "/", "/", "/p/proj-a", "/p/proj-a/pdf/docs/guide.md", "/p/proj-a/raw/docs/guide.md",
    ],
    "/p/proj-a/d/docs/page.html": [
        "/", "/", "/p/proj-a", "/p/proj-a/pdf/docs/page.html", "/p/proj-a/raw/docs/page.html",
    ],
}

# Trailing-slash redirects, both directions, as Starlette's redirect_slashes would answer them.
REDIRECTS = {
    "/p/proj-a/": "/p/proj-a",
    "/p/proj-a//": "/p/proj-a",
    "/p/proj-a/zip/": "/p/proj-a/zip",
    "/healthz/": "/healthz",
    "/docs/": "/docs",
    "/p/proj-a/d": "/p/proj-a/d/",
    "/p/proj-a/raw": "/p/proj-a/raw/",
}

# Request headers a proxy (or an attacker) can send. None of them may reach a URL the portal writes.
FORWARDING_HEADERS = {
    "X-Forwarded-Prefix": "/evil-prefix",
    "X-Forwarded-Host": "evil-host.example",
    "X-Forwarded-Proto": "gopher",
    "X-Forwarded-Port": "6666",
    "X-Forwarded-Path": "/evil-path",
    "X-Script-Name": "/evil-script",
    "X-Original-URL": "/evil-original",
    "Forwarded": "host=evil-fwd.example;proto=gopher",
}
EVIL_HOST = "evil-host-header.example"


@pytest.fixture()
def pages(docs_tree: Path) -> Path:
    """docs_tree plus an .html doc and a project directory with no docs."""
    (docs_tree / "proj-a" / "docs" / "page.html").write_text("<p>Listed page.</p>\n")
    (docs_tree / "empty-proj").mkdir()
    (docs_tree / "empty-proj" / "notes.txt").write_text("not a doc\n")
    return docs_tree


def _links(text: str) -> list[str]:
    return URL_ATTR_RE.findall(text)


def _start(monkeypatch, root: Path, base_path: str) -> TestClient:
    return TestClient(_load_app(monkeypatch, root, TOKEN, base_path))


# --- links -------------------------------------------------------------------------------------


@pytest.mark.parametrize("page", list(V026_LINKS))
def test_every_link_on_every_page_carries_the_base_path(pages, client, base_path, page):
    r = client.get(page, headers=AUTH)
    assert r.status_code == 200, (page, r.status_code)
    links = _links(r.text)
    # Without a base path: exactly v0.2.6. With one: each v0.2.6 link with the base path in front.
    assert links == [base_path + link for link in V026_LINKS[page]], links
    if base_path:
        bare = [link for link in links if not link.startswith(base_path + "/")]
        assert bare == [], f"links without {base_path}: {bare}"


def test_the_links_open_once_a_proxy_strips_the_base_path(pages, client, base_path):
    """Follow every link from the index, removing the base path as the proxy does."""
    seen: set[str] = set()
    todo = ["/"]
    while todo:
        page = todo.pop()
        if page in seen:
            continue
        seen.add(page)
        r = client.get(page, headers=AUTH)
        if page != "/p/linked" and not page.endswith("/leak.md"):  # both leave DOCS_ROOT: 400
            assert r.status_code == 200, (page, r.status_code)
        if r.headers.get("content-type", "").startswith("text/html"):
            for link in _links(r.text):
                assert link.startswith(base_path + "/"), link
                todo.append(link[len(base_path):])
    assert {"/p/proj-a/zip", "/p/proj-a/raw/docs/guide.md", "/p/proj-a/pdf/docs/guide.md"} <= seen


def test_a_link_a_doc_writes_itself_is_left_as_the_doc_wrote_it(docs_tree, client, base_path):
    """Doc content is not a portal URL: a relative link resolves under the base path in the browser."""
    (docs_tree / "proj-a" / "docs" / "guide.md").write_text("# Guide\n\n[next](other.md)\n")
    r = client.get("/p/proj-a/d/docs/guide.md", headers=AUTH)
    assert _links(r.text)[-1] == "other.md"


def test_the_base_path_is_escaped_in_html(monkeypatch, pages):
    """Validation keeps markup out of DOCS_BASE_PATH; the pages escape it anyway."""
    with _start(monkeypatch, pages, BASE_PATH) as c:
        import app

        monkeypatch.setattr(app, "DOCS_BASE_PATH", '/x"><b id=INJ>')
        for page in V026_LINKS:
            text = c.get(page, headers=AUTH).text
            assert "<b id=INJ>" not in text, page
            assert 'href="/x&quot;&gt;&lt;b id=INJ&gt;/' in text, page
    sys.modules.pop("app", None)


def test_the_app_still_routes_at_its_own_root(pages, monkeypatch):
    """The base path is only for URLs the portal writes; requests arrive with it already removed."""
    with _start(monkeypatch, pages, BASE_PATH) as c:
        assert c.get("/", headers=AUTH).status_code == 200
        assert c.get("/p/proj-a", headers=AUTH).status_code == 200
        assert c.get("/healthz").status_code == 200
        assert c.get(BASE_PATH + "/", headers=AUTH).status_code == 404
        assert c.get(BASE_PATH + "/p/proj-a", headers=AUTH).status_code == 404
        assert c.get(BASE_PATH + "/healthz").status_code == 401
    sys.modules.pop("app", None)


# --- redirects ---------------------------------------------------------------------------------


@pytest.mark.parametrize("path,target", list(REDIRECTS.items()))
def test_trailing_slash_redirect_location_carries_the_base_path(client, base_path, path, target):
    r = client.get(path, headers=AUTH, follow_redirects=False)
    assert r.status_code == 307, (path, r.status_code)
    assert r.headers["location"] == base_path + target


def test_redirect_location_takes_nothing_else_from_the_request(client, base_path):
    headers = {**AUTH, **FORWARDING_HEADERS, "Host": EVIL_HOST}
    r = client.get("/p/proj-a/?next=//evil-query.example/&x=1", headers=headers, follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == base_path + "/p/proj-a"


@pytest.mark.parametrize("path", ["/p/a%20b/", "/p/a%3Cb%3E/", "/p/.../", "/p/-x/", "/nothing/", "/nothing"])
def test_a_path_that_is_not_plain_or_matches_nothing_is_not_redirected(client, path):
    r = client.get(path, headers=AUTH, follow_redirects=False)
    assert r.status_code == 404, (path, r.status_code)
    assert "location" not in r.headers


def test_redirects_still_need_the_token(client):
    r = client.get("/p/proj-a/", follow_redirects=False)
    assert r.status_code == 401
    assert "location" not in r.headers


# --- request headers change nothing ------------------------------------------------------------


@pytest.mark.parametrize("page", [*V026_LINKS, "/docs", "/redoc", "/docs/oauth2-redirect"])
def test_forwarding_headers_and_host_change_nothing_in_the_page(pages, client, base_path, page):
    plain = client.get(page, headers=AUTH)
    for extra in (FORWARDING_HEADERS, {"Host": EVIL_HOST}, {**FORWARDING_HEADERS, "Host": EVIL_HOST}):
        r = client.get(page, headers={**AUTH, **extra})
        assert r.status_code == plain.status_code == 200
        assert r.content == plain.content, (page, extra)
        assert "evil" not in r.text
        assert all("evil" not in v for v in r.headers.values())
        if page in V026_LINKS:
            assert _links(r.text) == [base_path + link for link in V026_LINKS[page]]


# --- start-up validation -----------------------------------------------------------------------

BAD_VALUES = {
    "relative": "api",
    "relative-dot": "./api",
    "root-only": "/",
    "trailing-slash": "/api/",
    "dot-segment": "/api/./x",
    "dotdot-segment": "/api/../x",
    "only-dotdot": "/..",
    "only-dot": "/.",
    "empty-segment": "/api//x",
    "leading-double-slash": "//api",
    "scheme-relative-host": "//evil.example/api",
    "scheme": "https://evil.example/api",
    "scheme-no-slashes": "javascript:alert(1)",
    "colon-in-segment": "/a:b",
    "host-port": "/evil.example:443",
    "backslash": "/api\\x",
    "backslash-start": "\\api",
    "percent": "/api%2Fx",
    "percent-dot": "/%2e%2e",
    "query": "/api?x=1",
    "fragment": "/api#x",
    "space": "/api x",
    "leading-space": " /api",
    "trailing-space": "/api ",
    "tab": "/api\tx",
    "newline-at-end": "/api\n",
    "newline-inside": "/api\nx",
    "carriage-return": "/api\r",
    "del": "/api\x7f",
    "c1-control": "/api\x85",
    "nbsp": "/api\xa0",
    "line-separator": "/api\u2028",
    "non-ascii": "/d\u00e9j\u00e0",
    "segment-starts-with-dash": "/-api",
    "segment-starts-with-dot": "/.api",
    "segment-starts-with-underscore": "/_api",
    "angle-bracket": "/a<b",
    "quote": '/a"b',
    "apostrophe": "/a'b",
    "too-long-201": "/" + "a" * 200,
    "very-long": "/" + "abcdefgh/" * 1000 + "z",
}


@pytest.mark.parametrize("value", list(BAD_VALUES.values()), ids=list(BAD_VALUES))
def test_a_bad_base_path_stops_the_start(monkeypatch, docs_tree, value):
    with pytest.raises(RuntimeError) as excinfo:
        _load_app(monkeypatch, docs_tree, TOKEN, value)
    sys.modules.pop("app", None)
    message = str(excinfo.value)
    assert message.startswith("docs-portal refuses to start: DOCS_BASE_PATH "), message
    assert "for example /api/docs-portal" in message
    # The message stays short, never repeats a long value, and carries no raw control character.
    assert len(message) < 600, len(message)
    if len(value) > 64:
        assert value not in message and value[:65] not in message
        assert f"a value of {len(value)} characters" in message
    assert not re.search(r"[\x00-\x1f\x7f-\x9f\u2028]", message), ascii(message)


@pytest.mark.parametrize("value,reason", [
    ("api", "does not start with '/'"),
    ("/", "ends with '/'"),
    ("/api/", "ends with '/'"),
    ("/api//x", "has an empty segment ('//')"),
    ("/api/../x", "has a '.' or '..' segment"),
    ("/api/./x", "has a '.' or '..' segment"),
    ("/api%2Fx", "has a segment with a character other than"),
    ("/" + "a" * 200, "is longer than 200 characters"),
])
def test_the_refusal_names_the_reason(monkeypatch, docs_tree, value, reason):
    with pytest.raises(RuntimeError) as excinfo:
        _load_app(monkeypatch, docs_tree, TOKEN, value)
    sys.modules.pop("app", None)
    assert f"DOCS_BASE_PATH {reason}" in str(excinfo.value)


def test_the_rule_refuses_values_an_environment_cannot_carry(client):
    """A NUL cannot be put in an environment variable; the rule refuses it all the same."""
    import app

    for value in ("/api\x00", "/\x00", "\x00"):
        assert app._base_path_problem(value) != "", ascii(value)
    for value in BAD_VALUES.values():
        assert app._base_path_problem(value) != "", ascii(value)


@pytest.mark.parametrize("value", ["", "/a", "/api", BASE_PATH, "/A.b_c-9/v2.0", "/" + "a" * 199,
                                   "/" + "/".join(["ab"] * 66) + "/c"])
def test_a_good_base_path_starts(monkeypatch, pages, value):
    assert len(value) <= 200
    with _start(monkeypatch, pages, value) as c:
        import app

        assert app.DOCS_BASE_PATH == value
        assert _links(c.get("/", headers=AUTH).text)[0] == value + "/"
    sys.modules.pop("app", None)


def test_an_empty_base_path_set_in_the_environment_is_the_default(monkeypatch, pages):
    monkeypatch.setenv("DOCS_ROOT", str(pages))
    monkeypatch.setenv("DOCS_PORTAL_TOKEN", TOKEN)
    monkeypatch.setenv("DOCS_BASE_PATH", "")
    sys.modules.pop("app", None)
    import importlib

    with TestClient(importlib.import_module("app").app) as c:
        assert _links(c.get("/", headers=AUTH).text) == V026_LINKS["/"]
    sys.modules.pop("app", None)


def test_the_base_path_is_read_from_the_environment_only(monkeypatch, pages):
    """Read once at start: changing the environment later changes nothing."""
    with _start(monkeypatch, pages, BASE_PATH) as c:
        monkeypatch.setenv("DOCS_BASE_PATH", "/changed")
        assert _links(c.get("/", headers=AUTH).text)[0] == BASE_PATH + "/"
    sys.modules.pop("app", None)


# --- API pages ---------------------------------------------------------------------------------


def _vanilla_api_pages() -> dict[str, bytes]:
    """FastAPI's own /docs, /redoc and /docs/oauth2-redirect for an app with the portal's metadata."""
    from fastapi import FastAPI

    import app

    vanilla = FastAPI(title=app.app.title, description=app.app.description, version=app.app.version)
    with TestClient(vanilla) as c:
        return {p: c.get(p).content for p in ("/docs", "/redoc", "/docs/oauth2-redirect")}


def test_api_pages_match_fastapi_and_carry_the_base_path(client, base_path):
    expected = _vanilla_api_pages()
    for page, body in expected.items():
        if base_path:
            body = body.replace(b"'/openapi.json'", f"'{base_path}/openapi.json'".encode())
            body = body.replace(b'"/openapi.json"', f'"{base_path}/openapi.json"'.encode())
            body = body.replace(b"'/docs/oauth2-redirect'", f"'{base_path}/docs/oauth2-redirect'".encode())
        r = client.get(page, headers=AUTH)
        assert r.status_code == 200
        assert r.content == body, page
    if base_path:
        assert f"url: '{base_path}/openapi.json'" in client.get("/docs", headers=AUTH).text
        assert f'spec-url="{base_path}/openapi.json"' in client.get("/redoc", headers=AUTH).text


def test_openapi_schema_is_the_same_with_and_without_a_base_path(monkeypatch, pages):
    schemas = []
    for value in ("", BASE_PATH):
        with _start(monkeypatch, pages, value) as c:
            schemas.append(c.get("/openapi.json", headers=AUTH).json())
        sys.modules.pop("app", None)
    assert schemas[0] == schemas[1]
    assert "servers" not in schemas[1]
    assert not {"/docs", "/redoc", "/docs/oauth2-redirect"} & set(schemas[1]["paths"])


# --- PDF ---------------------------------------------------------------------------------------


class _Hits(http.server.BaseHTTPRequestHandler):
    hits: list[str] = []

    def do_GET(self):  # noqa: N802 (stdlib name)
        _Hits.hits.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.end_headers()

    def log_message(self, *args):  # keep test output quiet
        pass


@pytest.fixture()
def catcher():
    _Hits.hits = []
    server = http.server.HTTPServer(("127.0.0.1", 0), _Hits)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", _Hits.hits
    finally:
        server.shutdown()
        server.server_close()


def _pdf_inputs(monkeypatch, root: Path, base_path: str, rel: str) -> tuple[bytes, dict]:
    """Export ``rel`` as a PDF and return the PDF and what WeasyPrint was given."""
    captured: dict = {}
    with _start(monkeypatch, root, base_path) as c:
        import app

        real_html = app.HTML

        def spy(*args, **kwargs):
            captured.update(kwargs, args=args, fetcher_is_no_fetch=kwargs.get("url_fetcher") is app._NO_FETCH)
            return real_html(*args, **kwargs)

        monkeypatch.setattr(app, "HTML", spy)
        r = c.get(f"/p/proj-a/pdf/{rel}", headers=AUTH)
    sys.modules.pop("app", None)
    assert r.status_code == 200, r.text[:200]
    assert r.headers["content-type"] == "application/pdf"
    return r.content, captured


def _prefixed_refs(url: str) -> str:
    return (
        f'# refs\n\n<img src="{url}/abs-img">\n'
        f'<img src="{BASE_PATH}/p/proj-a/raw/README.md"><img src="/p/proj-a/raw/README.md">\n'
        f'<img src="rel-img.png"><a href="{BASE_PATH}/p/proj-a">portal</a>\n'
    )


def test_pdf_with_a_base_path_is_made_and_fetches_nothing(monkeypatch, docs_tree, catcher):
    url, hits = catcher
    (docs_tree / "proj-a" / "docs" / "refs.md").write_text(_prefixed_refs(url), encoding="utf-8")
    plain_pdf, plain = _pdf_inputs(monkeypatch, docs_tree, "", "docs/refs.md")
    based_pdf, based = _pdf_inputs(monkeypatch, docs_tree, BASE_PATH, "docs/refs.md")
    assert based_pdf.startswith(b"%PDF-") and plain_pdf.startswith(b"%PDF-")
    assert hits == [], f"PDF export fetched {hits}"
    # WeasyPrint gets exactly what it got without a base path: the same HTML, no base_url, and the
    # refusing fetcher.
    assert based["string"] == plain["string"]
    assert set(based) == set(plain) == {"string", "url_fetcher", "args", "fetcher_is_no_fetch"}
    assert based["args"] == () and based["fetcher_is_no_fetch"] is True


def test_pdf_opt_in_fetches_the_same_with_a_base_path(monkeypatch, docs_tree, catcher):
    """With DOCS_PORTAL_PDF_FETCH=1 the base path adds nothing to what is fetched."""
    url, hits = catcher
    (docs_tree / "proj-a" / "docs" / "refs.md").write_text(_prefixed_refs(url), encoding="utf-8")
    monkeypatch.setenv("DOCS_PORTAL_PDF_FETCH", "1")
    _pdf_inputs(monkeypatch, docs_tree, "", "docs/refs.md")
    without = list(hits)
    hits.clear()
    _pdf_inputs(monkeypatch, docs_tree, BASE_PATH, "docs/refs.md")
    assert without == ["/abs-img"]
    assert hits == without
