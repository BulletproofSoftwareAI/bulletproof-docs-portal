"""The project index never emits a raw directory name as markup."""

from __future__ import annotations

from pathlib import Path

import pytest

from conftest import TOKEN

AUTH = {"Authorization": f"Bearer {TOKEN}"}

# Legal directory names on macOS and Linux that would break out of the href attribute or the
# element text if interpolated unescaped. /p/<name> refuses them (400), so listing them is useless.
HOSTILE = ['x"><img src=x onerror=alert(1)>', "a<b", "q'uote"]


@pytest.fixture()
def hostile_root(docs_tree: Path) -> Path:
    for name in HOSTILE:
        (docs_tree / name).mkdir()
        (docs_tree / name / "README.md").write_text("# hostile\n")
    return docs_tree


@pytest.mark.parametrize("name", HOSTILE)
def test_index_does_not_emit_a_raw_hostile_project_name(hostile_root, client, base_path, name):
    r = client.get("/", headers=AUTH)
    assert r.status_code == 200
    assert name not in r.text
    assert "<img" not in r.text
    # The safe project is still listed.
    assert f'href="{base_path}/p/proj-a"' in r.text


def test_index_skips_names_the_project_route_refuses(hostile_root, client):
    r = client.get("/", headers=AUTH)
    # The fixture's two valid-segment entries are proj-a and the symlink "linked"; the three
    # hostile names are not counted.
    assert "Projects (2)" in r.text, r.text[:400]


# PR 7 review 1, Low 1: a segment with one final newline is not a plain segment. With a "$"
# anchor and match() it passed; fullmatch refuses it both in a request and in a listing.
def test_a_segment_with_a_final_newline_is_refused(docs_tree, client):
    (docs_tree / "proj-b\n").mkdir()
    (docs_tree / "proj-b\n" / "README.md").write_text("# newline\n")
    r = client.get("/", headers=AUTH)
    assert "Projects (2)" in r.text and "proj-b" not in r.text, r.text[:400]
    # (A final newline after a document path never reaches the app's check: Starlette's own
    # route pattern, anchored with "$", already ends the path before it.)
    for path in ("/p/proj-a%0A", "/p/proj-a%0A/zip", "/p/proj-a%0A/d/README.md"):
        r = client.get(path, headers=AUTH)
        assert r.status_code == 400, (path, r.status_code)


# PR 7 review 1, Low 2: DOCS_ROOT, which every page shows, is escaped like any other value.
def test_the_docs_root_shown_in_the_header_is_escaped(monkeypatch, tmp_path, base_path):
    import sys

    from fastapi.testclient import TestClient

    from conftest import _load_app

    root = tmp_path / 'r"><b>x'
    (root / "proj-a").mkdir(parents=True)
    (root / "proj-a" / "README.md").write_text("# a\n")
    with TestClient(_load_app(monkeypatch, root, TOKEN, base_path)) as c:
        r = c.get("/", headers=AUTH)
    sys.modules.pop("app", None)
    assert r.status_code == 200
    assert "<b>x" not in r.text and 'r"><b>' not in r.text
    assert "r&quot;&gt;&lt;b&gt;x" in r.text
