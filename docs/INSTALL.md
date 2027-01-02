# Install Guide — bulletproof-docs-portal

`bulletproof-docs-portal` is a single-file [FastAPI](https://fastapi.tiangolo.com)
application. Installation is: install the native PDF libraries, create a virtualenv,
install six Python packages, and run [Uvicorn](https://uvicorn.dev/). No database and
no build step. To run it in a container instead, with only Docker on the host, see
"Run in Docker" in the [README](../README.md#run-in-docker).

The `compose.yaml` inside a release tag names the image of the release before it, because an image
digest exists only after the release. Every release after 0.2.12 therefore attaches
`bulletproof-docs-portal-docker-compose.yml`: the same file, set to exactly that release's
image. To install one release, check out its tag and put that file in place of `compose.yaml`.
Set `v` to the release, newer than 0.2.12. On macOS, write `shasum -a 256` for `sha256sum`:

```bash
v=X.Y.Z
base=https://github.com/BulletproofSoftwareAI/bulletproof-docs-portal/releases/download/v$v
curl -fsSLO "$base/bulletproof-docs-portal-docker-compose.yml"
curl -fsSLO "$base/SHA256SUMS"
sha256sum -c --ignore-missing SHA256SUMS &&
  mv bulletproof-docs-portal-docker-compose.yml compose.yaml &&
  docker compose up -d
```

---

## Requirements

| Requirement | Notes |
|-------------|-------|
| **Python 3.10+** | The code uses `from __future__ import annotations` and modern type syntax; 3.10 or newer is expected. CI runs on 3.12. |
| **Cairo, Pango, GDK-PixBuf, libffi** | Native libraries [WeasyPrint](https://weasyprint.org) needs for PDF rendering. |
| A directory of projects to serve | Anything under `DOCS_ROOT` (default `~/Code`). |

---

## 1. Install native dependencies (for PDF export)

WeasyPrint renders PDFs using Cairo and Pango, which are **not** Python packages — you must
install them at the OS level first.

**macOS (Homebrew):**

```bash
brew install cairo pango gdk-pixbuf libffi
```

**Debian / Ubuntu:**

```bash
sudo apt-get update
sudo apt-get install -y libcairo2 libpango-1.0-0 libpangoft2-1.0-0 libgdk-pixbuf-2.0-0
```

If these are missing, the app does not start: `app.py` imports WeasyPrint at startup, so
uvicorn exits with `cannot load library …` before serving any page. Install them first. For the definitive, per-platform list see the
[WeasyPrint installation docs](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html).

---

## 2. Get the code

```bash
git clone https://github.com/BulletproofSoftwareAI/bulletproof-docs-portal.git
cd bulletproof-docs-portal
```

---

## 3. Create a virtualenv and install Python dependencies

```bash
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

This installs the six direct dependencies (and their transitive tree):

| Package | Version | Role |
|---------|---------|------|
| `fastapi` | 0.166.0 | Web framework / routing |
| `starlette` | 1.11.0 | ASGI toolkit under FastAPI, pinned directly |
| `uvicorn[standard]` | 0.58.0 | ASGI server that runs the app |
| `markdown` | 3.11.4 | Markdown → HTML rendering |
| `pygments` | 2.21.0 | Syntax highlighting for fenced code blocks |
| `weasyprint` | 70.0 | HTML → PDF conversion |

> WeasyPrint is pinned to **70.0** or newer: versions below 70.0 are affected by CVE-2026-106443
> (HIGH, arbitrary code execution via PostScript image processing), and versions below 68.0 also by
> [CVE-2025-68616](https://nvd.nist.gov/vuln/detail/CVE-2025-68616) (an SSRF protection bypass). See the
> [Scan Report](scan/scan-report.md) for details.

---

## 4. Run it

```bash
export DOCS_PORTAL_TOKEN="$(openssl rand -hex 24)"   # keep this value; clients send it
.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8094
```

By default the portal serves projects under `~/Code`. Every route except `/healthz` and `/health` requires
the token, sent as `Authorization: Bearer <token>` or `X-Docs-Token: <token>`. Without
`DOCS_PORTAL_TOKEN` set the portal fails closed (HTTP 503). A browser does not send the
header on its own: add it with a request-header extension scoped to `127.0.0.1:8094`, or
use `curl` as in [How to use](HOW-TO-USE.md).

To serve a different directory, set `DOCS_ROOT`:

```bash
DOCS_ROOT=/path/to/projects .venv/bin/uvicorn app:app --host 127.0.0.1 --port 8094
```

---

## 5. Verify the install

```bash
# Liveness probe — public, returns status and version only
curl -s http://127.0.0.1:8094/healthz
# → {"status":"ok","version":"0.2.12"}

# The index page should return HTTP 200 with the token, 401 without it
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $DOCS_PORTAL_TOKEN" http://127.0.0.1:8094/
# → 200
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8094/
# → 401
```

If the index (with the token) lists no projects, either `DOCS_ROOT` points at a directory with
no matching docs, or its subdirectories contain no `.md`/`.html` files matching the include
patterns (see [OVERVIEW.md](OVERVIEW.md)).

To confirm PDF export works end to end, browse to any doc in the UI and click
**Download PDF**, or:

```bash
curl -s -o out.pdf -H "Authorization: Bearer $DOCS_PORTAL_TOKEN" "http://127.0.0.1:8094/p/<project>/pdf/README.md"
file out.pdf   # → PDF document, version 1.x
```

---

## Troubleshooting

| Symptom | Likely cause / fix |
|---------|--------------------|
| `cannot load library 'libgobject-2.0-0'` or similar on startup | Native WeasyPrint deps missing — re-run step 1. |
| Index shows "No projects with documentation found" | `DOCS_ROOT` is wrong, or projects contain no matching docs. Check the `DOCS_ROOT` value in the server's environment. |
| Every page returns 503 `DOCS_PORTAL_TOKEN is not set` | Set `DOCS_PORTAL_TOKEN` in the server's environment and restart (step 4). |
| Every page returns 401 `Unauthorized` | The request did not carry the token, or carried a different one. Send `Authorization: Bearer <token>` or `X-Docs-Token: <token>`. |
| `address already in use` | Another process holds the port — pick a different `--port`. |
| A doc returns 400 | The path is outside `DOCS_ROOT` (`..`, or a symlink that leaves the root): the traversal guard refuses it. |
| A doc returns 404 | The project or the file does not exist. |

---

Apache-2.0 © 2026 bulletproofsoftware-ai. See [LICENSE](../LICENSE) and [NOTICE](../NOTICE).
