"""The pages' light and dark themes: which one applies, and that text stays readable in both."""

from __future__ import annotations

import re

import pytest

from conftest import TOKEN

AUTH = {"Authorization": f"Bearer {TOKEN}"}
DARK_BY_SYSTEM = '@media (prefers-color-scheme: dark) { :root:not([data-theme="light"])'
DARK_BY_CHOICE = '\n:root[data-theme="dark"]'
# Text on background: every pair the page rules set, hover states included.
PAIRS = [
    ("text", "bg"), ("text", "card"), ("text", "fill"),
    ("muted", "bg"), ("muted", "card"), ("muted", "fill"),
    ("link", "bg"), ("link", "card"), ("link", "fill"), ("link", "link-wash"),
    ("quote-text", "card"), ("quote-text", "fill"),
    ("header-text", "header-bg"), ("pre-text", "pre-bg"),
    ("btn-text", "btn"), ("btn-text", "btn-hover"),
    ("btn-text", "btn-2"), ("btn-text", "btn-2-hover"),
]


def _css(client) -> str:
    page = client.get("/p/proj-a", headers=AUTH)
    assert page.status_code == 200
    return re.search(r"<style>(.*?)</style>", page.text, re.S).group(1)


def _block(css: str, selector: str) -> str:
    assert css.count(selector + " {") == 1, selector
    return css.split(selector + " {", 1)[1].split("}", 1)[0]


def _colours(block: str) -> dict[str, str]:
    return dict(re.findall(r"--([a-z0-9-]+): (#[0-9a-f]{6});", block))


def _luminance(colour: str) -> float:
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(one: str, two: str) -> float:
    high, low = sorted((_luminance(one), _luminance(two)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_dark_follows_the_system_and_a_choice_wins(client):
    css = _css(client)
    dark = _block(css, DARK_BY_SYSTEM)
    assert dark == _block(css, DARK_BY_CHOICE)
    assert "color-scheme: dark;" in dark
    assert "color-scheme: light;" in _block(css, "\n:root")


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_text_contrast_is_at_least_4_5(client, theme):
    css = _css(client)
    colours = _colours(_block(css, "\n:root"))
    if theme == "dark":
        colours |= _colours(_block(css, DARK_BY_CHOICE))
    ratios = {pair: _contrast(colours[pair[0]], colours[pair[1]]) for pair in PAIRS}
    assert not {pair: round(ratio, 2) for pair, ratio in ratios.items() if ratio < 4.5}


def test_the_page_rules_name_no_fixed_colour(client):
    """A colour outside the two themes would stay the same in the dark."""
    css = _css(client)
    rules = css.split(DARK_BY_CHOICE + " {", 1)[1].split("}", 1)[1]
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", rules)
    used = set(re.findall(r"var\(--([a-z0-9-]+)\)", rules))
    assert used == set(_colours(_block(css, "\n:root")))


def test_no_page_has_an_inline_colour(client, docs_tree):
    pages = [client.get(path, headers=AUTH).text
             for path in ("/", "/p/proj-a", "/p/proj-a/d/README.md")]
    for doc in (docs_tree / "proj-a").rglob("*.md"):
        doc.unlink()
    (docs_tree / "linked").unlink()
    pages.append(client.get("/", headers=AUTH).text)
    assert "No projects with documentation found." in pages[-1]
    for page in pages:
        assert not re.findall(r'style="[^"]*color', page)


def test_the_pdf_stays_light(client):
    import app

    assert "var(--" not in app.PRINT_CSS and "color-scheme" not in app.PRINT_CSS
    assert "sans-serif; color: #111; }" in app.PRINT_CSS
