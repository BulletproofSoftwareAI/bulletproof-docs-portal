"""The app's version and the top CHANGELOG entry stay in step."""

from __future__ import annotations

import re

from conftest import REPO_ROOT


def test_changelog_top_entry_matches_app_version(client):
    import app

    changelog = (REPO_ROOT / "CHANGELOG.md").read_text()
    top = re.search(r"^## (\S+)", changelog, re.M)
    assert top, "CHANGELOG.md has no version heading"
    assert top.group(1) == app.__version__
    assert app.app.version == app.__version__
