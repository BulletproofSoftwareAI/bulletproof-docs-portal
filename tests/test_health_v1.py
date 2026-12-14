"""health/v1 conformance (bulletproof-marketplace contracts/health-v1.md).

GET /health: the shape; 503 only when a required check is down; public (no token), uncached;
no path, URL or secret in any detail. /healthz stays as it was.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import TOKEN, _load_app

SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")
SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")
# A detail carries counts, versions and error class names only.
LEAKS = re.compile(r"://|(?:^|\s)/[A-Za-z]|\\|@|token|secret|password|EXAMPLE-", re.I)


def assert_health_v1(body: dict, code: int, name: str) -> None:
    assert body["contract"] == "health/v1"
    assert body["name"] == name
    assert SEMVER.match(body["version"]), body["version"]
    assert body["status"] in ("ok", "degraded", "down")
    assert isinstance(body["checks"], list) and body["checks"]
    seen = set()
    for c in body["checks"]:
        assert set(c) == {"name", "status", "detail"}, c
        assert SNAKE.match(c["name"]) and c["name"] not in seen, c
        seen.add(c["name"])
        assert c["status"] in ("ok", "degraded", "down", "off"), c
        assert isinstance(c["detail"], str) and c["detail"] and not LEAKS.search(c["detail"]), c
    ranks = {"ok": 0, "degraded": 1, "down": 2}
    worst = max((ranks[c["status"]] for c in body["checks"] if c["status"] != "off"), default=0)
    assert ranks[body["status"]] == worst
    assert code == (503 if body["status"] == "down" else 200)


def _by_name(body: dict) -> dict:
    return {c["name"]: c for c in body["checks"]}


def test_ok_when_configured(client, docs_tree):
    import app

    r = client.get("/health")
    assert_health_v1(r.json(), r.status_code, "docs-portal")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["version"] == app.__version__
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["content-type"].startswith("application/json")
    assert {c["name"]: c["status"] for c in r.json()["checks"]} == {"docs_root": "ok", "access_token": "ok"}
    # Public: it must not disclose where the docs live, or any project name.
    assert str(docs_tree) not in r.text and "proj-a" not in r.text and TOKEN not in r.text


def test_public_and_the_same_for_every_caller(client):
    plain = client.get("/health")
    authed = client.get("/health", headers={"Authorization": f"Bearer {TOKEN}"})
    wrong = client.get("/health", headers={"Authorization": "Bearer wrong"})
    assert plain.status_code == authed.status_code == wrong.status_code == 200
    assert plain.json() == authed.json() == wrong.json()


def test_down_without_a_token(client_no_token):
    r = client_no_token.get("/health")
    assert_health_v1(r.json(), r.status_code, "docs-portal")
    assert r.status_code == 503
    assert _by_name(r.json())["access_token"] == {
        "name": "access_token", "status": "down", "detail": "not set; every request is refused"}
    # /healthz is unchanged: liveness only.
    assert client_no_token.get("/healthz").status_code == 200


def test_down_when_docs_root_is_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    missing = tmp_path / "nope"
    with TestClient(_load_app(monkeypatch, missing, TOKEN)) as c:
        r = c.get("/health")
    sys.modules.pop("app", None)
    assert_health_v1(r.json(), r.status_code, "docs-portal")
    assert r.status_code == 503
    assert _by_name(r.json())["docs_root"]["status"] == "down"
    assert str(missing) not in r.text


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any directory")
def test_down_when_docs_root_is_unreadable(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    root = tmp_path / "locked"
    root.mkdir()
    root.chmod(0)
    try:
        with TestClient(_load_app(monkeypatch, root, TOKEN)) as c:
            r = c.get("/health")
    finally:
        root.chmod(0o700)
        sys.modules.pop("app", None)
    assert_health_v1(r.json(), r.status_code, "docs-portal")
    assert _by_name(r.json())["docs_root"] == {"name": "docs_root", "status": "down", "detail": "not readable"}


def test_unreadable_branch_by_access(monkeypatch: pytest.MonkeyPatch, client):
    """The same branch without relying on file modes (CI may run as root)."""
    import app

    monkeypatch.setattr(app.os, "access", lambda *_a, **_k: False)
    r = client.get("/health")
    assert_health_v1(r.json(), r.status_code, "docs-portal")
    assert _by_name(r.json())["docs_root"]["detail"] == "not readable"


def test_healthz_unchanged(client):
    import app

    r = client.get("/healthz")
    assert r.json() == {"status": "ok", "version": app.__version__}
