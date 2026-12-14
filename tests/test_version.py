"""The app's version and the top CHANGELOG entry stay in step."""

from __future__ import annotations

import re

from conftest import REPO_ROOT


def test_changelog_top_entry_matches_app_version(client):
    import app

    changelog = (REPO_ROOT / "CHANGELOG.md").read_text()
    # An "## Unreleased" section above the top release holds merged, unreleased changes.
    top = re.search(r"^## (?!Unreleased\b)(\S+)", changelog, re.M)
    assert top, "CHANGELOG.md has no version heading"
    assert top.group(1) == app.__version__
    assert app.app.version == app.__version__


def test_docs_state_the_app_version(client):
    """The /healthz examples in docs/ show the version the app reports."""
    import app

    for doc in ("docs/ADMINISTRATOR.md", "docs/HOW-TO-USE.md", "docs/INSTALL.md"):
        text = (REPO_ROOT / doc).read_text()
        versions = re.findall(r'"version":"([^"]+)"', text)
        assert versions, f"{doc} shows no version"
        assert set(versions) == {app.__version__}, (doc, versions)
