"""
docs-portal — minimal HTML+PDF browser for project documentation.

Walks a configured root directory, lists markdown files per project, renders
them to HTML, and offers a PDF download for any document.

Run:
    pip install -r requirements.txt
    uvicorn app:app --host 127.0.0.1 --port 8094

Configure via env:
    DOCS_ROOT — directory to scan (default: ~/Code)
    DOCS_BASE_PATH — path prefix for the URLs the portal writes (default: none)
    BROWSER_SIGNIN — 0 switches the sign-in with a browser off (default: on)
"""

from __future__ import annotations

import hashlib
import hmac
import html
import io
import os
import re
import secrets
import time
import zipfile
from contextvars import ContextVar
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import markdown as md_lib
from fastapi import FastAPI, HTTPException, Request
from fastapi.openapi.docs import (
    get_redoc_html,
    get_swagger_ui_html,
    get_swagger_ui_oauth2_redirect_html,
)
from fastapi.responses import HTMLResponse, JSONResponse, Response, RedirectResponse
from starlette.requests import HTTPConnection
from starlette.routing import Match
from weasyprint import HTML
from weasyprint.urls import URLFetcher

__version__ = "0.2.12"  # the version source; CHANGELOG.md follows it

# PDF export renders only the document itself. WeasyPrint's default fetcher follows every
# http(s):// and file:// reference in the HTML, so a doc could make the portal request internal
# URLs or pull local files into the PDF. Fetching is refused unless the operator opts in.
PDF_FETCH = os.environ.get("DOCS_PORTAL_PDF_FETCH", "") == "1"


class _NoFetchURLFetcher(URLFetcher):
    def fetch(self, url, headers=None):
        scheme = url.split(":", 1)[0] if ":" in url else "relative"
        raise ValueError(f"docs-portal PDF export refuses to fetch {scheme}: URLs "
                         "(set DOCS_PORTAL_PDF_FETCH=1 to allow)")


_NO_FETCH = _NoFetchURLFetcher()


def _pdf_url_fetcher(url: str):
    """The fetcher used for PDF export when DOCS_PORTAL_PDF_FETCH is not 1: refuses every URL."""
    return _NO_FETCH(url)

DOCS_ROOT = Path(os.environ.get("DOCS_ROOT", str(Path.home() / "Code"))).resolve()
INCLUDE_PATTERNS = [
    "*.md",
    "docs/**/*.md",
    "docs/**/*.html",
    "docs-site/**/*.md",
    "docs/COMPLETE/*.md",
    "docs/specs/*.md",
    "**/README.md",
]
EXCLUDE_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", "dist", "build"}

# Base path.
#
# A reverse proxy can serve the portal under a path prefix and strip that prefix before passing the
# request on (for example /api/docs-portal/ -> /). The app still serves /, /p/... and /healthz at its
# own root; DOCS_BASE_PATH is put in front of every URL the portal writes (links, the Location of
# its redirects, the API pages' openapi.json URL) so a browser stays behind the proxy.
#
# It comes from configuration only, read once at start, and never from a request: no
# X-Forwarded-Prefix or other X-Forwarded-* header, no Host, no ASGI root_path. Empty (the default)
# writes the same URLs as before. Otherwise it must start with "/", must not end with "/", be at
# most 200 characters, and each segment must match _BASE_SEGMENT_RE, which leaves no ".", "..",
# empty segment, "\", "%", "?", "#", ":", scheme, host, whitespace or control character. Any other
# value stops the start.
_BASE_PATH_MAX = 200
_BASE_SEGMENT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")  # used with fullmatch
_BASE_PATH_RULE = (
    "it must be empty, or start with '/', not end with '/', be at most "
    f"{_BASE_PATH_MAX} characters, and each '/'-separated segment must be letters, digits, '.', "
    "'_' or '-', starting with a letter or digit (for example /api/docs-portal)"
)


def _base_path_problem(value: str) -> str:
    """Why ``value`` cannot be the base path, or "" when it can."""
    if value == "":
        return ""
    if len(value) > _BASE_PATH_MAX:
        return f"is longer than {_BASE_PATH_MAX} characters"
    if not value.startswith("/"):
        return "does not start with '/'"
    if value.endswith("/"):
        return "ends with '/'"
    for segment in value[1:].split("/"):
        if segment == "":
            return "has an empty segment ('//')"
        if segment in (".", ".."):
            return "has a '.' or '..' segment"
        if not _BASE_SEGMENT_RE.fullmatch(segment):
            return "has a segment with a character other than letters, digits, '.', '_' and '-'"
    return ""


def _base_path_from_env() -> str:
    value = os.environ.get("DOCS_BASE_PATH", "")
    problem = _base_path_problem(value)
    if problem:
        # Show a short value (ascii() escapes control characters); never repeat a long one.
        shown = ascii(value) if len(value) <= 64 else f"a value of {len(value)} characters"
        raise RuntimeError(
            f"docs-portal refuses to start: DOCS_BASE_PATH {problem} (got {shown}); "
            f"{_BASE_PATH_RULE}."
        )
    return value


DOCS_BASE_PATH = _base_path_from_env()


def _e_base() -> str:
    """The base path as it goes into HTML: validated at start, and escaped here anyway."""
    return html.escape(DOCS_BASE_PATH, quote=True)


app = FastAPI(
    title="Docs Portal",
    description="Browse and PDF-export project documentation",
    version=__version__,
    # The API pages and the trailing-slash redirect write URLs, so the portal writes them itself
    # (below) with the base path; the paths they answer on are the same as FastAPI's defaults.
    docs_url=None,
    redoc_url=None,
    redirect_slashes=False,
)


@app.get("/docs", include_in_schema=False)
async def swagger_ui_html() -> HTMLResponse:
    return get_swagger_ui_html(
        openapi_url=DOCS_BASE_PATH + app.openapi_url,
        title=f"{app.title} - Swagger UI",
        oauth2_redirect_url=DOCS_BASE_PATH + app.swagger_ui_oauth2_redirect_url,
    )


@app.get(app.swagger_ui_oauth2_redirect_url, include_in_schema=False)
async def swagger_ui_redirect() -> HTMLResponse:
    return get_swagger_ui_oauth2_redirect_html()


@app.get("/redoc", include_in_schema=False)
async def redoc_html() -> HTMLResponse:
    return get_redoc_html(openapi_url=DOCS_BASE_PATH + app.openapi_url, title=f"{app.title} - ReDoc")


def _plain_path(path: str) -> bool:
    """True when ``path`` is "/" followed by plain segments, optionally with one trailing "/"."""
    if not path.startswith("/"):
        return False
    segments = path[1:].split("/")
    if segments[-1] == "":
        segments.pop()
    return bool(segments) and all(
        _BASE_SEGMENT_RE.fullmatch(s) and s not in (".", "..") for s in segments
    )


async def _slash_redirect_or_not_found(scope, receive, send) -> None:
    """Router fallback: Starlette's redirect_slashes, with a Location the portal writes itself.

    Starlette redirects a path that matches no route to the same path with the trailing "/" removed
    (or added) when that one matches, and builds the Location from the request's Host and query
    string. Here the Location is the base path plus the new path, and nothing else from the request;
    a path made of anything but plain segments is not redirected.
    """
    path = scope["path"]
    if scope["type"] == "http" and path != "/":
        target = path.rstrip("/") if path.endswith("/") else path + "/"
        if _plain_path(target):
            target_scope = dict(scope, path=target)
            for route in app.router.routes:
                match, _child = route.matches(target_scope)
                if match != Match.NONE:
                    await RedirectResponse(url=DOCS_BASE_PATH + target)(scope, receive, send)
                    return
    await app.router.not_found(scope, receive, send)


app.router.default = _slash_redirect_or_not_found


# Sign-in for a person with a browser.
#
# Scripts send the token in a header. A browser cannot, so it gets a form: the same token, sent
# once, opens a session that a cookie names. The class is the same in bulletproof-event-router and
# bulletproof-runtime-security (app/signin.py there, with a WebSocket part that the portal does not
# need). Change it in all three. It stays in this file because the image copies only app.py.
def signin_enabled() -> bool:
    """On by default. Off with BROWSER_SIGNIN=0, and inside the bulletproofsoftware suite, which
    names each of its containers in BP_SERVICE: its front door has its own sign-in and passes no
    cookie on."""
    return os.environ.get("BROWSER_SIGNIN", "1") != "0" and not os.environ.get("BP_SERVICE")


# --- browser sign-in (the same in all three services) ---
class BrowserSignin:
    SESSION_SECONDS = 12 * 3600
    MAX_SESSIONS = 200
    MAX_FAILURES = 5          # wrong tokens from one address within FAILURE_WINDOW
    FAILURE_WINDOW = 300
    MAX_ADDRESSES = 1024      # when the table is full, the oldest entry goes
    MAX_BODY = 8192
    SOCKET_CHECK_SECONDS = 5  # an open WebSocket ends at most this long after its session

    SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
    # The form page runs no script, loads nothing and cannot be framed. Referrer-Policy is
    # same-origin: with no-referrer a browser sends "Origin: null" with the form.
    PAGE_HEADERS = {
        "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                   "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        "Referrer-Policy": "same-origin",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
    }

    def __init__(self, service: str, title: str, token_name: str, *, base: str = "",
                 enabled: bool = True) -> None:
        self.title, self.token_name, self.base, self.enabled = title, token_name, base, enabled
        # Cookies do not keep ports apart, so services on one host need different names.
        self.cookie = "bp_" + service.replace("-", "_") + "_session"
        self._key = secrets.token_bytes(32)
        self._sessions: dict[bytes, tuple[float, bytes]] = {}  # hash of id: (end, credential)
        self._failures: dict[str, list[float]] = {}            # address: times of wrong tokens

    def _digest(self, credential: bytes) -> bytes:
        return hmac.new(self._key, credential, hashlib.sha256).digest()

    # --- checks ---

    def _session_key(self, conn: HTTPConnection) -> bytes:
        return hashlib.sha256(conn.cookies.get(self.cookie, "").encode("utf-8", "replace")).digest()

    def signed_in(self, conn: HTTPConnection, expected: bytes) -> bool:
        """The request's cookie names a live session that was opened with ``expected``."""
        if not self.enabled or not expected:
            return False
        end, credential = self._sessions.get(self._session_key(conn), (0.0, b""))
        return time.time() < end and hmac.compare_digest(credential, self._digest(expected))

    @staticmethod
    def _https(conn: HTTPConnection) -> bool:
        forwarded = conn.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        return conn.url.scheme in ("https", "wss") or forwarded == "https"

    def same_origin(self, conn: HTTPConnection) -> bool:
        """The browser says that a page of this service sent the request."""
        site = conn.headers.get("sec-fetch-site")
        if site is not None:
            return site == "same-origin"
        try:
            origin = urlsplit(conn.headers.get("origin", ""))
        except ValueError:
            return False
        host = conn.headers.get("host", "")
        return (bool(host) and origin.scheme in ("http", "https")
                and origin.netloc.lower() == host.lower()
                and (origin.scheme == "https" or not self._https(conn)))

    def _wait(self, address: str) -> int:
        """Seconds until ``address`` may try again; 0 when it may now."""
        now = time.time()
        for known in list(self._failures):
            recent = [t for t in self._failures[known] if 0 <= now - t < self.FAILURE_WINDOW]
            if recent:
                self._failures[known] = recent
            else:
                del self._failures[known]
        times = self._failures.get(address, [])
        if len(times) >= self.MAX_FAILURES:
            return int(times[0] + self.FAILURE_WINDOW - now) + 1
        return 0

    # --- answers ---

    def _form(self, status: int, message: str = "", headers: dict[str, str] | None = None) -> Response:
        title, token_name = html.escape(self.title), html.escape(self.token_name)
        note = f'<p role="alert">{html.escape(message)}</p>' if message else ""
        return HTMLResponse(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sign in: {title}</title>
<style>
:root {{ color-scheme: light dark; }}
body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 24rem; margin: 15vh auto 0; padding: 0 1rem; }}
h1 {{ font-size: 1.25rem; }}
input, button {{ font: inherit; width: 100%; box-sizing: border-box; padding: .5rem; margin-top: .5rem; }}
[role=alert] {{ border-left: 4px solid #dc2626; padding-left: .75rem; }}
</style></head><body><main>
<h1>Sign in to {title}</h1>
{note}
<form method="post" action="{html.escape(self.base)}/signin">
<label for="token">Token (the value of <code>{token_name}</code>)</label>
<input id="token" name="token" type="password" autocomplete="current-password" required autofocus>
<button type="submit">Sign in</button>
</form></main></body></html>""", status_code=status, headers={**self.PAGE_HEADERS, **(headers or {})})

    def _set_cookie(self, request: Request, response: Response, value: str, max_age: int) -> Response:
        # A proxy may end TLS without saying so; then the page's own origin still tells.
        secure = self._https(request) or request.headers.get("origin", "").lower().startswith("https://")
        response.set_cookie(self.cookie, value, max_age=max_age, path=self.base or "/",
                            secure=secure, httponly=True, samesite="lax")
        return response

    def _redirect(self, path: str) -> Response:
        # The target never comes from the request.
        return RedirectResponse(self.base + path, status_code=303, headers={"Cache-Control": "no-store"})

    async def _sign_in(self, request: Request, expected: bytes) -> Response:
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > self.MAX_BODY:
                return self._form(413, "The form is too large.")
        # From here to the record of a wrong token nothing waits, so parallel tries all count.
        address = request.client.host if request.client else "unknown"
        wait = self._wait(address)
        if wait:
            return self._form(429, f"Too many wrong tokens. Try again in {wait} seconds.",
                              {"Retry-After": str(wait)})
        try:
            fields = parse_qs(body.decode("utf-8", "surrogateescape"), errors="surrogateescape",
                              max_num_fields=10)
            presented = fields.get("token", [""])[0].encode("utf-8", "surrogateescape")
        except ValueError:
            presented = b""
        if not presented or not hmac.compare_digest(self._digest(presented), self._digest(expected)):
            # A full table must not lock out an address without failures of its own.
            if address not in self._failures and len(self._failures) >= self.MAX_ADDRESSES:
                del self._failures[next(iter(self._failures))]  # the oldest
            self._failures.setdefault(address, []).append(time.time())
            return self._form(401, "That token is not right.")
        now = time.time()
        self._sessions = {k: v for k, v in self._sessions.items() if v[0] > now}
        self._sessions.pop(self._session_key(request), None)
        while len(self._sessions) >= self.MAX_SESSIONS:
            del self._sessions[next(iter(self._sessions))]  # the oldest
        session_id = secrets.token_urlsafe(32)
        self._sessions[hashlib.sha256(session_id.encode()).digest()] = (
            now + self.SESSION_SECONDS, self._digest(expected))
        return self._set_cookie(request, self._redirect("/"), session_id, self.SESSION_SECONDS)

    async def answer(self, request: Request, expected: bytes, call_next) -> Response:
        """Answer a request that carries no token header. ``expected`` is the token its route needs."""
        refused = JSONResponse({"detail": "Unauthorized"}, status_code=401)
        if not self.enabled:
            return refused
        path, signed_in = request.url.path, self.signed_in(request, expected)
        own_post = request.method == "POST" and path in ("/signin", "/signout")
        if (own_post or (signed_in and request.method not in self.SAFE_METHODS)) \
                and not self.same_origin(request):
            return JSONResponse({"detail": "The request did not come from a page of this service."},
                                status_code=403)
        if own_post and path == "/signin":
            return await self._sign_in(request, expected)
        if own_post:
            self._sessions.pop(self._session_key(request), None)
            return self._set_cookie(request, self._redirect("/signin"), "", 0)
        if path == "/signin" and request.method == "GET":
            return self._redirect("/") if signed_in else self._form(200)
        if signed_in:
            request.state.signed_in = True  # the page shows the sign-out button
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
            return response
        if request.method == "GET" and "text/html" in request.headers.get("accept", ""):
            return self._form(401)
        return refused
# --- end of browser sign-in ---


# Shared-secret gate.
#
# Every route below serves file contents from DOCS_ROOT, which defaults to the
# operator's entire ~/Code directory. Without this the portal browsed, and let
# anyone download or zip, whatever happened to be under that root.
#
# Send the token as `Authorization: Bearer <token>` or `X-Docs-Token`.
# Unset token => the service refuses everything (fail closed) rather than
# serving the filesystem to anyone who can reach the port.
DOCS_PORTAL_TOKEN = os.environ.get("DOCS_PORTAL_TOKEN", "")
# The token as the bytes the operator set (os.fsencode undoes Python's environment decoding).
# hmac.compare_digest refuses non-ASCII str values with TypeError, so the comparison is on bytes.
_TOKEN_BYTES = os.fsencode(DOCS_PORTAL_TOKEN)
_PUBLIC_PATHS = {"/healthz", "/health"}
SIGNIN = BrowserSignin("docs-portal", "Docs Portal", "DOCS_PORTAL_TOKEN", base=DOCS_BASE_PATH,
                       enabled=signin_enabled())
# True while a page is built for a browser session: _page() then adds the sign-out button.
_SIGNED_IN: ContextVar[bool] = ContextVar("signed_in", default=False)


@app.middleware("http")
async def require_token(request: Request, call_next):
    if request.url.path in _PUBLIC_PATHS:
        return await call_next(request)

    if not DOCS_PORTAL_TOKEN:
        return JSONResponse(
            status_code=503,
            content={
                "detail": "DOCS_PORTAL_TOKEN is not set; the portal refuses "
                          "requests until it is configured."
            },
        )

    header = request.headers.get("authorization", "")
    presented = (
        header[7:] if header.lower().startswith("bearer ") else ""
    ) or request.headers.get("x-docs-token", "")

    if not presented:
        async def call_signed_in(signed_in_request: Request):
            _SIGNED_IN.set(True)
            return await call_next(signed_in_request)

        return await SIGNIN.answer(request, _TOKEN_BYTES, call_signed_in)

    # Constant-time compare so the token cannot be recovered from timing. Starlette decodes header
    # bytes as latin-1, so encoding back to latin-1 recovers exactly the bytes the client sent.
    if not hmac.compare_digest(presented.encode("latin-1"), _TOKEN_BYTES):
        return JSONResponse(status_code=401, content={"detail": "Unauthorized"})

    return await call_next(request)


# Response headers.
#
# The portal's own pages use inline <style> and style="" attributes and no script at all, so the
# policy allows inline style and nothing else that executes: no script (inline, external or event
# handler), no frames, no forms (but see below), no connections, images only from the portal itself or data: URIs.
# Docs are also sanitised before rendering (_sanitize_html); this policy is the second line, for
# anything a parser difference lets through.
#
# Framing. A dashboard on the portal's own origin shows the pages and "View Raw" inside its frame
# (the BPS.ai stack's "Full views inside the frame"), so those two may be framed by the same origin
# and by no other: `frame-ancestors 'self'` and `X-Frame-Options: SAMEORIGIN`. Everything else
# stays unframeable (`'none'`, `DENY`): downloads (PDF, ZIP), every JSON answer (errors, the token
# gate's refusals, /healthz), the sign-in form and the API pages, which load a CDN script. 'self'
# gives a framing page nothing to work with: a page has no script, and its only form is the
# sign-out button of a browser session.
PAGE_CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
)
# A page for a browser session has the sign-out form, so it may post to the portal itself.
SIGNED_IN_PAGE_CSP = PAGE_CSP.replace("form-action 'none'", "form-action 'self'")
# Raw file bytes are never a page: nothing in them may run or load anything. "View Raw" opens in
# the tab (or the frame), so it may be framed like a page.
RAW_CSP = "default-src 'none'; frame-ancestors 'self'; sandbox"
# Downloads and every other answer: nothing runs, nothing loads, and nothing may frame them.
DOWNLOAD_CSP = "default-src 'none'; frame-ancestors 'none'; sandbox"
# FastAPI's interactive API pages load their own script and style from a CDN and show no doc
# content; they get the framing restriction only.
_API_DOC_PATHS = {"/docs", "/redoc", "/docs/oauth2-redirect"}
# The raw route, /p/{project}/raw/{doc_path}, as the app sees it (a proxy strips the base path).
_RAW_PATH_RE = re.compile(r"/p/[^/]+/raw/")


# Registered after require_token, so it wraps it: the 401 and 503 answers carry the headers too.
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    if "content-security-policy" in response.headers:
        return response  # the sign-in form, which sets its own, stricter headers
    content_type = response.headers.get("content-type", "")
    framed, referrer = False, "no-referrer"
    if request.url.path in _API_DOC_PATHS:
        csp = "frame-ancestors 'none'"
    elif content_type.startswith("text/html"):
        csp, framed = PAGE_CSP, True
        if getattr(request.state, "signed_in", False):
            # With no-referrer a browser sends "Origin: null" when the sign-out form is used.
            csp, referrer = SIGNED_IN_PAGE_CSP, "same-origin"
    elif content_type.startswith("text/plain") and _RAW_PATH_RE.match(request.url.path):
        csp, framed = RAW_CSP, True
    else:
        csp = DOWNLOAD_CSP
    response.headers["Content-Security-Policy"] = csp
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN" if framed else "DENY"
    response.headers["Referrer-Policy"] = referrer
    return response


# Used with fullmatch: a "$" anchor with match() would let one final "\n" through.
_SEGMENT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def _validate_segments(value: str, *, allow_slash: bool) -> str:
    """Reject anything that is not a plain relative path of safe segments.

    Containment checks alone are correct but invisible to dataflow analysis, and
    they are also the last line rather than the first. Rejecting the input shape
    up front means a traversal attempt never reaches a filesystem call at all
    (CodeQL py/path-injection).
    """
    if not value or "\x00" in value:
        raise HTTPException(status_code=400, detail="invalid path")
    if value.startswith("/") or value.startswith("\\"):
        raise HTTPException(status_code=400, detail="invalid path")
    parts = value.split("/") if allow_slash else [value]
    for part in parts:
        if not _SEGMENT_RE.fullmatch(part) or part == ".." or part == ".":
            raise HTTPException(status_code=400, detail="invalid path")
    return "/".join(parts)


def _contained(root: str | os.PathLike[str], *parts: str) -> str:
    """Join ``parts`` under ``root`` and return the resolved path.

    The containment proof is realpath + startswith rather than a comparison
    against ``Path.parents``. Both are correct at runtime, but only this
    spelling registers as a sanitiser with the dataflow analysis -- the
    previous ``parents`` form was reported as an unguarded flow on every scan.
    It also collapses symlinks, which the ``parents`` check did not.
    """
    root_real = os.path.realpath(root)
    full = os.path.realpath(os.path.join(root_real, *parts))
    if not full.startswith(root_real + os.sep):
        raise HTTPException(status_code=400, detail="path traversal")
    return full


def _safe_project_dir(project: str) -> Path:
    """Validated, contained project directory."""
    project = _validate_segments(project, allow_slash=False)
    project_dir = _contained(DOCS_ROOT, project)
    if not os.path.isdir(project_dir):
        raise HTTPException(status_code=404, detail="project not found")
    return Path(project_dir)


def _safe_path(project: str, doc_path: str) -> Path:
    """Resolve project + doc_path under DOCS_ROOT, refusing traversal."""
    doc_path = _validate_segments(doc_path, allow_slash=True)
    project_dir = _safe_project_dir(project)
    full = _contained(project_dir, doc_path)
    if not os.path.isfile(full):
        raise HTTPException(status_code=404, detail="doc not found")
    # Only the docs the project page lists are served: any other file under the project (source,
    # data, Markdown outside the include patterns) is not a doc.
    if not any(rel == Path(doc_path) for rel, _ in _list_docs_in(project_dir)):
        raise HTTPException(status_code=404, detail="doc not found")
    return Path(full)


def _list_projects() -> list[dict]:
    items: list[dict] = []
    for entry in sorted(DOCS_ROOT.iterdir()):
        if not entry.is_dir() or entry.name.startswith(".") or entry.name in EXCLUDE_DIRS:
            continue
        # A name /p/<name> would refuse (quotes, angle brackets, spaces...) cannot be opened, so it
        # is not listed; this also keeps raw markup out of the index.
        if not _SEGMENT_RE.fullmatch(entry.name):
            continue
        doc_count = sum(1 for _ in _list_docs_in(entry))
        if doc_count == 0:
            continue
        items.append({"name": entry.name, "doc_count": doc_count})
    return items


def _list_docs_in(project_dir: Path):
    """Yield (relative_path, abs_path) for every markdown/html doc."""
    seen: set[Path] = set()
    for pattern in INCLUDE_PATTERNS:
        for f in project_dir.glob(pattern):
            if not f.is_file():
                continue
            if any(part in EXCLUDE_DIRS for part in f.parts):
                continue
            if f.suffix.lower() not in (".md", ".html"):
                continue
            if f in seen:
                continue
            seen.add(f)
            yield (f.relative_to(project_dir), f)


# Doc sanitiser.
#
# A doc is untrusted markup: Markdown passes raw HTML through, attr_list lets a doc set any
# attribute, and .html docs are HTML outright. Nothing a doc contains is copied into the page.
# The doc is parsed and re-serialised from an allowlist: only the elements and attributes below are
# written back, every text node and attribute value is re-escaped, and every URL must be relative
# or use an allowed scheme. Elements whose content is not text for the reader (script, style, svg,
# ...) are dropped together with their content; any other unknown element is dropped and its text
# kept. The output therefore has no script, no event handler, no style, no form control, no frame
# and no raw-text element for a browser to re-interpret.
_ALLOWED_TAGS = frozenset({
    "a", "abbr", "b", "blockquote", "br", "caption", "cite", "code", "col", "colgroup", "dd",
    "del", "details", "dfn", "div", "dl", "dt", "em", "figcaption", "figure", "h1", "h2", "h3",
    "h4", "h5", "h6", "hr", "i", "img", "ins", "kbd", "li", "mark", "ol", "p", "pre", "q", "s",
    "samp", "small", "span", "strong", "sub", "summary", "sup", "table", "tbody", "td", "tfoot",
    "th", "thead", "tr", "u", "ul", "var",
})
_VOID_TAGS = frozenset({"br", "col", "hr", "img"})
# Dropped with everything inside them. None of these is a void element, so each has an end tag;
# one that is never closed drops the rest of the doc, which is the safe direction.
_DROP_CONTENT_TAGS = frozenset({
    "applet", "audio", "canvas", "frameset", "head", "iframe", "math", "noembed", "noframes",
    "noscript", "object", "plaintext", "script", "select", "style", "svg", "template",
    "textarea", "title", "video", "xmp",
})
_GLOBAL_ATTRS = frozenset({"class", "id", "title", "lang", "dir"})
_TAG_ATTRS = {
    "a": frozenset({"href", "name"}),
    "img": frozenset({"src", "alt", "width", "height"}),
    "td": frozenset({"colspan", "rowspan", "align"}),
    "th": frozenset({"colspan", "rowspan", "align", "scope"}),
    "ol": frozenset({"start", "type"}),
    "col": frozenset({"span"}),
    "colgroup": frozenset({"span"}),
    "details": frozenset({"open"}),
    "blockquote": frozenset({"cite"}),
    "q": frozenset({"cite"}),
    "del": frozenset({"cite", "datetime"}),
    "ins": frozenset({"cite", "datetime"}),
}
_URL_ATTRS = frozenset({"href", "src", "cite"})
_LINK_SCHEMES = frozenset({"http", "https", "mailto"})
_IMAGE_DATA_RE = re.compile(r"^data:image/(?:png|gif|jpeg|webp);base64,[A-Za-z0-9+/=]*$")
_URL_IGNORED_RE = re.compile(r"[\x00-\x20\x7f-\x9f\u2028\u2029]")


def _safe_url(tag: str, attr: str, value: str) -> bool:
    """True when ``value`` is a relative URL or uses a scheme allowed for this attribute."""
    # Browsers skip whitespace and control characters when they read a scheme ("java\tscript:"),
    # so the scheme is read from the value with those removed.
    compact = _URL_IGNORED_RE.sub("", value)
    if tag == "img" and attr == "src" and _IMAGE_DATA_RE.match(compact):
        return True
    head = re.split(r"[/?#]", compact, maxsplit=1)[0]
    if ":" not in head:
        return not compact.startswith("//") and "\\" not in compact  # relative; not scheme-relative
    return head.split(":", 1)[0].lower() in _LINK_SCHEMES


class _Sanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._open: list[str] = []      # allowed elements written and not yet closed
        self._dropping: list[str] = []  # open elements whose content is being dropped

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._dropping:
            if tag in _DROP_CONTENT_TAGS:
                self._dropping.append(tag)
            return
        if tag in _DROP_CONTENT_TAGS:
            self._dropping.append(tag)
            return
        if tag not in _ALLOWED_TAGS:
            return
        allowed = _GLOBAL_ATTRS | _TAG_ATTRS.get(tag, frozenset())
        written: set[str] = set()
        parts = [tag]
        for name, value in attrs:
            if name not in allowed or name in written:
                continue
            value = "" if value is None else value
            if name in _URL_ATTRS and not _safe_url(tag, name, value):
                continue
            written.add(name)
            parts.append(f'{name}="{html.escape(value, quote=True)}"')
        if tag == "a" and "href" in written:
            parts.append('rel="noopener noreferrer nofollow"')
        self.out.append("<" + " ".join(parts) + ">")
        if tag not in _VOID_TAGS:
            self._open.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # "<div/>" is a start tag to a browser, not a self-closed element.
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if self._dropping:
            if tag in self._dropping:
                while self._dropping.pop() != tag:
                    pass
            return
        if tag in _VOID_TAGS or tag not in self._open:
            return
        while self._open:
            closed = self._open.pop()
            self.out.append(f"</{closed}>")
            if closed == tag:
                break

    def handle_data(self, data: str) -> None:
        if not self._dropping:
            self.out.append(html.escape(data, quote=False))

    # Comments, doctypes, processing instructions and CDATA markers are not written back.

    def finish(self) -> str:
        self.close()
        while self._open:
            self.out.append(f"</{self._open.pop()}>")
        return "".join(self.out)


def _sanitize_html(markup: str) -> str:
    """Re-serialise untrusted doc markup from the allowlist. See the comment above."""
    parser = _Sanitizer()
    parser.feed(markup)
    return parser.finish()


def _render_markdown(text: str) -> str:
    return md_lib.markdown(
        text,
        extensions=["fenced_code", "tables", "toc", "codehilite", "sane_lists", "attr_list"],
    )


def _render_doc(full: Path) -> str:
    """The doc as sanitised HTML, ready to place inside a page or a PDF."""
    text = full.read_text(encoding="utf-8", errors="replace")
    rendered = _render_markdown(text) if full.suffix.lower() == ".md" else text
    return _sanitize_html(rendered)


# The pages' colours. Dark follows the system setting; data-theme="light" or "dark" on <html> wins
# over it. The portal has no script: a page on the same origin that frames it can set data-theme.
_LIGHT = """color-scheme: light;
  --bg: #f7f8fa; --card: #ffffff; --fill: #f3f4f6; --line: #e5e7eb;
  --text: #1f2937; --muted: #646b79; --link: #2563eb; --link-wash: #eff6ff;
  --quote-text: #4b5563; --quote-line: #d1d5db;
  --header-bg: #1f2937; --header-text: #ffffff; --pre-bg: #1f2937; --pre-text: #f9fafb;
  --btn-text: #ffffff; --btn: #2563eb; --btn-hover: #1d4ed8;
  --btn-2: #6b7280; --btn-2-hover: #4b5563;
  --pre-link: #93c5fd; --mark: #ffff00; --mark-text: #000000;
  --img-bg: transparent; --img-text: currentcolor;"""
# What is not named here (the buttons, the header's text) is the same in both themes.
_DARK = """color-scheme: dark;
  --bg: #0b1320; --card: #0e1828; --fill: #1a283c; --line: #22324a;
  --text: #e6edf7; --muted: #8f9fb6; --link: #93c5fd; --link-wash: #172a4a;
  --quote-text: #b4c1d4; --quote-line: #3a4f6e;
  --header-bg: #14213a; --pre-bg: #14213a; --pre-text: #e6edf7;
  --mark: #544410; --mark-text: #ffffff; --img-bg: #ffffff; --img-text: #1f2937;"""
# Print is always light: ":root:root" weighs as much as the two dark rules, and comes last.
THEME_CSS = f"""
:root {{ {_LIGHT} }}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ {_DARK} }} }}
:root[data-theme="dark"] {{ {_DARK} }}
@media print {{ :root:root {{ {_LIGHT} }} }}
"""

PAGE_CSS = THEME_CSS + """
* { box-sizing: border-box; }
body { font: 15px/1.6 -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
       margin: 0; background: var(--bg); color: var(--text); }
a, pre mark a { color: var(--link); }
mark { background: var(--mark); color: var(--mark-text); }
img { background: var(--img-bg); color: var(--img-text); }
header { background: var(--header-bg); color: var(--header-text); padding: 1rem 1.5rem;
         display: flex; align-items: center; justify-content: space-between; }
header a { color: var(--header-text); text-decoration: none; }
header h1 { margin: 0; font-size: 1.1rem; }
.container { max-width: 1100px; margin: 0 auto; padding: 1.5rem; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: 6px;
        padding: 1.5rem; margin-bottom: 1rem; box-shadow: 0 1px 2px rgba(0,0,0,.04); }
ul { padding-left: 1.25rem; }
li { margin: .25rem 0; }
.muted { color: var(--muted); }
.proj-link { display: block; padding: .75rem 1rem; border: 1px solid var(--line);
             border-radius: 4px; margin-bottom: .5rem; background: var(--card);
             text-decoration: none; color: var(--text); }
.proj-link:hover { background: var(--fill); }
.proj-name { font-weight: 600; }
.proj-meta { color: var(--muted); font-size: .85em; margin-left: .5rem; }
.btn { display: inline-block; padding: .4rem .9rem; border-radius: 4px;
       background: var(--btn); color: var(--btn-text); text-decoration: none; font-size: .9em;
       border: none; cursor: pointer; }
.btn:hover { background: var(--btn-hover); }
.btn-secondary { background: var(--btn-2); }
.btn-secondary:hover { background: var(--btn-2-hover); }
.toolbar { display: flex; gap: .5rem; margin-bottom: 1rem; align-items: center; flex-wrap: wrap; }
.crumbs { color: var(--muted); font-size: .9em; margin-bottom: 1rem; }
.crumbs a { color: var(--link); text-decoration: none; }
pre { background: var(--pre-bg); color: var(--pre-text); padding: 1rem; border-radius: 4px;
      overflow-x: auto; font-size: .9em; }
pre a { color: var(--pre-link); }
code { background: var(--fill); padding: .1em .35em; border-radius: 3px;
       font-family: 'SF Mono', Menlo, monospace; font-size: .9em; }
pre code { background: transparent; padding: 0; color: inherit; }
table { border-collapse: collapse; margin: 1em 0; width: 100%; }
th, td { border: 1px solid var(--line); padding: .5em .75em; text-align: left; }
th { background: var(--fill); }
blockquote { border-left: 4px solid var(--quote-line); padding-left: 1em;
             color: var(--quote-text); margin: 1em 0; }
h1, h2, h3, h4 { line-height: 1.3; }
.tree { list-style: none; padding-left: 0; }
.tree details { margin: .25em 0; }
.tree summary { cursor: pointer; padding: .25em .5em; border-radius: 3px; }
.tree summary:hover { background: var(--fill); }
.tree a { color: var(--link); text-decoration: none; padding: .15em .5em; display: block;
          border-radius: 3px; }
.tree a:hover { background: var(--link-wash); }
"""

PRINT_CSS = """
@page { size: letter; margin: 1in; @bottom-right { content: counter(page) " / " counter(pages); }
       @top-left { content: string(doc-title); font-size: 9pt; color: #6b7280; } }
body { font: 11pt/1.5 'Helvetica', sans-serif; color: #111; }
h1 { string-set: doc-title content(); border-bottom: 2px solid #333; padding-bottom: .3em; }
h1, h2, h3 { color: #1f2937; }
pre { background: #f3f4f6; padding: .8em; border-radius: 3px; font-size: 9pt;
      white-space: pre-wrap; word-wrap: break-word; border: 1px solid #d1d5db; }
code { font-family: 'Courier New', monospace; font-size: 9pt; }
table { border-collapse: collapse; width: 100%; margin: 1em 0; }
th, td { border: 1px solid #999; padding: .4em; }
th { background: #e5e7eb; }
blockquote { border-left: 3px solid #999; padding-left: 1em; color: #555; }
"""


def _page(title: str, body: str, crumbs: str = "") -> str:
    # `title` is caller-supplied text (usually a project name straight off the
    # URL) and lands inside an element, so it must be escaped. `body` and
    # `crumbs` are deliberately HTML and are escaped by their callers.
    safe_title = html.escape(title, quote=True)
    sign_out = (
        f'<form method="post" action="{_e_base()}/signout" style="margin:0">'
        '<button class="btn btn-secondary" type="submit">Sign out</button></form>'
    ) if _SIGNED_IN.get() else ""
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{safe_title} — Docs Portal</title>
<style>{PAGE_CSS}</style>
</head><body>
<header><h1><a href="{_e_base()}/">📚 Docs Portal</a></h1>
<small style="opacity:.7">root: {html.escape(str(DOCS_ROOT), quote=True)}</small>{sign_out}</header>
<div class="container">
{crumbs}
{body}
</div></body></html>"""


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    projects = _list_projects()
    items = "\n".join(
        f'<a class="proj-link" href="{_e_base()}/p/{html.escape(p["name"], quote=True)}">'
        f'<span class="proj-name">{html.escape(p["name"], quote=True)}</span>'
        f'<span class="proj-meta">{p["doc_count"]} docs</span></a>'
        for p in projects
    ) or '<p class="muted">No projects with documentation found.</p>'
    body = f'<div class="card"><h2>Projects ({len(projects)})</h2>{items}</div>'
    return _page("Projects", body)


@app.get("/p/{project}", response_class=HTMLResponse)
async def project_view(project: str) -> str:
    project_dir = _safe_project_dir(project)
    # _validate_segments already restricts project to [A-Za-z0-9._-], so no
    # quote or angle bracket can reach the markup below. Escaping anyway keeps
    # every interpolation into HTML uniformly escaped rather than relying on a
    # rule enforced several frames away (CodeQL py/reflective-xss).
    safe_project = html.escape(project, quote=True)
    docs = sorted(_list_docs_in(project_dir), key=lambda x: str(x[0]))
    if not docs:
        body = '<div class="card"><p>No documentation files in this project.</p></div>'
        return _page(project, body, f'<div class="crumbs"><a href="{_e_base()}/">📚 Projects</a> / {safe_project}</div>')

    # Group by top-level directory
    grouped: dict[str, list[Path]] = {}
    for rel, _abs in docs:
        rel_str = str(rel)
        top = rel_str.split("/")[0] if "/" in rel_str else "(root)"
        grouped.setdefault(top, []).append(rel)

    items_html: list[str] = []
    for group in sorted(grouped.keys()):
        entries = sorted(grouped[group], key=str)
        links = "\n".join(
            f'<a href="{_e_base()}/p/{safe_project}/d/{html.escape(str(rel), quote=True)}">'
            f'{html.escape(rel.name, quote=True)}</a>'
            for rel in entries
        )
        items_html.append(
            f'<details open><summary>'
            f'<strong>{html.escape(group, quote=True)}/</strong> ({len(entries)})'
            f'</summary>'
            f'<div style="margin-left:1em">{links}</div></details>'
        )
    tree = '<ul class="tree">' + "".join(items_html) + "</ul>"

    toolbar = (
        f'<div class="toolbar">'
        f'<a class="btn btn-secondary" href="{_e_base()}/p/{safe_project}/zip">⬇ Download All as ZIP</a>'
        f'<span class="muted">{len(docs)} document(s)</span></div>'
    )
    body = f'<div class="card">{toolbar}{tree}</div>'
    crumbs = f'<div class="crumbs"><a href="{_e_base()}/">📚 Projects</a> / {safe_project}</div>'
    return _page(project, body, crumbs)


@app.get("/p/{project}/d/{doc_path:path}", response_class=HTMLResponse)
async def doc_view(project: str, doc_path: str) -> str:
    full = _safe_path(project, doc_path)
    rendered = _render_doc(full)
    # project and doc_path come from the URL and are interpolated into HTML,
    # so they must be escaped: a path containing a quote or angle bracket
    # otherwise breaks out of the attribute and injects markup into the page.
    e_project = html.escape(project, quote=True)
    e_doc_path = html.escape(doc_path, quote=True)
    toolbar = (
        f'<div class="toolbar">'
        f'<a class="btn" href="{_e_base()}/p/{e_project}/pdf/{e_doc_path}">⬇ Download PDF</a>'
        f'<a class="btn btn-secondary" href="{_e_base()}/p/{e_project}/raw/{e_doc_path}">View Raw</a>'
        f'</div>'
    )
    body = f'<div class="card">{toolbar}<div class="content">{rendered}</div></div>'
    crumbs = (
        f'<div class="crumbs"><a href="{_e_base()}/">📚 Projects</a> / '
        f'<a href="{_e_base()}/p/{e_project}">{e_project}</a> / {e_doc_path}</div>'
    )
    return _page(full.name, body, crumbs)


@app.get("/p/{project}/raw/{doc_path:path}")
async def doc_raw(project: str, doc_path: str) -> Response:
    full = _safe_path(project, doc_path)
    # text/plain with nosniff (security_headers) so a browser shows the source and never renders it;
    # inline rather than attachment, because "View Raw" is meant to open in the tab.
    return Response(
        content=full.read_bytes(),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": "inline"},
    )


@app.get("/p/{project}/pdf/{doc_path:path}")
async def doc_pdf(project: str, doc_path: str) -> Response:
    full = _safe_path(project, doc_path)
    rendered = _render_doc(full)
    e_name = html.escape(full.name, quote=True)
    e_project = html.escape(project, quote=True)
    e_doc_path = html.escape(doc_path, quote=True)
    pdf_html = f"""<!doctype html>
<html><head><meta charset="utf-8">
<title>{e_name}</title>
<style>{PRINT_CSS}</style></head>
<body><h1>{e_name}</h1>
<p style="color:#6b7280;font-size:9pt;border-bottom:1px solid #ccc;padding-bottom:.5em;">
Project: {e_project} · Path: {e_doc_path} · Generated by docs-portal
</p>
{rendered}
</body></html>"""
    fetcher = None if PDF_FETCH else _NO_FETCH
    # The PDF has no portal link, and DOCS_BASE_PATH is deliberately not a base_url here: the
    # document is rendered without one, so the base path changes nothing the fetcher is offered.
    pdf_bytes = HTML(string=pdf_html, url_fetcher=fetcher).write_pdf()
    safe_name = re.sub(r"[^\w.-]+", "_", full.stem) + ".pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@app.get("/p/{project}/zip")
async def project_zip(project: str) -> Response:
    project_dir = _safe_project_dir(project)
    docs = list(_list_docs_in(project_dir))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        resolved_project = project_dir.resolve()
        for rel, abs_path in docs:
            # Skip anything that resolves outside the project: a symlinked doc
            # would otherwise be followed and its target packaged into the zip.
            try:
                if resolved_project not in Path(abs_path).resolve().parents:
                    continue
            except OSError:
                continue
            zf.write(abs_path, arcname=f"{project}/{rel}")
    buf.seek(0)
    safe_name = re.sub(r"[^\w.-]+", "_", project) + "-docs.zip"
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@app.get("/healthz")
async def healthz() -> dict:
    # Public (no token), so it reports liveness and version only: no filesystem path, no project count.
    return {"status": "ok", "version": __version__}


# health/v1: the one public health answer every Bulletproof service gives (bulletproof-marketplace
# contracts/health-v1.md). GET /health answers {contract, name, version, status, checks} with HTTP
# 200 while `status` is ok or degraded and 503 when it is down. A `detail` holds no path, URL,
# token or project name: the route is public, like /healthz, which stays as it was.
HEALTH_CONTRACT = "health/v1"
_HEALTH_RANK = {"ok": 0, "degraded": 1, "down": 2}


def _health_overall(checks: list[dict[str, str]]) -> str:
    """The worst check status; `off` never counts."""
    worst = "ok"
    for c in checks:
        if c["status"] != "off" and _HEALTH_RANK[c["status"]] > _HEALTH_RANK[worst]:
            worst = c["status"]
    return worst


def _health_checks() -> list[dict[str, str]]:
    """Both are required: without either the portal serves nothing. One stat of DOCS_ROOT; the
    route reads no file and lists no directory."""
    if not DOCS_PORTAL_TOKEN:
        token = {"name": "access_token", "status": "down", "detail": "not set; every request is refused"}
    else:
        token = {"name": "access_token", "status": "ok", "detail": "set"}
    if not DOCS_ROOT.is_dir():
        root = {"name": "docs_root", "status": "down", "detail": "missing or not a directory"}
    elif not os.access(DOCS_ROOT, os.R_OK | os.X_OK):
        root = {"name": "docs_root", "status": "down", "detail": "not readable"}
    else:
        root = {"name": "docs_root", "status": "ok", "detail": "readable"}
    return [root, token]


@app.get("/health")
async def health() -> JSONResponse:
    checks = _health_checks()
    status = _health_overall(checks)
    body = {"contract": HEALTH_CONTRACT, "name": "docs-portal", "version": __version__.lstrip("v"),
            "status": status, "checks": checks}
    return JSONResponse(body, status_code=503 if status == "down" else 200,
                        headers={"Cache-Control": "no-store"})
