"""Shared fixtures: a throwaway DOCS_ROOT and a freshly imported app.

app.py reads DOCS_ROOT and DOCS_PORTAL_TOKEN when it is imported, so every test gets its own import
with the environment it needs.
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


def _load_app(monkeypatch: pytest.MonkeyPatch, root: Path, token: str | None):
    monkeypatch.setenv("DOCS_ROOT", str(root))
    if token is None:
        monkeypatch.delenv("DOCS_PORTAL_TOKEN", raising=False)
    else:
        monkeypatch.setenv("DOCS_PORTAL_TOKEN", token)
    sys.modules.pop("app", None)
    return importlib.import_module("app").app


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch, docs_tree: Path):
    """Client for an app configured with TOKEN."""
    with TestClient(_load_app(monkeypatch, docs_tree, TOKEN)) as c:
        yield c
    sys.modules.pop("app", None)


@pytest.fixture()
def client_no_token(monkeypatch: pytest.MonkeyPatch, docs_tree: Path):
    """Client for an app started without DOCS_PORTAL_TOKEN."""
    with TestClient(_load_app(monkeypatch, docs_tree, None)) as c:
        yield c
    sys.modules.pop("app", None)
