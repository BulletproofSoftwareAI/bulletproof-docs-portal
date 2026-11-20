"""Shared fixtures: a throwaway DOCS_ROOT and a freshly imported app.

app.py reads DOCS_ROOT, DOCS_PORTAL_TOKEN and DOCS_BASE_PATH when it is imported, so every test gets
its own import with the environment it needs. Every test that uses `client` or `client_no_token`
runs twice: once without a base path and once with BASE_PATH.
"""

from __future__ import annotations

import importlib
import os
import secrets
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# A fresh random token for each test run; nothing is stored in the repository.
TOKEN = secrets.token_hex(24)
CANARY = "CANARY-outside-docs-root-7f3a"
# The prefix the bulletproofsoftware stack serves the portal under.
BASE_PATH = "/api/docs-portal"


@pytest.fixture()
def docs_tree(tmp_path: Path) -> Path:
    """DOCS_ROOT with one project, plus a canary file outside the root.

    tmp/root/proj-a/README.md
    tmp/root/proj-a/docs/guide.md
    tmp/root/proj-a/docs/leak.md -> tmp/outside/secret.md   (symlinked doc)
    tmp/root/linked              -> tmp/outside             (symlinked project)
    tmp/outside/secret.md        (contains CANARY; reachable only by escaping the root)
    """
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    (root / "proj-a" / "docs").mkdir(parents=True)
    outside.mkdir()
    (root / "proj-a" / "README.md").write_text("# Project A\n\nHello from proj-a.\n")
    (root / "proj-a" / "docs" / "guide.md").write_text("# Guide\n\nSome *guide* text.\n")
    (outside / "secret.md").write_text(f"# Secret\n\n{CANARY}\n")
    os.symlink(outside / "secret.md", root / "proj-a" / "docs" / "leak.md")
    os.symlink(outside, root / "linked")
    return root


def _load_app(monkeypatch: pytest.MonkeyPatch, root: Path, token: str | None, base_path: str = ""):
    """Import app with this environment. An empty base_path leaves DOCS_BASE_PATH unset."""
    monkeypatch.setenv("DOCS_ROOT", str(root))
    if token is None:
        monkeypatch.delenv("DOCS_PORTAL_TOKEN", raising=False)
    else:
        monkeypatch.setenv("DOCS_PORTAL_TOKEN", token)
    if base_path:
        monkeypatch.setenv("DOCS_BASE_PATH", base_path)
    else:
        monkeypatch.delenv("DOCS_BASE_PATH", raising=False)
    sys.modules.pop("app", None)
    return importlib.import_module("app").app


@pytest.fixture(params=["", BASE_PATH], ids=["no-base-path", "base-path"])
def base_path(request: pytest.FixtureRequest) -> str:
    """The DOCS_BASE_PATH the `client` fixtures start the app with."""
    return request.param


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch, docs_tree: Path, base_path: str):
    """Client for an app configured with TOKEN and base_path."""
    with TestClient(_load_app(monkeypatch, docs_tree, TOKEN, base_path)) as c:
        yield c
    sys.modules.pop("app", None)


@pytest.fixture()
def client_no_token(monkeypatch: pytest.MonkeyPatch, docs_tree: Path, base_path: str):
    """Client for an app started without DOCS_PORTAL_TOKEN."""
    with TestClient(_load_app(monkeypatch, docs_tree, None, base_path)) as c:
        yield c
    sys.modules.pop("app", None)
