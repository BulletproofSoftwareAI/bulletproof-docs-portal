"""Framing (0.2.9): pages and "View Raw" may be framed by the portal's own origin only; nothing else
may be framed at all.

A dashboard on the same origin shows the portal inside its frame. That needs
`frame-ancestors 'self'` and `X-Frame-Options: SAMEORIGIN` on what the frame shows, and nothing
wider: no other origin, no wildcard, and no framing of downloads, JSON answers or the API pages.
"""

from __future__ import annotations

import sys

import pytest
from fastapi.testclient import TestClient

from conftest import TOKEN, _load_app

AUTH = {"Authorization": f"Bearer {TOKEN}"}

FRAMED_PATHS = [
    "/",
    "/p/proj-a",
    "/p/proj-a/d/docs/guide.md",
    "/p/proj-a/d/README.md",
    "/p/proj-a/raw/docs/guide.md",
]


def _directives(r) -> dict[str, list[str]]:
    csp = r.headers["content-security-policy"]
    return {d.split()[0]: d.split()[1:] for d in csp.split(";") if d.strip()}


def _assert_framed_by_self_only(r) -> None:
    assert r.headers["x-frame-options"] == "SAMEORIGIN"
    # Exactly 'self': no wildcard, no scheme, no host, and not 'none' alongside it.
    assert _directives(r)["frame-ancestors"] == ["'self'"]
    assert r.headers["content-security-policy"].count("frame-ancestors") == 1


def _assert_never_framed(r) -> None:
    assert r.headers["x-frame-options"] == "DENY"
    assert _directives(r)["frame-ancestors"] == ["'none'"]
    assert r.headers["content-security-policy"].count("frame-ancestors") == 1


@pytest.mark.parametrize("path", FRAMED_PATHS)
def test_pages_and_raw_may_be_framed_by_the_same_origin_only(client, path):
    r = client.get(path, headers=AUTH)
    assert r.status_code == 200
    _assert_framed_by_self_only(r)


# The whole policy, directive by directive: framing is the one thing 0.2.9 changes, so anything
# added (a connect-src, an object-src, a widened sandbox) fails here.
PAGE_DIRECTIVES = {
    "default-src": ["'none'"],
    "style-src": ["'unsafe-inline'"],
    "img-src": ["'self'", "data:"],
    "base-uri": ["'none'"],
    "form-action": ["'none'"],
    "frame-ancestors": ["'self'"],
}
RAW_DIRECTIVES = {
    "default-src": ["'none'"],
    "frame-ancestors": ["'self'"],
    "sandbox": [],  # no allow-* token: an opaque origin with nothing allowed
}


@pytest.mark.parametrize("path", [p for p in FRAMED_PATHS if "/raw/" not in p])
def test_the_page_policy_is_exactly_the_old_one_with_self_framing(client, path):
    assert _directives(client.get(path, headers=AUTH)) == PAGE_DIRECTIVES


def test_the_raw_policy_is_exactly_the_old_one_with_self_framing(client):
    assert _directives(client.get("/p/proj-a/raw/docs/guide.md", headers=AUTH)) == RAW_DIRECTIVES


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/p/proj-a/pdf/docs/guide.md", 200),   # download
        ("/p/proj-a/zip", 200),                 # download
        ("/healthz", 200),                      # JSON
        ("/p/nope", 404),                       # JSON error
        ("/p/proj-a/d/docs/missing.md", 404),   # JSON error on a page route
        ("/p/proj-a/raw/docs/missing.md", 404), # JSON error on the raw route
        ("/p/proj-a/raw/x%5Cy.md", 400),        # refused path on the raw route
        ("/openapi.json", 200),                 # JSON
        ("/docs", 200),                         # API page (CDN script)
        ("/redoc", 200),                        # API page (CDN script)
        ("/docs/oauth2-redirect", 200),         # API page
    ],
)
def test_downloads_json_answers_and_api_pages_are_never_framed(client, path, status):
    r = client.get(path, headers=AUTH)
    assert r.status_code == status
    _assert_never_framed(r)


def test_token_refusals_are_never_framed(client, client_no_token):
    r = client.get("/")  # 401: no token sent
    assert r.status_code == 401
    _assert_never_framed(r)
    r = client_no_token.get("/", headers=AUTH)  # 503: no token configured
    assert r.status_code == 503
    _assert_never_framed(r)


def test_a_project_named_raw_is_framed_as_pages_and_its_downloads_are_not(monkeypatch, docs_tree):
    # "raw" as a project name: its pages are pages, its ZIP is a download, and its own
    # /p/raw/raw/<doc> is the one raw view in it.
    (docs_tree / "raw").mkdir()
    (docs_tree / "raw" / "README.md").write_text("# Raw project\n")
    with TestClient(_load_app(monkeypatch, docs_tree, TOKEN)) as c:
        for path in ("/p/raw", "/p/raw/d/README.md", "/p/raw/raw/README.md"):
            r = c.get(path, headers=AUTH)
            assert r.status_code == 200, path
            _assert_framed_by_self_only(r)
        for path in ("/p/raw/zip", "/p/raw/pdf/README.md"):
            r = c.get(path, headers=AUTH)
            assert r.status_code == 200, path
            _assert_never_framed(r)
    sys.modules.pop("app", None)


def test_plain_text_off_the_raw_route_is_not_framed(client):
    # Raw is recognised by its route as well as its type: a text/plain answer anywhere else (no
    # route sends one today; this one is added for the test only) keeps 'none' and DENY.
    import app
    from fastapi.responses import PlainTextResponse

    app.app.add_api_route("/p/proj-a/plain-test", lambda: PlainTextResponse("x"), methods=["GET"])
    r = client.get("/p/proj-a/plain-test", headers=AUTH)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    _assert_never_framed(r)


def test_headers_under_the_stacks_docs_base_path(monkeypatch, docs_tree):
    """The BPS.ai stack serves the portal with DOCS_BASE_PATH=/docs; the framing is the same."""
    with TestClient(_load_app(monkeypatch, docs_tree, TOKEN, "/docs")) as c:
        import app

        assert app.DOCS_BASE_PATH == "/docs"
        for path in FRAMED_PATHS:
            r = c.get(path, headers=AUTH)
            assert r.status_code == 200, path
            _assert_framed_by_self_only(r)
        assert 'href="/docs/p/proj-a"' in c.get("/", headers=AUTH).text
        for path in ("/p/proj-a/zip", "/healthz", "/docs"):
            _assert_never_framed(c.get(path, headers=AUTH))
    sys.modules.pop("app", None)
