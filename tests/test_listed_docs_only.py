"""The doc, raw and PDF routes serve only the docs the project page lists.

They used to serve any file under a project whose path segments were plain names: source files,
data files, and Markdown the include patterns do not match (so it never appears in the tree or the
ZIP). A listed doc is one `_list_docs_in` yields: a `.md`/`.html` file matching `INCLUDE_PATTERNS`,
outside `EXCLUDE_DIRS`.
"""

from __future__ import annotations

import secrets

import pytest

from conftest import TOKEN

AUTH = {"Authorization": f"Bearer {TOKEN}"}
ROUTES = ("d", "raw", "pdf")

# Files that exist under the project but are not listed docs.
UNLISTED = (
    "settings.py",  # not a doc type
    "config/app.env",  # not a doc type, in a subdirectory
    "docs/data.json",  # under docs/, but not .md/.html
    "src/NOTES.md",  # Markdown the include patterns do not match
    "page.html",  # .html is listed only under docs/
    "node_modules/pkg/README.md",  # matches **/README.md but is in an excluded directory
)
LISTED = ("README.md", "docs/guide.md", "docs/page.html", "src/README.md")


@pytest.fixture()
def marker(docs_tree) -> str:
    """Add listed and unlisted files to proj-a; each unlisted file holds the returned marker."""
    value = "MARKER-" + secrets.token_hex(12)
    proj = docs_tree / "proj-a"
    for rel in UNLISTED:
        (proj / rel).parent.mkdir(parents=True, exist_ok=True)
        (proj / rel).write_text(f"{value}\n")
    (proj / "docs" / "page.html").write_text("<p>Listed page.</p>\n")
    (proj / "src" / "README.md").write_text("# Source\n\nListed readme.\n")
    return value


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("rel", UNLISTED)
def test_an_unlisted_file_is_not_served(client, marker, route, rel):
    r = client.get(f"/p/proj-a/{route}/{rel}", headers=AUTH)
    assert r.status_code == 404, (route, rel, r.status_code)
    assert r.json()["detail"] == "doc not found"
    assert marker.encode() not in r.content


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("rel", LISTED)
def test_a_listed_doc_is_served(client, marker, route, rel):
    r = client.get(f"/p/proj-a/{route}/{rel}", headers=AUTH)
    assert r.status_code == 200, (route, rel, r.status_code, r.text[:200])


def test_every_doc_the_project_page_links_to_opens(client, marker):
    import app

    project_dir = app._safe_project_dir("proj-a")
    listed = sorted(str(rel) for rel, _ in app._list_docs_in(project_dir))
    # docs/leak.md is the fixture's symlink out of the root; it is listed and refused (test_paths.py).
    assert listed == ["README.md", "docs/guide.md", "docs/leak.md", "docs/page.html", "src/README.md"]
    for rel in listed:
        r = client.get(f"/p/proj-a/raw/{rel}", headers=AUTH)
        assert r.status_code == (400 if rel == "docs/leak.md" else 200), (rel, r.status_code)


def test_a_missing_file_is_still_404(client, marker):
    r = client.get("/p/proj-a/raw/docs/nope.md", headers=AUTH)
    assert r.status_code == 404 and r.json()["detail"] == "doc not found"
