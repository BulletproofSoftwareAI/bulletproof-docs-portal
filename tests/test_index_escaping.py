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
