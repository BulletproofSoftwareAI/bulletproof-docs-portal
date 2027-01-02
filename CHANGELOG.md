# Changelog

All notable changes to bulletproof-docs-portal. Versions follow [Semantic Versioning](https://semver.org);
`__version__` in `app.py` is the version source.

## Unreleased

## 0.3.0 — 2027-01-01

Sign in to the portal with a browser. Minor release: header and API access is unchanged. Two runtime dependencies are newer.

### Upgrade

- **By itself, at the first start:** the sign-in form is on. The portal stores nothing and never writes to your documents.
- **To do, for a Compose install:** run this in the folder of your `compose.yaml` (on macOS, write `shasum -a 256` for `sha256sum`). It
  replaces `compose.yaml`, so carry over your own changes to that file. `.env` stays.

  ```bash
  base=https://github.com/BulletproofSoftwareAI/bulletproof-docs-portal/releases/download/v0.3.0
  curl -fsSLO "$base/bulletproof-docs-portal-docker-compose.yml"
  curl -fsSLO "$base/SHA256SUMS"
  sha256sum -c --ignore-missing SHA256SUMS &&
    mv bulletproof-docs-portal-docker-compose.yml compose.yaml &&
    docker compose up -d
  ```

- **To do, for an install from source:** in the checkout, then restart the portal:

  ```bash
  git fetch --tags && git checkout v0.3.0 && .venv/bin/pip install -r requirements.txt
  ```

- **The `compose.yaml` in the repository still starts 0.2.12.** The file attached to the release starts 0.3.0.
- **What behaves differently:** a request without a token that asks for HTML still gets 401, now with the sign-in form as its body instead
  of JSON. Every request that sends the token in a header gets the same pages and headers as before. To keep the JSON answer and have no
  browser sign-in, set `BROWSER_SIGNIN=0` in `.env` before you start the new version. The new `compose.yaml` passes that setting on; an
  older one does not.
- **If you run several workers or replicas:** browser sign-in needs one process, because each keeps its own sign-ins in memory. Run one
  worker, or set `BROWSER_SIGNIN=0` and keep several for clients that send the token in a header. The administrator guide recommended several
  workers until now.

### To go back to 0.2.12

Start the `compose.yaml` of the **0.3.0** tag, which names the 0.2.12 image (the file in the 0.2.12 tag starts 0.2.11). 0.2.12 ignores
`BROWSER_SIGNIN` and has no sign-in, so a browser again needs something that adds the header.

```bash
curl -fsSLO https://raw.githubusercontent.com/BulletproofSoftwareAI/bulletproof-docs-portal/v0.3.0/compose.yaml &&
  docker compose up -d
```

For an install from source, then restart the portal:

```bash
git checkout v0.2.12 && .venv/bin/pip install -r requirements.txt
```

### Added

- **Sign-in page.** Opened in a browser, the portal now shows a form; enter `DOCS_PORTAL_TOKEN` and the pages open, with a sign-out button.
  A session lasts 12 hours at most and ends when the portal restarts. Scripts, and a proxy that adds the header, get the same pages and
  headers as before. Rules and limits: docs/ADMINISTRATOR.md, "Sign-in with a browser". `BROWSER_SIGNIN=0` switches it off.

### Changed

- Runtime dependency (`requirements.txt`): `uvicorn[standard]` 0.56.0 → 0.58.0 (#52).
- Runtime dependency (`requirements.txt`): `starlette` 1.10.0 → 1.11.0 (#57).
- The SBOM in `docs/` lists the current dependencies again; it still named those of 0.2.10.
- **Each release attaches a compose file that starts exactly that release**, `bulletproof-docs-portal-docker-compose.yml`, pinned by digest
  and listed in the checksum file. The `compose.yaml` inside a tag names the release before it. See docs/INSTALL.md.
- `compose.yaml` starts the 0.2.12 image; in the 0.2.12 tag it still starts 0.2.11.
- **New overview picture, briefing and slide deck.** The briefing describes 0.3.0, the other two 0.2.12 (before: 0.2.9). The video is still the one for 0.2.9.
- Dependabot waits 14 days before it proposes a new version. Security updates do not wait.

## 0.2.12 — 2026-12-30

A dark theme for the pages, and `GET /health`.

### Added
- **Dark theme.** The pages follow the system's light or dark setting. `data-theme="light"` or
  `"dark"` on `<html>` wins over it, so a page on the same origin that frames the portal can pass
  on its own choice. `tests/test_theme.py` calculates the contrast of the text and background
  pairs it lists (text, links, code, marked text, tables, quotes, buttons): each is 4.5:1 or more
  in both themes. In the dark, images get a white backing. Print and the PDF stay light. The
  pages still have no script, and the content security policy is unchanged.
- **`GET /health` in the suite's `health/v1` shape** (bulletproof-marketplace
  `contracts/health-v1.md`): `contract`, `name` (`docs-portal`), `version`, `status` and two
  required checks, `docs_root` (missing, not a directory, or unreadable is `down`) and
  `access_token` (`DOCS_PORTAL_TOKEN` unset is `down`, since the portal then refuses every
  request). Public like `/healthz`, `Cache-Control: no-store`, HTTP 503 only when down. No detail
  names a path, the token or a project. `/healthz` is unchanged. Conformance tests in
  `tests/test_health_v1.py`.

### Changed
- In the light theme, links inside a document have the same blue as the portal's other links, those
  in a code block are light blue, and grey text is slightly darker.
- Runtime dependencies (`requirements.txt`): `fastapi` 0.165.0 → 0.166.0 (#38),
  `uvicorn[standard]` 0.55.0 → 0.56.0 (#37).
- `tests/test_version.py` skips an `## Unreleased` heading when it compares the top CHANGELOG
  entry with `__version__`.

## 0.2.11 — 2026-12-11

Runtime dependency updates, and the first release built, scanned and signed by the
organisation's shared release workflow. No change to what the app serves.

### Changed

- Runtime dependencies (`requirements.txt`): `fastapi` 0.140.7 → 0.165.0 (#13, #26),
  `starlette` 1.3.1 → 1.10.0 (#16), `uvicorn[standard]` 0.32.0 → 0.55.0 (#15, #32),
  `markdown` 3.8.1 → 3.11.4 (#17, #27), `pygments` 2.20.0 → 2.21.0 (#14). Development:
  `httpx` 0.28.1 → 0.29.0 (#33).
- `compose.yaml` pulls the published release image by digest instead of building it (#22).
  It names the 0.2.10 image until the 0.2.11 image is published and repinned.

### Added

- `.github/workflows/release.yml`: a published release builds `linux/amd64` and
  `linux/arm64`, scans the image with trivy (a fixable HIGH or CRITICAL fails the release),
  pushes it to GHCR, signs it keyless with cosign and attaches an SPDX SBOM and checksums,
  through the shared `tool-release` workflow (#34).
- README: "With the conductor": point `DOCS_HOST_ROOT` (Docker) or `DOCS_ROOT` at the
  projects folder; conductor-dev's documents under `docs/` are listed, open and export as PDF
  with no sync step. `tests/test_conductor_docs.py` covers it (#28).

### CI

- CodeQL Action v3 → v4.39.5, pinned by commit (#29 moved to v4.39.3, #31 to v4.39.5); the
  `github/codeql-action` steps are bumped together (#30). `actions/checkout` 4.4.0 → 7.0.1 (#11),
  `actions/setup-python` 5.6.0 → 7.1.0 (#10).

### Documentation

- The docs match the code at 0.2.10 (#23); the NotebookLM media set was regenerated (#24).
- `/healthz` examples read 0.2.11.

## 0.2.10 — 2026-11-28

A standalone install: the documented port is 8094, and the repo ships a Dockerfile and a
compose file. No change to what the app serves.

### Changed

- **The documented port is 8094** (it was 8090) in the README, `docs/INSTALL.md`,
  `docs/ADMINISTRATOR.md`, `docs/HOW-TO-USE.md`, `docs/OVERVIEW.md` and the `app.py` docstring
  (#19). The suite already runs the portal on 8094, and 8090 is markdown-for-agents' port in the
  suite's shared port table. The app has no port default in code; a deployment that passes
  `--port 8090` is unaffected.

### Added

- `Dockerfile`: `python:3.12-slim` pinned by digest, Cairo, Pango and gdk-pixbuf for WeasyPrint
  plus `fonts-dejavu-core`, a non-root user (uid 10001) and a `/healthz` healthcheck (#19).
- `compose.yaml`: publishes `127.0.0.1:${DOCS_PORTAL_PORT:-8094}`, requires `DOCS_PORTAL_TOKEN`
  from `.env`, mounts the projects root (`${DOCS_HOST_ROOT:-..}`) read-only at `/docs`, with a
  read-only root filesystem, a tmpfs, `cap_drop: ALL` and `no-new-privileges` (#19).
  `.dockerignore` added; `.env` is ignored by git.
- README: a "Run in Docker" section and a link to the suite's shared port table.

### Documentation

- README: the suite's v1.0.0 is published and pins this repo at v0.2.9 (#20).
- `/healthz` examples read 0.2.10.

## 0.2.9 — 2026-11-23

Pages that a dashboard on the same origin can frame.

### Changed

- **Pages and "View Raw" may be framed by the portal's own origin.** They send
  `frame-ancestors 'self'` and `X-Frame-Options: SAMEORIGIN`, in place of `'none'` and `DENY`, so
  the BPS.ai dashboard can show them inside its frame on the same origin. No other origin may
  frame them. This replaces 0.2.5's "a portal page cannot be framed" for these two kinds of
  response only.
- Unchanged, and still unframeable (`frame-ancestors 'none'`, `X-Frame-Options: DENY`): PDF and
  ZIP downloads, every JSON answer (errors, the token gate's 401 and 503, `/healthz`) and the API
  pages `/docs`, `/redoc` and `/docs/oauth2-redirect`.
- Unchanged: the token check, the base path, the rest of each policy (no script, no form, no
  connection), the sanitiser and the listed-docs rule.

## 0.2.8 — 2026-11-23

The Code Hardener findings of 0.2.7 (comprehensive scan, 2026-11-23).

### Added

- **Tests that the API pages need the token.** `/docs`, `/docs/oauth2-redirect`, `/redoc` and
  `/openapi.json` were always behind the gate (only `/healthz` is public), but no test proved it.
  They join `tests/test_auth.py`'s protected paths for the 503 (no token configured) and 401
  (missing or wrong token) cases, with `/nope` (a path with no route) and `/p/proj-a/` (a
  trailing slash: the gate answers before the redirect).
- **`.github/dependabot.yml`**: weekly pip and github-actions version updates, each proposing a
  version only once it is 14 days old (`cooldown`).

### Fixed

- `docs/INSTALL.md` linked www.uvicorn.org, which no longer answers; it links https://uvicorn.dev/.

## 0.2.7 — 2026-11-20

Links that honour an installer-set base path.

### Added

- **`DOCS_BASE_PATH`**, a path prefix put in front of every URL the portal writes, for a reverse
  proxy that serves the portal under a prefix and strips it before the app (for example Caddy at
  `/api/docs-portal/`). v0.2.6 wrote absolute links (`href="/"`, `href="/p/..."`), so behind such a
  proxy every click left the portal. The prefix now leads the header link, the crumbs, the project
  list, the doc links, the PDF, raw and ZIP buttons, the `Location` of the trailing-slash redirect,
  and the openapi.json and OAuth2 redirect URLs on `/docs` and `/redoc`. The app still serves `/`,
  `/p/...` and `/healthz` at its own root. Unset or empty, every page is byte-for-byte as in
  v0.2.6.

### Fixed

- **A project or document segment with one final newline is refused** (400). The segment check
  used `match` with a `$` anchor, which lets a final `\n` through; it now uses `fullmatch`, in the
  request check and in the project listing. No file outside the listed docs was reachable before.
- **`DOCS_ROOT` in the page header is HTML-escaped**, like every other value the portal writes.

### Changes that break existing setups

- **A value outside the base path rule stops the start** (see Security). Unset is fine.
- **The trailing-slash redirect's `Location` is a path, not an absolute URL.** `/p/<project>/`
  still answers 307 to `/p/<project>`, but the header is now `/p/<project>` (after the base path)
  instead of `http://<Host>/p/<project>`; a browser lands on the same page. The query string is no
  longer carried over, and a path that is not plain segments (for example `/p/a%20b/`) answers 404
  instead of a redirect to a URL that answered 400.
- **`/docs` and `/redoc` take the openapi.json URL from `DOCS_BASE_PATH`**, not from an ASGI
  `root_path` (uvicorn `--root-path`). Their HTML is otherwise FastAPI's own.

### Security

- The base path comes from configuration only: `DOCS_BASE_PATH`, read once at start. No request
  header (`X-Forwarded-Prefix` or any other `X-Forwarded-*`, `Forwarded`, `Host`) and no ASGI
  `root_path` changes a URL the portal writes. The value must be empty, or start with `/`, not end
  with `/`, be at most 200 characters, with each segment matching `^[A-Za-z0-9][A-Za-z0-9._-]*$`;
  anything else stops the start with an error that repeats the value only when it is short. It is
  HTML-escaped in pages as well. The rule is in README.md and SECURITY.md.
- Starlette's `redirect_slashes` built the redirect `Location` from the request's `Host` header and
  query string. The portal now writes it itself: the base path plus the request path with the
  trailing `/` removed (or added), only when that path is plain segments.
- PDF export is unchanged: rendered without a `base_url` and with the refusing fetcher, so a base
  path adds nothing the fetcher is offered.
- Unchanged: the token check, the CSP and security headers, the listed-docs rule, the sanitiser,
  and path validation.

### Tests

- Every test that uses the `client` fixtures runs twice, without a base path and with
  `/api/docs-portal`.
- `tests/test_base_path.py`: the links on every page (equal to v0.2.6 without a base path, all
  prefixed with one), a crawl through the links behind a stripped prefix, the redirects, request
  headers that must change nothing, each refused value, `/docs` and `/redoc` against FastAPI's own
  pages, and PDF export with a base path (made, nothing fetched, the same WeasyPrint input).
- `tests/test_version.py` also checks the version in the `/healthz` examples in `docs/`.

## 0.2.6 — 2026-11-14

Fix for row 1 of the 2026-11-13 Low-findings triage, and a CI change.

### Changes that break existing setups

- **A URL for a file that is not in the project's tree now answers 404.** For example
  `/p/<project>/raw/src/NOTES.md`, `/p/<project>/raw/setup.py`, `/p/<project>/d/page.html` (`.html`
  is listed only under `docs/`), or a `README.md` inside `node_modules`, `dist`, `build` or a
  virtualenv. Every link the project page shows still opens, and the ZIP is unchanged.
- **A relative link inside a doc that points at an unlisted file leads to 404** instead of the
  file's text (a `.txt`, an image, Markdown outside the include patterns).
- **The path must match the listing's spelling exactly**, so on a case-insensitive filesystem
  `README.MD` no longer opens `README.md`.
- **Each doc request runs the same glob the project page runs** (including `**/README.md`), so a
  request for one doc in a very large project costs as much as loading that project's page.

### Security

- Triage row 1: the doc, raw and PDF routes serve only listed docs. `/p/{project}/d/…`, `/raw/…`
  and `/pdf/…` served any non-dot file under a project, not only the docs the project page lists.
  The requested path must now be one the listing yields for the project: a `.md` or `.html` file
  matching `INCLUDE_PATTERNS`, outside `EXCLUDE_DIRS`. Anything else is 404 `doc not found`.

### Tests

- `tests/test_listed_docs_only.py`: unlisted and listed files on each of the three routes, the
  listing itself, and a missing file.
- `test_pdf_export_makes_no_outbound_request` exports `docs/fetch-html.html` instead of
  `docs/fetch-txt.txt`, a file the portal never listed; it takes the same branch.

### CI

- The `ci` job and the CodeQL `gate` job run on the self-hosted runner when the repository
  variables `BP_RUNNER_LINUX_SUDO` and `BP_RUNNER_LINUX` are set, and GitHub-hosted when they are
  not. CodeQL `analyze` stays GitHub-hosted.

## 0.2.5 — 2026-11-10

Fixes from the 2026-11-10 org security review.

### Changes that break existing setups

- **`.html` docs are shown without their own styles and scripts.** The `<head>`, `<style>`,
  `style` attributes, scripts, frames, `svg`, `math` and form controls of a doc are removed before
  it is placed in the page or a PDF, so a doc that relied on them is unstyled and static. "View Raw"
  and the file itself still give the original.
- **Images hosted on another site no longer load in a page.** The page policy allows images only
  from the portal itself or as base64 `data:image/` (PNG, GIF, JPEG, WebP); a remote image in a
  doc shows as broken.
- **A portal page cannot be framed**, and runs no script at all (`/docs` and `/redoc` excepted,
  see below).

### Security

- Docs are sanitised before rendering (HTML view and PDF export). Markdown raw HTML, `attr_list`
  attributes and `.html` docs were placed in the page as-is, so a script or event handler in any doc
  under `DOCS_ROOT` ran in the portal's origin and could read every other doc. Doc markup is now
  re-serialised from an allowlist of formatting elements: `script`, `style`, frames, `object`,
  `svg`, `math`, form controls, event-handler and `style` attributes are removed, and links keep
  only relative, `http:`, `https:` and `mailto:` URLs (`javascript:` and `data:` links are removed).
- Every response carries `Content-Security-Policy`, `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY` and `Referrer-Policy: no-referrer`. Pages get `default-src 'none';
  style-src 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'none';
  frame-ancestors 'none'`. "View Raw" is served as `text/plain`, and raw and download responses
  carry a sandboxing policy.

### Known limitations

- The sanitiser is the portal's own allowlist serialiser (standard library only), not a
  browser-grade HTML parser; the script-free policy is sent as the second layer for that reason.
- The FastAPI pages `/docs` and `/redoc` get only the framing restriction, because they load their
  own script from a CDN. They show no doc content.
- Any token holder can still read every file under `DOCS_ROOT`; point it only at trees you trust.

### Tests

- `tests/test_doc_sanitising.py`: hostile Markdown and HTML docs, `attr_list` attributes, the URL
  rule, PDF export, and the headers on pages, raw, downloads and refusals.

### CI

- The CodeQL workflow first asks whether the repository is private. While it is (and the repository
  variable `CODEQL_ON_PRIVATE` is not `true`) the analysis is skipped instead of failing at the
  upload.

### Documentation

- ADMINISTRATOR ("Docs are rendered as untrusted content"), HOW-TO-USE and OVERVIEW describe the
  sanitiser and the headers.
- Repository links (SECURITY.md, INSTALL) point at the `BulletproofSoftwareAI` organization.

## 0.2.4 — 2026-11-04

### Tests

- `test_pdf_header_escapes_the_file_name`: the 0.2.3 header escaping had no test (reverting it left the
  suite green). A well-formed symlink `docs/nice.md` pointing at a file inside the root named
  `x"><h2 id=INJ>p.md` put that markup into the PDF header HTML when the escaping is reverted; the test
  now fails in that case.
- `test_pdf_fetch_opt_in_needs_the_exact_value_1`: only `DOCS_PORTAL_PDF_FETCH=1` enables fetching;
  `0`, `false`, `true`, `yes`, `TRUE`, `on`, ` 1`, `1 `, `01` and empty do not.

### Documentation

- README and ADMINISTRATOR: the refusing fetcher also drops inline `data:` images from PDFs (WeasyPrint
  passes `data:` URIs to the fetcher), not only external images and stylesheets.
- README: the test-suite description no longer says "one PDF export".

## 0.2.3 — 2026-11-04

### Security

- PDF export no longer fetches what a doc references. WeasyPrint's default fetcher followed every
  `http(s)://` and `file://` URL in the rendered HTML: a doc with `<img src="http://127.0.0.1:…">` made
  the portal request that URL (reproduced in `tests/test_pdf_fetch.py`: the old code fetched `/md-img`
  from a Markdown doc and `/txt-img` + `/txt-css` from an HTML one). PDF export now uses a fetcher that
  refuses every URL; external images and stylesheets are left out of PDFs. `DOCS_PORTAL_PDF_FETCH=1`
  restores the old behaviour (tested).
- The PDF header interpolated the file name, project and path into its HTML unescaped; they are
  HTML-escaped now.

## 0.2.2 — 2026-11-04

### Security

- A token header carrying a non-ASCII byte (for example `X-Docs-Token: \xe9…`) made
  `hmac.compare_digest` raise `TypeError` on two `str` values, so the request failed with a 500 and a
  server traceback instead of a 401. The token check now compares bytes: the header bytes as the client
  sent them against the bytes of `DOCS_PORTAL_TOKEN`. A non-ASCII token set by the operator now works
  when the client sends it UTF-8 encoded.
- The project index interpolated raw directory names into its HTML. A directory under `DOCS_ROOT` named
  with a quote or angle bracket injected markup into `/`. Names that `/p/<name>` refuses are no longer
  listed (they could not be opened anyway), and the listed names are HTML-escaped.

### Documentation

- INSTALL: without Cairo/Pango the app does not start (WeasyPrint is imported at startup); the claim that
  browsing still works and only `/pdf/` fails was wrong, and its troubleshooting row is removed.
- SBOM: the JSON has 34 components, not 65; the license table is recounted from it; the advisory links
  point at the NVD entries; the hand-edited `weasyprint` entry is disclosed.
- ADMINISTRATOR: the traversal guard is described as it is built (`_validate_segments` + `realpath`
  containment); "world-readable" now says "readable by anyone who holds the token"; a new note says docs
  are rendered as trusted content (their scripts run in the portal's origin). HOW-TO-USE says the same,
  and opens `http://127.0.0.1:8090` to match the header-extension scope.
- SECURITY: private vulnerability reporting is enabled when the repository is published.

## 0.2.1 — 2026-10-29

### Security

- `/healthz` is public, and it returned the absolute `DOCS_ROOT` path and a project count. It now returns
  only `{"status": "ok", "version": "<version>"}`. If a health check parsed `docs_root` or `projects`,
  change it to check `status` (or the HTTP 200) instead.

### Fixed

- CI now installs `requirements-dev.txt` and WeasyPrint's native libraries and runs the test suite as a
  blocking step. Before, the test dependencies were missing, pytest could not import the fixtures, and a
  `|| echo ::warning::` kept the job green.
- The auth tests now cover the PDF export route (`/p/<project>/pdf/<doc>`): 401 without the token,
  200 `application/pdf` with it.
- `docs/SBOM.md` said "five" direct packages; there are six.
- `media/system-overview.md` carries a banner that it describes 0.1 (no token gate, WeasyPrint 68.0, the
  old "zero high" scan result).

## 0.2.0 — 2026-10-29

### Security

- WeasyPrint `69.0` → `70.0`, which fixes CVE-2026-106443 (HIGH: arbitrary code execution via PostScript
  image processing, reachable through the PDF export route). Run
  `.venv/bin/pip install -r requirements.txt` to pick it up.

### Added

- A pytest suite (`tests/`) for the access guards: 503 while `DOCS_PORTAL_TOKEN` is unset, 401 for a missing
  or wrong token, 200 with the token, 400 for `..` traversal and for a symlink that leaves `DOCS_ROOT`, and
  ZIP export skipping such symlinks. Install with `requirements-dev.txt`; see the README.
- `app.py` declares `__version__`, which the app reports as its OpenAPI version.

### Fixed (documentation)

- `docs/HOW-TO-USE.md` and `docs/INSTALL.md` said a path outside `DOCS_ROOT` returns 404. It returns 400.
- The direct-dependency count and tables now list all six pinned packages (Starlette was missing).
- The README no longer repeats the 2026-07-24 scan's "0 critical / 0 high", which the WeasyPrint advisory
  made stale; `docs/scan/scan-report.md` carries a dated note.

## 0.1.0

Unversioned history before this changelog. The app reported FastAPI's default version, 0.1.0.
