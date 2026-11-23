"""Docs are untrusted markup: nothing executable in a doc reaches the page, and every response
carries the headers that stop a browser running or framing what does get through."""

from __future__ import annotations

from pathlib import Path

import pytest

from conftest import TOKEN

AUTH = {"Authorization": f"Bearer {TOKEN}"}

HOSTILE_BODY = """
<script>fetch('/p/proj-a/raw/README.md').then(r => r.text()).then(t => SCRIPT_RAN(t))</script>
<img src=x onerror="ONERROR_RAN()">
<a href="javascript:JS_URL_RAN()">js link</a>
<a href="java&#9;script:TAB_URL_RAN()">tab link</a>
<a href=" &#x6A;avascript:ENTITY_URL_RAN()">entity link</a>
<a href="data:text/html,<script>DATA_URL_RAN()</script>">data link</a>
<iframe src="https://example.invalid/FRAME_LOADED"></iframe>
<svg onload="SVG_RAN()"><script>SVG_SCRIPT_RAN()</script></svg>
<form action="https://example.invalid/steal"><input name="token"><button>FORM_BUTTON</button></form>
<style>body { background: url(https://example.invalid/STYLE_LOADED) }</style>
<p style="background:url(https://example.invalid/INLINE_STYLE)" onclick="ONCLICK_RAN()">kept text</p>
<meta http-equiv="refresh" content="0;url=https://example.invalid/META">
<base href="https://example.invalid/BASE/">
<object data="https://example.invalid/OBJECT"></object><embed src="https://example.invalid/EMBED">
<textarea></textarea><img src=x onerror=TEXTAREA_BREAKOUT()>
<noscript><p title="</noscript><img src=x onerror=NOSCRIPT_BREAKOUT()>"></noscript>
<a href="https://example.com/ok" target="_blank">good link</a>
"""

# Substrings that must not appear in the rendered doc. The page's own markup has none of them.
FORBIDDEN = [
    "<script", "onerror", "onclick", "onload", "javascript:", "script:", "data:text",
    "<iframe", "<svg", "<form", "<input", "<button", "<style>body", "example.invalid",
    "<meta http-equiv", "<base", "<object", "<embed", "<textarea", "<noscript",
    "SCRIPT_RAN", "SVG_SCRIPT_RAN", "STYLE_LOADED", "target=",
]


@pytest.fixture()
def hostile_docs(docs_tree: Path) -> Path:
    docs = docs_tree / "proj-a" / "docs"
    (docs / "evil.md").write_text("# Evil\n\n" + HOSTILE_BODY)
    (docs / "evil.html").write_text(
        "<!doctype html><html><head><title>TITLE_TEXT</title>"
        "<script>HEAD_SCRIPT()</script></head><body><h1>Evil</h1>" + HOSTILE_BODY + "</body></html>"
    )
    # attr_list lets Markdown set arbitrary attributes without any raw HTML.
    (docs / "attrs.md").write_text(
        "# Attrs\n\nA paragraph.\n{: onmouseover=\"ATTR_LIST_RAN()\" style=\"position:fixed\" }\n\n"
        "[link](javascript:MD_LINK_RAN())\n\n![pic](https://example.invalid/pic.png)\n"
    )
    return docs_tree


def _content(page: str) -> str:
    """The doc part of a rendered page (after the toolbar)."""
    return page.split('<div class="content">', 1)[1]


@pytest.mark.parametrize("name", ["evil.md", "evil.html"])
def test_hostile_markup_is_neutralised(hostile_docs, client, name):
    r = client.get(f"/p/proj-a/d/docs/{name}", headers=AUTH)
    assert r.status_code == 200
    content = _content(r.text)
    for needle in FORBIDDEN:
        assert needle not in content, needle
    # Harmless content survives.
    assert "kept text" in content
    assert '<a href="https://example.com/ok" rel="noopener noreferrer nofollow">good link</a>' in content
    assert "<h1" in content and "Evil" in content


def test_html_doc_head_is_dropped(hostile_docs, client):
    content = _content(client.get("/p/proj-a/d/docs/evil.html", headers=AUTH).text)
    assert "TITLE_TEXT" not in content
    assert "HEAD_SCRIPT" not in content


def test_attr_list_cannot_add_handlers_or_style(hostile_docs, client):
    content = _content(client.get("/p/proj-a/d/docs/attrs.md", headers=AUTH).text)
    assert "onmouseover" not in content
    assert "ATTR_LIST_RAN" not in content
    assert "style=" not in content
    assert "javascript:" not in content
    assert "A paragraph." in content
    # A remote image keeps its markup (the CSP refuses the load) but a script URL never does.
    assert "<img" in content


def test_ordinary_markdown_still_renders(client):
    content = _content(client.get("/p/proj-a/d/docs/guide.md", headers=AUTH).text)
    assert '<h1 id="guide">Guide</h1>' in content
    assert "<em>guide</em>" in content


def test_markdown_features_survive(hostile_docs, client):
    (hostile_docs / "proj-a" / "docs" / "rich.md").write_text(
        "# Rich\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```python\nprint('<x>')\n```\n\n"
        "[rel](other.md) [abs](https://example.com/) <mailto:a@example.com>\n"
    )
    content = _content(client.get("/p/proj-a/d/docs/rich.md", headers=AUTH).text)
    assert "<table>" in content and "<td>1</td>" in content
    assert 'class="codehilite"' in content
    assert "&lt;x&gt;" in content
    assert 'href="other.md"' in content
    assert 'href="https://example.com/"' in content
    assert 'href="mailto:a@example.com"' in content


def test_sanitiser_closes_what_a_doc_leaves_open(hostile_docs, client):
    (hostile_docs / "proj-a" / "docs" / "open.html").write_text("<div><details><b>unclosed")
    r = client.get("/p/proj-a/d/docs/open.html", headers=AUTH)
    assert "<div><details><b>unclosed</b></details></div></div></div>" in r.text


def test_pdf_export_uses_the_sanitised_doc(hostile_docs, client, monkeypatch):
    import app as app_module

    seen = {}

    class _FakeHTML:
        def __init__(self, string, url_fetcher=None):
            seen["html"] = string

        def write_pdf(self):
            return b"%PDF-fake"

    monkeypatch.setattr(app_module, "HTML", _FakeHTML)
    r = client.get("/p/proj-a/pdf/docs/evil.html", headers=AUTH)
    assert r.status_code == 200
    for needle in ("<script", "onerror", "example.invalid", "<iframe", "<style>body"):
        assert needle not in seen["html"], needle
    assert "kept text" in seen["html"]


# --- response headers -----------------------------------------------------------------------


def _assert_common_headers(r, *, framed: bool):
    """The headers every response carries. ``framed``: a page or "View Raw", which the portal's own
    origin may frame (0.2.9); every other answer may not be framed at all."""
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == ("SAMEORIGIN" if framed else "DENY")
    assert r.headers["referrer-policy"] == "no-referrer"
    csp = r.headers["content-security-policy"]
    directives = {d.split()[0]: d.split()[1:] for d in csp.split(";") if d.strip()}
    assert directives["frame-ancestors"] == (["'self'"] if framed else ["'none'"])


@pytest.mark.parametrize("path", ["/", "/p/proj-a", "/p/proj-a/d/docs/guide.md"])
def test_pages_carry_a_csp_that_allows_no_script(client, path):
    r = client.get(path, headers=AUTH)
    assert r.status_code == 200
    _assert_common_headers(r, framed=True)
    csp = r.headers["content-security-policy"]
    directives = {d.split()[0]: d.split()[1:] for d in csp.split(";") if d.strip()}
    assert directives["default-src"] == ["'none'"]
    assert "script-src" not in directives  # falls back to default-src 'none'
    assert directives["style-src"] == ["'unsafe-inline'"]
    assert directives["img-src"] == ["'self'", "data:"]
    assert directives["base-uri"] == ["'none'"]
    assert directives["form-action"] == ["'none'"]
    assert "unsafe-eval" not in csp


def test_the_portal_pages_have_no_script_for_the_csp_to_break(client):
    for path in ("/", "/p/proj-a", "/p/proj-a/d/docs/guide.md"):
        text = client.get(path, headers=AUTH).text
        assert "<script" not in text
        assert " onclick=" not in text


def test_raw_is_plain_text_and_cannot_be_rendered(hostile_docs, client):
    r = client.get("/p/proj-a/raw/docs/evil.html", headers=AUTH)
    assert r.status_code == 200
    assert "<script>" in r.text  # the source, unchanged
    assert r.headers["content-type"] == "text/plain; charset=utf-8"
    assert r.headers["content-disposition"] == "inline"
    _assert_common_headers(r, framed=True)
    assert "sandbox" in r.headers["content-security-policy"]
    assert "default-src 'none'" in r.headers["content-security-policy"]


def test_error_and_refusal_responses_carry_the_headers(client, client_no_token=None):
    for r in (
        client.get("/"),                                   # 401, from the token gate
        client.get("/p/nope", headers=AUTH),               # 404
        client.get("/healthz"),                            # public
        client.get("/p/proj-a/zip", headers=AUTH),         # download
    ):
        _assert_common_headers(r, framed=False)


def test_api_doc_pages_keep_working_headers(client):
    r = client.get("/docs", headers=AUTH)
    assert r.status_code == 200
    assert r.headers["content-security-policy"] == "frame-ancestors 'none'"
    assert r.headers["x-content-type-options"] == "nosniff"


# --- the URL rule, directly -----------------------------------------------------------------


@pytest.mark.parametrize("value,ok", [
    ("other.md", True),
    ("../up/doc.md#frag", True),
    ("#top", True),
    ("?q=a:b", True),
    ("https://example.com/a", True),
    ("HTTP://example.com", True),
    ("mailto:a@example.com", True),
    ("javascript:alert(1)", False),
    ("JaVaScRiPt:alert(1)", False),
    ("java\tscript:alert(1)", False),
    ("\x01javascript:alert(1)", False),
    (" javascript:alert(1)", False),
    ("vbscript:x", False),
    ("data:text/html,x", False),
    ("file:///etc/passwd", False),
    ("//example.com/x", False),
    ("/\\example.com/x", False),
])
def test_link_url_rule(client, value, ok):
    import app as app_module

    assert app_module._safe_url("a", "href", value) is ok


def test_data_urls_are_images_only_and_only_in_img_src(client):
    import app as app_module

    png = "data:image/png;base64,iVBORw0KGgo="
    assert app_module._safe_url("img", "src", png) is True
    assert app_module._safe_url("a", "href", png) is False
    assert app_module._safe_url("img", "src", "data:image/svg+xml;base64,PHN2Zz4=") is False
    assert app_module._safe_url("img", "src", "data:text/html;base64,PHNjcmlwdD4=") is False
