"""Paths outside DOCS_ROOT are refused with 400, whether reached by `..` or through a symlink."""

from __future__ import annotations

import io
import zipfile

import pytest

from conftest import CANARY, TOKEN

AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.mark.parametrize(
    "path",
    [
        "/p/proj-a/raw/..%2F..%2Foutside%2Fsecret.md",
        "/p/proj-a/d/..%2F..%2Foutside%2Fsecret.md",
        "/p/proj-a/pdf/..%2F..%2Foutside%2Fsecret.md",
        "/p/proj-a/raw/docs%2F..%2F..%2F..%2Foutside%2Fsecret.md",
        # ".." as the project segment (percent-encoded so the client does not normalise it away)
        "/p/%2E%2E/raw/outside%2Fsecret.md",
        "/p/%2E%2E/zip",
    ],
)
def test_dotdot_traversal_is_rejected_with_400(client, path):
    r = client.get(path, headers=AUTH)
    assert r.status_code == 400, (path, r.status_code)
    # Rejected by the input-shape check, before any filesystem call.
    assert r.json()["detail"] == "invalid path"
    assert CANARY not in r.text


@pytest.mark.parametrize(
    "path",
    [
        "/p/proj-a/raw/docs/leak.md",  # symlinked doc pointing outside the root
        "/p/proj-a/d/docs/leak.md",
        "/p/linked/raw/secret.md",  # symlinked project directory pointing outside the root
    ],
)
def test_symlink_escape_is_rejected_with_400(client, path):
    r = client.get(path, headers=AUTH)
    assert r.status_code == 400, (path, r.status_code)
    assert r.json()["detail"] == "path traversal"
    assert CANARY not in r.text


def test_zip_skips_a_symlink_that_leaves_the_project(client):
    r = client.get("/p/proj-a/zip", headers=AUTH)
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        names = zf.namelist()
        assert "proj-a/README.md" in names
        assert "proj-a/docs/leak.md" not in names
        for name in names:
            assert CANARY.encode() not in zf.read(name)
