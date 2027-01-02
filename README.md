# bulletproof-docs-portal

Minimal local web app to browse and PDF-export project documentation
across all projects under a configurable root directory (`DOCS_ROOT`).

![bulletproof-docs-portal — overview](docs/media/infographic.png)

## What it does

- Walks the directory set by `DOCS_ROOT` and lists every project that has docs
- For each project, shows a tree of all `.md` and `.html` files
- Click a doc → renders as HTML in your browser
- "Download PDF" button on every page
- "Download all as ZIP" per project
- One shared token (`DOCS_PORTAL_TOKEN`) guards every page except `/healthz` and `/health`. No database,
  no compliance service. One process.

## Run

```bash
cd bulletproof-docs-portal
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export DOCS_PORTAL_TOKEN="$(openssl rand -hex 24)"   # keep this value; clients send it
.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8094
```

Every route except `/healthz` and `/health` requires the token, sent as `Authorization: Bearer <token>` or
`X-Docs-Token: <token>`. Without `DOCS_PORTAL_TOKEN` set the portal fails closed (HTTP 503);
a missing or wrong token gets HTTP 401.

```bash
curl -s -H "Authorization: Bearer $DOCS_PORTAL_TOKEN" http://127.0.0.1:8094/
```

In a browser, open <http://127.0.0.1:8094> and enter the token in the form
([rules and limits](docs/ADMINISTRATOR.md#sign-in-with-a-browser)). `BROWSER_SIGNIN=0` switches the form off.

The portal listens on port 8094, the port the suite runs it on (it used 8090 before, which
is markdown-for-agents' port). The [shared port table](https://github.com/BulletproofSoftwareAI/bulletproof-marketplace/blob/main/PORTS.md)
lists which repository owns which port.

### Run in Docker

No Python, Cairo or Pango on the host: `compose.yaml` pulls the release image, built from the
`Dockerfile` (with the native PDF libraries) and pinned by digest, and publishes the portal on
`127.0.0.1:8094`.

```bash
cd bulletproof-docs-portal
echo "DOCS_PORTAL_TOKEN=$(openssl rand -hex 24)" > .env   # keep this value; clients send it
docker compose up -d   # pulls the published image (pinned by digest in compose.yaml)
curl -s http://127.0.0.1:8094/healthz                     # {"status":"ok","version":"0.2.12"}
```

This `compose.yaml` still starts the previous release, 0.2.12, which has no sign-in form: send the token
in a header. To start the current release, see
[Use the image of this release](docs/INSTALL.md#use-the-image-of-this-release).

`DOCS_HOST_ROOT=/path/to/projects` (in `.env` or the environment) chooses the host directory
mounted read-only as the projects root; the default is the folder this checkout sits in.
`DOCS_PORTAL_PORT` moves the host port. `docker compose down` stops it.

### With the conductor

[conductor-dev](https://github.com/BulletproofSoftwareAI/bulletproof-conductor-dev) writes its
documents into the project it runs in, under `docs/` (for example
`docs/COMPLIANCE-OVERVIEW.md`). Point the portal at the folder your projects sit in, with
`DOCS_HOST_ROOT` in `.env` for Docker or `DOCS_ROOT` without it, and the portal lists each
project and its documents as soon as they are written. Nothing is copied: leave conductor-dev's
`CONDUCTOR_DOC_SYNC_HOOK` unset. For example, with your projects in `~/projects`:

```bash
echo "DOCS_HOST_ROOT=$HOME/projects" >> .env
docker compose up -d
```

Then open `http://127.0.0.1:8094/p/<project>` with the token (see above): the conductor's
documents are listed there.

## Configure

```bash
DOCS_ROOT=/path/to/projects .venv/bin/uvicorn app:app --host 127.0.0.1 --port 8094
```

| Variable | Default | Effect |
|----------|---------|--------|
| `DOCS_ROOT` | `~/Code` | Directory whose immediate subdirectories are the projects. |
| `DOCS_PORTAL_TOKEN` | unset (portal refuses requests) | Shared secret every request except `/healthz` and `/health` must present. |
| `DOCS_PORTAL_PDF_FETCH` | unset (no fetching) | `1` lets PDF export fetch the URLs a doc references; unset, external images and stylesheets, and inline `data:` images, are left out of PDFs. |
| `DOCS_BASE_PATH` | unset (links start at `/`) | Path prefix put in front of every link and redirect the portal writes, for a reverse proxy that serves it under that prefix and strips the prefix before the app (for example `/api/docs-portal`). The app still serves `/`, `/p/...` and `/healthz` at its own root. |

`DOCS_BASE_PATH` is read once at start, from the environment only: no request header
(`X-Forwarded-Prefix` or any other `X-Forwarded-*`, `Forwarded`, `Host`) changes it. It must be
empty, or start with `/`, not end with `/`, be at most 200 characters, and each `/`-separated
segment must match `^[A-Za-z0-9][A-Za-z0-9._-]*$`: no `.` or `..` segment, no empty segment (`//`),
no `\`, `%`, `?`, `#`, scheme, host, whitespace or control character. Any other value stops the
start with an error naming the rule. uvicorn's `--root-path` is not supported together with it (or instead of it): use
`DOCS_BASE_PATH`.

## Native deps for PDF export

WeasyPrint needs Cairo + Pango. On macOS:

```bash
brew install cairo pango gdk-pixbuf libffi
```

On Debian/Ubuntu:

```bash
sudo apt-get install libcairo2 libpango-1.0-0 libpangoft2-1.0-0 libgdk-pixbuf-2.0-0
```

## Tests

The suite covers the access guards (503 without `DOCS_PORTAL_TOKEN`, 401 for a missing or wrong token,
200 with it, 400 for `..` traversal and for a symlink that leaves `DOCS_ROOT`) and PDF export (output, no outbound fetch, the exact `1` opt-in, header escaping), so it
needs the native libraries above. It builds its own throwaway `DOCS_ROOT` and token, and runs the
tests twice: without `DOCS_BASE_PATH` and with `/api/docs-portal`.

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

## Place in the Bulletproof suite

The docs portal is a component of
[bulletproofsoftware](https://github.com/BulletproofSoftwareAI/bulletproofsoftware), which
runs the Bulletproof tools as one Docker Compose stack. What its release
[v1.1.0](https://github.com/BulletproofSoftwareAI/bulletproofsoftware/releases/tag/v1.1.0)
records:

- `components.lock` pins this repository at tag `v0.2.10`
  (`93858ba5c27344b68b823e56e65a3549fbdcc0f2`), for the `python-services` image; `v0.2.11`
  and later are not in that image. Since `v0.2.9` a page on the same origin can frame the
  portal's pages ([Changelog](CHANGELOG.md)).
- In the stack the portal runs in its own `docs-portal` container with `DOCS_ROOT=/work`, the
  stack's work volume mounted read-only, and PDF fetching forced off (its launcher removes
  `DOCS_PORTAL_PDF_FETCH` before the app starts). Its token is
  read from a secret file. The stack's front door serves it under `/docs/`, with
  `DOCS_BASE_PATH=/docs`, stripping the prefix. It passes on only `GET` and `HEAD` of `/`,
  `/healthz` and `/p/*` (not the portal's own `/docs`, `/redoc` or `/openapi.json`), removes
  any token the browser sends, asks for the admin's session, and then adds the token itself.
- The portal's pages are shown inside the stack's own Documentation page, in the home app's
  frame (the suite's `docs/dashboard.md`, "Full views inside the frame").

## Documentation

- [Overview](docs/OVERVIEW.md) — what it is and how it works
- [Install](docs/INSTALL.md) · [How to use](docs/HOW-TO-USE.md) · [Administrator guide](docs/ADMINISTRATOR.md)
- [SBOM](docs/SBOM.md) · [Security scan report](docs/scan/scan-report.md) (Code Hardener, 2026-07-24; it
  predates CVE-2026-106443). As of 2026-10-29, `trivy fs --scanners vuln --severity HIGH,CRITICAL .`
  reports 0 HIGH/CRITICAL in `requirements.txt` (WeasyPrint 70.0 fixes CVE-2026-106443).
- [Changelog](CHANGELOG.md)

## Media

An overview set lives in [`media/`](media/): a briefing document
([`media/system-overview.md`](media/system-overview.md)), an explainer video
([`media/system-overview.mp4`](media/system-overview.mp4)), and a slide deck
([`media/bulletproof-docs-portal-deck.pdf`](media/bulletproof-docs-portal-deck.pdf)).
The overview infographic is
[`docs/media/infographic.png`](docs/media/infographic.png). The briefing describes 0.3.0,
the infographic and deck describe 0.2.12, the video still describes 0.2.9. `docs/` describes the current release.

## License

Apache-2.0 — see [LICENSE](LICENSE) and [NOTICE](NOTICE).
