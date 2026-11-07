# Changelog

All notable changes to bulletproof-docs-portal. Versions follow [Semantic Versioning](https://semver.org);
`__version__` in `app.py` is the version source.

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
