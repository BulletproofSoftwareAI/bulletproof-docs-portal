"""The DOCS_PORTAL_TOKEN gate: fail closed (503), reject (401), admit (200)."""

from __future__ import annotations

import pytest

from conftest import TOKEN

PROTECTED = [
    "/",
    "/p/proj-a",
    "/p/proj-a/d/README.md",
    "/p/proj-a/raw/README.md",
    "/p/proj-a/pdf/docs/guide.md",
    "/p/proj-a/zip",
    # The API pages sit behind the same gate (app.py require_token: only /healthz is public).
    "/docs",
    "/docs/oauth2-redirect",
    "/redoc",
    "/openapi.json",
    # No route: the gate answers before the 404, and before the trailing-slash redirect.
    "/nope",
    "/p/proj-a/",
]


@pytest.mark.parametrize("path", PROTECTED)
def test_unset_token_fails_closed_with_503(client_no_token, path):
    # Even a request that carries a token is refused while the server has none configured.
    for headers in ({}, {"Authorization": f"Bearer {TOKEN}"}, {"X-Docs-Token": TOKEN}):
        r = client_no_token.get(path, headers=headers)
        assert r.status_code == 503, (path, headers, r.status_code)
        assert "DOCS_PORTAL_TOKEN is not set" in r.json()["detail"]


def test_healthz_stays_public_without_a_token(client_no_token):
    assert client_no_token.get("/healthz").status_code == 200


def test_healthz_reports_status_and_version_only(client, docs_tree):
    import app

    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "version": app.__version__}
    # The endpoint is unauthenticated, so it must not disclose where the docs live on disk.
    assert str(docs_tree) not in r.text
    assert str(docs_tree.resolve()) not in r.text


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer wrong-token"},
        {"Authorization": "Bearer "},
        {"Authorization": TOKEN},  # no "Bearer " scheme
        {"X-Docs-Token": "wrong-token"},
        {"X-Docs-Token": TOKEN[:-1]},
    ],
    ids=["none", "wrong-bearer", "empty-bearer", "no-scheme", "wrong-header", "truncated-header"],
)
@pytest.mark.parametrize("path", PROTECTED)
def test_missing_or_wrong_token_gets_401(client, path, headers):
    r = client.get(path, headers=headers)
    assert r.status_code == 401, (path, headers, r.status_code)
    assert r.json() == {"detail": "Unauthorized"}


@pytest.mark.parametrize(
    "headers",
    [{"Authorization": f"Bearer {TOKEN}"}, {"authorization": f"bearer {TOKEN}"}, {"X-Docs-Token": TOKEN}],
    ids=["bearer", "bearer-lowercase", "x-docs-token"],
)
def test_correct_token_gets_200(client, headers):
    index = client.get("/", headers=headers)
    assert index.status_code == 200
    assert "proj-a" in index.text

    doc = client.get("/p/proj-a/d/docs/guide.md", headers=headers)
    assert doc.status_code == 200
    assert "<em>guide</em>" in doc.text

    raw = client.get("/p/proj-a/raw/README.md", headers=headers)
    assert raw.status_code == 200
    assert raw.text.startswith("# Project A")


def test_pdf_route_needs_the_token(client):
    path = "/p/proj-a/pdf/docs/guide.md"
    denied = client.get(path)
    assert denied.status_code == 401
    assert denied.json() == {"detail": "Unauthorized"}

    allowed = client.get(path, headers={"Authorization": f"Bearer {TOKEN}"})
    assert allowed.status_code == 200
    assert allowed.headers["content-type"] == "application/pdf"


def test_pdf_export_returns_a_pdf(client):
    r = client.get("/p/proj-a/pdf/docs/guide.md", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF-")


# A header byte above 0x7F reaches the middleware as a non-ASCII str (Starlette decodes headers as
# latin-1). hmac.compare_digest refuses to compare non-ASCII str values and raises TypeError, which
# surfaced as a 500 with a server traceback instead of a 401.
@pytest.mark.parametrize(
    "headers",
    [
        {"X-Docs-Token": b"\xe9" + TOKEN.encode()[1:]},
        {"Authorization": b"Bearer \xe9" + TOKEN.encode()[1:]},
        {"X-Docs-Token": "café-token".encode("utf-8")},
    ],
    ids=["latin1-header", "latin1-bearer", "utf8-header"],
)
def test_non_ascii_token_gets_401_not_500(client, headers):
    r = client.get("/", headers=headers)
    assert r.status_code == 401, r.status_code
    assert r.json() == {"detail": "Unauthorized"}


def test_non_ascii_server_token_admits_its_utf8_bytes_and_rejects_others(monkeypatch, docs_tree):
    from fastapi.testclient import TestClient

    from conftest import _load_app

    server_token = "sésame-" + TOKEN
    with TestClient(_load_app(monkeypatch, docs_tree, server_token)) as c:
        ok = c.get("/", headers={"X-Docs-Token": server_token.encode("utf-8")})
        assert ok.status_code == 200, ok.status_code
        bad = c.get("/", headers={"X-Docs-Token": TOKEN})
        assert bad.status_code == 401, bad.status_code
        assert bad.json() == {"detail": "Unauthorized"}
