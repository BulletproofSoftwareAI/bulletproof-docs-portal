# Administrator Guide — bulletproof-docs-portal

This guide covers running `bulletproof-docs-portal` beyond a single local session:
configuration, process management, hardening, and operations. The app is deliberately
tiny — one FastAPI file, no database, no writes — so "administration" is mostly about
**where you point it** and **who can reach it**.

---

## Configuration surface

| Variable | Default | Effect |
|----------|---------|--------|
| `DOCS_ROOT` | `~/Code` | Absolute directory whose immediate subdirectories are the "projects". Resolved once at startup. |
| `DOCS_PORTAL_TOKEN` | unset | Shared secret every request except `/healthz` and `/health` must present (`Authorization: Bearer <token>` or `X-Docs-Token`), compared in constant time. Unset, the portal answers 503 to everything but `/healthz` and `/health`. |
| `BROWSER_SIGNIN` | `1` | `0` switches the [sign-in with a browser](#sign-in-with-a-browser) off. |
| `DOCS_PORTAL_PDF_FETCH` | unset | Only the exact value `1` lets PDF export fetch the `http(s)://` and `file://` URLs a doc references (WeasyPrint's default fetcher). Unset, PDF export refuses every external reference, so a doc's remote images, and its inline `data:` images, are left out of its PDF. |
| `DOCS_BASE_PATH` | unset | Path prefix in front of every URL the portal writes (page links, the trailing-slash redirect's `Location`, the openapi.json URL on `/docs` and `/redoc`), for a reverse proxy that serves the portal under it and strips it, e.g. Caddy `handle_path /api/docs-portal/*` with `DOCS_BASE_PATH=/api/docs-portal`. Read once at startup, never from a request header. Empty, or `/` plus segments matching `^[A-Za-z0-9][A-Za-z0-9._-]*$`, no trailing `/`, at most 200 characters; any other value stops the start ([SECURITY.md](../SECURITY.md#the-base-path-rule)). |

Everything else — the include glob patterns (`INCLUDE_PATTERNS`), the excluded directory
set (`EXCLUDE_DIRS`), the on-screen and print CSS — is defined in `app.py`. There is no
config file. To change discovery behavior you edit the source.

---

## Sign-in with a browser

Open `http://127.0.0.1:8094/` and the service shows a form. Enter the value of `DOCS_PORTAL_TOKEN`. The browser then
holds a session cookie, and a **Sign out** button appears on the page. Scripts keep sending the
token in a header; nothing changes for them.

What holds for a session:

- It opens what its token opens, for 12 hours at most. It ends at sign-out, when the token
  changes and when the service restarts (sessions are kept in memory; run one worker process).
  At most 200 sessions exist; the oldest goes first.
- The cookie `bp_docs_portal_session` is `HttpOnly` and `SameSite=Lax`, and `Secure` when the page is served over
  HTTPS. It holds a random value, not the token.
- A `POST`, `PUT`, `PATCH` or `DELETE` with the cookie needs proof that a page of this service sent
  it (`Sec-Fetch-Site: same-origin`, or an `Origin` equal to `Host`). Otherwise the answer is 403.
- Five wrong tokens from one address within five minutes: the form answers 429 until the time is
  up, also for the right token.
- With `DOCS_BASE_PATH` set, the form, the redirects and the cookie's path carry that prefix.
- Pages for a session allow one form target, the portal itself (`form-action 'self'`), and send
  `Referrer-Policy: same-origin`. Pages fetched with a header keep the headers described below.

`BROWSER_SIGNIN=0` switches the form and the cookie off. They are also off inside the
bulletproofsoftware suite (it sets `BP_SERVICE`), which has its own sign-in.

What this does not cover:

- There is one shared token, so there are no personal accounts and no record of who signed in.
- Over plain HTTP the token and the cookie can be read on the network. Use HTTPS for anything but
  loopback. A proxy should pass `Host` on unchanged and set `X-Forwarded-Proto`.
- Wrong tokens in a **header** are not limited. Use a long random token.
- Behind a proxy, and usually in Docker, all people arrive from one address, so they share the limit
  on wrong tokens.
- The limit uses the address that uvicorn reports. Where uvicorn trusts `X-Forwarded-For` (by default
  from loopback; see `--forwarded-allow-ips`), a sender there can name a new address for each try and
  so avoid the limit. It remembers 1024 addresses; then the oldest goes.
- A browser sends cookies to every port of a host name. Another service on the same host name
  can receive this cookie.
- The API pages `/docs` and `/redoc` load a script from a public CDN without an integrity check. Opened
  while you are signed in, that script can read what you can read.

---

## Running as a managed process

Run it under any ASGI-capable supervisor. Uvicorn is the reference server.

**systemd (Linux):**

```ini
# /etc/systemd/system/docs-portal.service
[Unit]
Description=bulletproof-docs-portal
After=network.target

[Service]
Type=simple
User=docs
WorkingDirectory=/opt/bulletproof-docs-portal
Environment=DOCS_ROOT=/srv/projects
# One line, DOCS_PORTAL_TOKEN=<secret>; file mode 0600, owned by root.
EnvironmentFile=/etc/docs-portal/token
ExecStart=/opt/bulletproof-docs-portal/.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8094
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now docs-portal
curl -s http://127.0.0.1:8094/healthz
```

**launchd (macOS):** wrap the same `uvicorn` invocation in a user LaunchAgent plist with
`KeepAlive` set.

With browser sign-in, run **one** worker, which is the default. Each process keeps its own sign-ins
in memory, so with several workers or replicas a signed-in browser is asked for the token again
whenever another process answers. If only clients that send the token in a header use the portal,
set `BROWSER_SIGNIN=0` and run several workers (`--workers N`) for more concurrent readers; they
need no coordination.

---

## Hardening — read before exposing it

The app's only access control is one shared token (`DOCS_PORTAL_TOKEN`); it has **no
per-user authorization**. Wrong tokens are limited only in the sign-in form (429 after five from
one address within five minutes); requests with a token in a header have **no rate limiting**. Its
threat model is "a trusted local user browsing their own docs." Treat these as required controls before it
is reachable by anyone else:

1. **Keep the bind address local.** The README and all examples use `--host 127.0.0.1`.
   Do not bind `0.0.0.0` on an untrusted network.
2. **Front it with a reverse proxy that adds auth.** If remote access is needed, put nginx
   / Caddy / an identity-aware proxy in front and enforce authentication there. The app
   itself only checks the shared token, which identifies no one.
3. **Constrain `DOCS_ROOT` to exactly what should be shared.** Every `.md`/`.html` under
   the root that matches the include patterns is readable by anyone who reaches the
   port and holds the token. Point it at a curated docs tree, not your entire home directory, if the audience
   is broader than yourself. Note the default is `~/Code`.
4. **Run as an unprivileged user** with read-only access to `DOCS_ROOT`. The app never
   writes, so it needs no write permission anywhere.
5. **Path traversal is already handled** in code: the project name and the doc path are
   first checked against a safe-segment pattern (`_validate_segments`), then resolved with
   `os.path.realpath` and rejected unless they stay strictly under `DOCS_ROOT` (`_contained`,
   used by `_safe_project_dir` and `_safe_path`). This blocks `../` escapes; it
   does **not** implement per-doc access control.

### PDF export and SSRF

WeasyPrint's default fetcher follows every `http(s)://` and `file://` reference in the HTML it
renders, so a doc could make the portal request internal URLs or pull local files into a PDF. Since
0.2.3, PDF export uses a fetcher that **refuses every URL** (`_NoFetchURLFetcher` in `app.py`):
external images and stylesheets are simply left out of the PDF, and so are inline `data:` images
(WeasyPrint passes `data:` URIs to the fetcher too). Set `DOCS_PORTAL_PDF_FETCH=1` to get
WeasyPrint's default fetcher back; then PDF generation dereferences a doc's `img`/`link` URLs, so do
that only for docs you trust, or run the process without outbound network access.
**`weasyprint` is pinned to 70.0+**, which includes the fix for
[CVE-2025-68616](https://nvd.nist.gov/vuln/detail/CVE-2025-68616) (SSRF protection bypass via HTTP
redirect) and for CVE-2026-106443 (arbitrary code execution via PostScript image processing). Keep the
pin at 70.0 or newer.

### Docs are rendered as untrusted content

A doc is sanitised before it is placed in a page or a PDF. Raw HTML in a Markdown file, attributes
set with Markdown's `{: ... }` syntax, and every `.html` file are parsed and written back from an
allowlist of formatting elements (headings, lists, tables, links, images, code, `details`):

- `script`, `style`, `iframe`, `object`, `svg`, `math`, form controls and the whole `<head>` of an
  `.html` doc are removed, with their content.
- Event-handler attributes (`onerror`, `onclick`, ...) and `style` attributes are removed.
- Links keep only relative, `http:`, `https:` and `mailto:` URLs; `javascript:` and `data:` links
  are removed. Images keep relative, `http(s):` and base64 `data:image/` (PNG, GIF, JPEG, WebP).

Every response also carries `X-Content-Type-Options: nosniff`, `X-Frame-Options`,
`Referrer-Policy: no-referrer` and a `Content-Security-Policy`. Pages get
`default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; base-uri 'none';
form-action 'none'; frame-ancestors 'self'`, so a browser runs no script at all on a portal page
and loads no image from another host (a remote image in a doc shows as broken). "View Raw" is
served as `text/plain` under a sandboxing policy (`default-src 'none'; frame-ancestors 'self';
sandbox`), so the browser shows the source and never renders it. The FastAPI pages `/docs` and
`/redoc` keep only the framing restriction, `frame-ancestors 'none'`, because they load their own
script from a CDN; they show no doc content.

Framing: pages and "View Raw" may be shown in a frame on the portal's own origin and on no other
(`frame-ancestors 'self'`, `X-Frame-Options: SAMEORIGIN`), so a dashboard served from the same
origin can show them inside its own page. Everything else may not be framed at all
(`frame-ancestors 'none'`, `X-Frame-Options: DENY`): PDF and ZIP downloads, every JSON answer
(errors, the token refusals, `/healthz`) and the API pages. "The same origin" is the origin the
browser sees, so behind a reverse proxy it is the proxy's origin: any page served there can frame
the portal. A page has no script, and its only form is the sign-out button of a browser session, so a
framing page gains nothing from it. The sign-in form may not be framed.

Consequence for authors: an `.html` doc that relied on its own `<style>` or script is shown
unstyled and static. Use "View Raw" or the file itself for the original.

The sanitiser is the portal's own allowlist serialiser (standard library only), not a browser-grade
HTML parser, which is why the script-free policy is sent as well. Pointing `DOCS_ROOT` only at
trees you trust is still the first control: any token holder can read every file under it.

---

## Operations

### Health checks

```bash
curl -s http://127.0.0.1:8094/healthz
# {"status":"ok","version":"0.3.0"}
```

Use this as your liveness probe. A non-200 or a connection error means the
process is down. For readiness, `GET /health` (public, health/v1) also answers 503 when
`DOCS_ROOT` is missing or unreadable or `DOCS_PORTAL_TOKEN` is unset; see
[HOW-TO-USE.md](HOW-TO-USE.md#get-health--healthv1). `/healthz` is public, so it does not report `DOCS_ROOT` or a project count;
an index (fetched with the token) that lists no projects usually means `DOCS_ROOT` is
misconfigured or empty.

### Logs

Uvicorn logs to stdout/stderr — capture them via your supervisor (`journalctl -u
docs-portal` under systemd). There is no application log file.

### Resource profile

- **CPU/RAM:** negligible at idle. PDF rendering is the only meaningful cost — WeasyPrint
  parses HTML and lays out pages per request. Large docs or bursts of PDF requests are the
  scaling concern; if you see contention, put a small queue in front, or add workers with
  `BROWSER_SIGNIN=0` (browser sign-in needs one worker).
- **Disk:** none written by the app. Doc size is bounded by whatever is under `DOCS_ROOT`.
- **State:** only the browser sign-ins, in memory. A restart ends them; nothing else is lost, and
  discovery re-runs on each request.

### Upgrades

```bash
git pull
.venv/bin/pip install -r requirements.txt   # re-installs pinned versions
sudo systemctl restart docs-portal
```

Review [requirements.txt](../requirements.txt) and the [SBOM](SBOM.md) after any dependency
bump, and re-run a scan (see [scan/scan-report.md](scan/scan-report.md)) if you change deps.

---

## Backup / disaster recovery

There is nothing to back up inside the app — it stores nothing on disk. Your source of truth is the
`DOCS_ROOT` tree (back that up with your normal file backups) and this repository. Recovery
is: reinstall (see [INSTALL.md](INSTALL.md)) and re-point `DOCS_ROOT`.

---

Apache-2.0 © 2026 bulletproofsoftware-ai. See [LICENSE](../LICENSE) and [NOTICE](../NOTICE).
