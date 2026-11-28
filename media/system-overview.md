# Briefing Document: bulletproof-docs-portal 0.2.9

This document describes bulletproof-docs-portal 0.2.9 in Bulletproof suite v1.0.0, released 2026-11-28, public at github.com/BulletproofSoftwareAI/bulletproof-docs-portal, open for anyone to install.

---

## Executive Summary

`bulletproof-docs-portal` is a lightweight, single-process web application developed by Bulletproof Software to browse, inspect, and PDF-export project documentation across any workspace directory. It resolves the problem of fragmented repository documentation by walking a configured root directory (`DOCS_ROOT`), discovering Markdown and HTML documents, rendering them in a unified web interface, and providing options for single-page PDF generation or full project ZIP downloads.

The application operates without a database, persistent storage, frontend build steps, or complex user access management. It relies on a single shared secret token (`DOCS_PORTAL_TOKEN`) for access control, failing closed if unconfigured. Designed primarily to run locally or behind an authenticating reverse proxy, the system incorporates strict security boundaries: input path traversal validation, document HTML sanitization to strip executable code, a script-free Content-Security-Policy (CSP), and an outbound-URL-refusing fetcher during PDF rendering to prevent Server-Side Request Forgery (SSRF).

---

## Detailed Analysis of Key Themes

### 1. Overview and Core Functionality
`bulletproof-docs-portal` aggregates scattered repository documentation (such as `README.md` files or structured `docs/` folders) into an interactive portal. 

* **State Architecture**: The application holds no internal state, database, or cache. It reads dynamically from the filesystem on every request.
* **Core Capabilities**:
  * Scans subdirectories under `DOCS_ROOT` to identify projects containing documentation.
  * Displays an interactive tree of `.md` and `.html` files grouped by top-level directories.
  * Converts Markdown to HTML on demand and strips untrusted elements from HTML files.
  * Provides single-click PDF exporting for individual documents.
  * Bundles all valid documentation files in a project into a downloadable ZIP archive.
  * Serves raw untouched file bytes as `text/plain` for source inspection.

---

### 2. System Architecture and Discovery Process
The application consists of a single FastAPI module (`app.py`) backed by six direct dependencies.

```
Browser  --->  FastAPI App (app.py) on 127.0.0.1:8090  --->  Reads DOCS_ROOT (e.g., ~/Code)
```

#### Discovery Rules
1. **Project Identification**: Upon receiving a request for `/`, the app iterates through immediate subdirectories of `DOCS_ROOT`. It skips hidden files and specified build/vendor folders: `.git`, `node_modules`, `.venv`, `venv`, `__pycache__`, `.pytest_cache`, `dist`, and `build`. Subdirectories are surfaced as projects only if they contain at least one matching document.
2. **File Matching Patterns**: Within each project directory, the system executes fixed glob patterns (`INCLUDE_PATTERNS`):
   * `*.md`
   * `docs/**/*.md`
   * `docs/**/*.html`
   * `docs-site/**/*.md`
   * `docs/COMPLETE/*.md`
   * `docs/specs/*.md`
   * `**/README.md`
3. **Filtering**: Only files ending in `.md` or `.html` outside excluded directories are displayed and indexed.

---

### 3. Security, Safety, and Content Sanitization

#### Authentication & Authorization
* Access to all endpoints—excluding `/healthz`—requires presenting `DOCS_PORTAL_TOKEN` via either an `Authorization: Bearer <token>` or `X-Docs-Token: <token>` header.
* Token comparison is executed in constant time on raw bytes (`hmac.compare_digest`) to prevent timing attacks.
* If `DOCS_PORTAL_TOKEN` is missing from the server environment, the app fails closed by returning HTTP `503 Service Unavailable`. Missing or invalid request tokens return HTTP `401 Unauthorized`.

#### Traversal Guards and Listed-Docs Enforcement
* **Path Validation**: Project names and document paths pass through safe-segment checks (`_validate_segments`) and resolution via `os.path.realpath` (`_contained`) to ensure all accesses stay strictly inside `DOCS_ROOT`. Escapes using `..` or symlinks pointing outside `DOCS_ROOT` return HTTP `400 Bad Request`.
* **Listed-Docs Rule**: Requests to `/p/{project}/d/`, `/raw/`, and `/pdf/` must match an exact path produced by the project doc listing. Requests for unlisted files (e.g., `.txt`, `setup.py`, files in `node_modules`) or paths with mismatched casing return HTTP `404 Not Found`.

#### Content Sanitization & CSP
Documents are parsed and re-serialized through an allowlist serializer before HTML rendering or PDF export:
* **Stripped Elements**: `<script>`, `<style>`, `<iframe>`, `<object>`, `<svg>`, `<math>`, form controls, style attributes, and event handlers (`onerror`, `onclick`) are removed along with their content.
* **Link & Image Filtering**: Links keep only relative, `http:`, `https:`, and `mailto:` protocols (`javascript:` links are dropped). Images keep relative, `http(s):`, and base64 `data:image/` URIs.
* **HTTP Security Headers**: Responses carry `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and standard CSP settings (`default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'none'`).

#### PDF SSRF Prevention
WeasyPrint's default fetcher follows external network and local filesystem links, creating potential SSRF vulnerabilities. `bulletproof-docs-portal` overrides this behavior with a custom fetcher (`_NoFetchURLFetcher`) that refuses all external URLs and inline `data:` URIs during PDF generation. Network fetching can be optionally restored by setting `DOCS_PORTAL_PDF_FETCH=1`.

---

### 4. Installation, Dependencies, and Operational Requirements

#### Hardware & Environment Requirements
* **Python**: Python 3.10+ required (CI tested on Python 3.12).
* **System Native Libraries**: WeasyPrint relies on OS-level C libraries for Cairo and Pango rendering.
  * *macOS (Homebrew)*: `brew install cairo pango gdk-pixbuf libffi`
  * *Debian/Ubuntu*: `sudo apt-get install libcairo2 libpango-1.0-0 libpangoft2-1.0-0 libgdk-pixbuf-2.0-0`

#### Direct Python Dependencies
The application's runtime relies on six pinned Python packages:

| Package | Version | Primary Function |
| :--- | :--- | :--- |
| `fastapi` | 0.140.7 | Web framework and routing |
| `starlette` | 1.3.1 | Underlying ASGI toolkit |
| `uvicorn[standard]` | 0.32.0 | High-performance ASGI server |
| `markdown` | 3.8.1 | Markdown-to-HTML conversion |
| `pygments` | 2.20.0 | Syntax highlighting for code blocks |
| `weasyprint` | 70.0 | HTML-to-PDF conversion |

The full runtime graph contains 34 total transitive components, all operating under permissive or weak-copyleft licenses (MIT, BSD, Apache-2.0, LGPL/MPL multi-licenses).

---

### 5. API Endpoints and Interface Usage

| Method & Path | Auth Required | Purpose / Behavior |
| :--- | :--- | :--- |
| `GET /` | Yes | HTML index listing all projects and doc counts under `DOCS_ROOT`. |
| `GET /p/{project}` | Yes | Grouped HTML tree view of all documents in `{project}`, plus ZIP download button. |
| `GET /p/{project}/d/{doc_path}` | Yes | Renders a Markdown or HTML document inside the portal interface with toolbar. |
| `GET /p/{project}/raw/{doc_path}`| Yes | Serves untouched source bytes as `text/plain; charset=utf-8`. |
| `GET /p/{project}/pdf/{doc_path}`| Yes | Generates and downloads a print-formatted PDF document attachment. |
| `GET /p/{project}/zip` | Yes | Bundles all matched documents within `{project}` into a single ZIP archive. |
| `GET /healthz` | No | Public liveness probe returning JSON: `{"status":"ok","version":"0.2.9"}`. |

---

### 6. Configuration and System Administration

#### Environment Variables

| Variable | Default | Purpose & Rules |
| :--- | :--- | :--- |
| `DOCS_ROOT` | `~/Code` | Absolute directory path containing project subdirectories. Read once at startup. |
| `DOCS_PORTAL_TOKEN` | *unset* | Shared access secret. Unset state causes the server to return HTTP 503 to protected endpoints. |
| `DOCS_PORTAL_PDF_FETCH` | *unset* | When set exactly to `1`, allows PDF export to fetch remote references and inline images. |
| `DOCS_BASE_PATH` | *unset* | Path prefix added to links/redirects when running behind a prefix-stripping reverse proxy. Must match `^[A-Za-z0-9][A-Za-z0-9._-]*$`, start with `/`, have no trailing `/`, and be $\le 200$ characters. |

#### Service Management (systemd example)
For production deployments, the portal can be managed as a systemd service:

```ini
[Unit]
Description=bulletproof-docs-portal
After=network.target

[Service]
Type=simple
User=docs
WorkingDirectory=/opt/bulletproof-docs-portal
Environment=DOCS_ROOT=/srv/projects
EnvironmentFile=/etc/docs-portal/token
ExecStart=/opt/bulletproof-docs-portal/.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8090
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

---

### 7. What is New in Version 0.2.9 and Recent History

#### Key Changes in Version 0.2.9 (2026-11-23)
* **Same-Origin Framing Allowed for Pages and Raw Views**:
  * Standard portal pages (`/` and `/p/{project}/d/{doc_path}`) and raw file responses (`/p/{project}/raw/{doc_path}`) now output `frame-ancestors 'self'` and `X-Frame-Options: SAMEORIGIN` (replacing `'none'` and `DENY`).
  * This permits dashboards hosted on the exact same origin to render documentation pages within internal frames.
* **Unchanged Protection on Other Routes**:
  * Downloads (PDF and ZIP), JSON responses (errors, token challenges, `/healthz`), and API documentation pages (`/docs`, `/redoc`, `/docs/oauth2-redirect`) remain non-frameable (`frame-ancestors 'none'`, `X-Frame-Options: DENY`).

#### Summary of Recent Version Upgrades
* **0.2.8**: Added token-protection tests for `/docs`, `/redoc`, and `/openapi.json`; updated dependency documentation links (`https://uvicorn.dev/`); added Dependabot configuration with 14-day cooldowns.
* **0.2.7**: Introduced `DOCS_BASE_PATH` configuration for reverse proxies; fixed regex anchors to reject path segments ending with trailing newlines (`400`); HTML-escaped `DOCS_ROOT` in headers.
* **0.2.6**: Strictly restricted `/d/`, `/raw/`, and `/pdf/` routes to listed docs only (`404` for unlisted files or casing mismatches).
* **0.2.5**: Introduced document HTML sanitization, script removal, default framing restrictions, and script-free CSP.
* **0.2.3**: Introduced URL-refusing PDF fetcher (`_NoFetchURLFetcher`) to block SSRF during PDF rendering.
* **0.2.0**: Upgraded WeasyPrint to 70.0 to fix arbitrary code execution vulnerability CVE-2026-106443.

---

## Important Quotes with Context

> "One shared token, no database, no build step, one process."
> 
> — **Context**: Highlighted in the system overview, this core design principle emphasizes operational simplicity and minimal attack surface for local documentation rendering.

> "Treat these as required controls before it is reachable by anyone else: 1. Keep the bind address local... 2. Front it with a reverse proxy that adds auth... 3. Constrain DOCS_ROOT to exactly what should be shared..."
> 
> — **Context**: Located in the Administrator Guide, this advice clarifies that `bulletproof-docs-portal` does not possess per-user permissions, requiring upstream infrastructure to manage multi-user access safely.

> "Pages and 'View Raw' may be framed by the portal's own origin... No other origin may frame them. This replaces 0.2.5's 'a portal page cannot be framed' for these two kinds of response only."
> 
> — **Context**: From the 0.2.9 Changelog, explaining the specific security relaxation made to support embedding doc views into unified same-origin dashboards.

> "PDF export now uses a fetcher that refuses every URL; external images and stylesheets are left out of PDFs."
> 
> — **Context**: From the 0.2.3 release notes, detailing the proactive mitigation added to eliminate local file inclusion and SSRF risks when converting untrusted Markdown or HTML into PDF files.

---

## Actionable Insights

1. **Deploy Behind Authenticating Frontends for Network Access**:
   * Because `DOCS_PORTAL_TOKEN` is a single shared secret without user isolation or rate limiting, bind the application to `127.0.0.1`. If exposing to broader teams, place an identity-aware proxy (e.g., Caddy or Nginx) in front of Uvicorn to handle user authentication.

2. **Configure Base Paths via Environment Only**:
   * When serving behind path-prefixing proxies (e.g., `/api/docs-portal/`), set `DOCS_BASE_PATH=/api/docs-portal` directly in the environment. Do not attempt to pass `X-Forwarded-Prefix` headers, as the app ignores request-supplied path headers to protect against path poisoning.

3. **Validate OS-Level Native Dependencies**:
   * Before launching Uvicorn in production or automated scripts, verify that native system packages (`libcairo2`, `libpango-1.0-0`, etc.) are installed. Failure to install these native binaries will cause `app.py` to fail at startup due to missing library bindings required by WeasyPrint.

4. **Prepare Document Authors for Sanitization Limits**:
   * Inform documentation contributors that embedded JavaScript, custom inline styles, form elements, external cross-origin images, and embedded `<svg>` or `<iframe>` tags are intentionally stripped in the portal UI for security. Authors should inspect raw files via the "View Raw" action if they require unrendered source layout.

5. **Utilize Version 0.2.9 Framing for Integrated Dashboards**:
   * Upgrade deployments to 0.2.9 if integrating the documentation portal into an enterprise administrative suite. Ensure the master dashboard shares the exact same origin as the portal to allow iframe rendering under the `SAMEORIGIN` frame-ancestors policy.