"""The conductor's documents appear with no sync step.

conductor-dev's document generator (`templates/scaffold-compliance.sh`) writes into the project it
runs in: `<project>/docs/COMPLIANCE-OVERVIEW.md`. With `DOCS_ROOT` (or, in Docker,
`DOCS_HOST_ROOT`) set to the folder the projects sit in, the portal lists that project and serves
the document as it is, so conductor-dev's `CONDUCTOR_DOC_SYNC_HOOK` can stay unset. The project
here has no README: the generated document is its only doc, as in a project the conductor has just
started.
"""

from __future__ import annotations

from conftest import TOKEN

AUTH = {"Authorization": f"Bearer {TOKEN}"}
PROJECT = "conductor-demo"
DOC = "docs/COMPLIANCE-OVERVIEW.md"
# The generator's shape: a title naming the project, a version, a table and checkbox lines.
GENERATED = (
    f"# Compliance Overview: {PROJECT}\n\n"
    "**Version:** 1.2.3\n\n"
    "| Section | Status |\n|---|---|\n| §1 Scope | DRAFT |\n\n"
    "  □ §25 Approval signatures\n"
)


def _add_conductor_project(docs_tree):
    proj = docs_tree / PROJECT
    (proj / "docs").mkdir(parents=True)
    (proj / "package.json").write_text(f'{{"name": "{PROJECT}", "version": "1.2.3"}}\n')
    (proj / DOC).write_text(GENERATED)


def test_the_conductors_project_is_listed(client, docs_tree):
    _add_conductor_project(docs_tree)
    r = client.get("/", headers=AUTH)
    assert r.status_code == 200
    assert f'/p/{PROJECT}"' in r.text, r.text[:500]


def test_the_conductors_document_is_linked_and_opens(client, docs_tree):
    _add_conductor_project(docs_tree)
    page = client.get(f"/p/{PROJECT}", headers=AUTH)
    assert page.status_code == 200
    assert f'/p/{PROJECT}/d/{DOC}"' in page.text, page.text[:500]
    doc = client.get(f"/p/{PROJECT}/d/{DOC}", headers=AUTH)
    assert doc.status_code == 200
    assert f"Compliance Overview: {PROJECT}" in doc.text and "1.2.3" in doc.text


def test_the_conductors_document_exports_as_pdf(client, docs_tree):
    _add_conductor_project(docs_tree)
    r = client.get(f"/p/{PROJECT}/pdf/{DOC}", headers=AUTH)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.content.startswith(b"%PDF-")
