# Briefing Document: bulletproof-docs-portal 0.2.11

This document describes bulletproof-docs-portal 0.2.11, released 2026-12-11, public at github.com/BulletproofSoftwareAI/bulletproof-docs-portal, open for anyone to install.

## What it is

A small local web app that shows the documents of all your projects in one place. You name one folder; each subfolder is a project. The portal lists the projects that have documents, shows each document as a page, and exports it as PDF. All documents of a project can be downloaded as a ZIP file.

It only reads. There is no database and no cache: it reads the files at every request, so a new document appears at once. It is one Python process, built with FastAPI.

## What it finds

- `.md` files at the top of a project
- `.md` and `.html` files anywhere under `docs/`, and `.md` files under `docs-site/`
- `README.md` in any folder of the project

It leaves out `.git`, `node_modules`, `dist`, `build` and Python environment and cache folders.

## How it stays safe

- One shared token guards every page except the health check `/healthz`. Without a token set, the portal answers 503; a missing or wrong token gets 401.
- Paths with `..` and links that lead out of the folder are refused. Only listed documents are served.
- Scripts, styles, frames and form fields are removed from documents before they are shown.
- PDF export fetches nothing from the network. `DOCS_PORTAL_PDF_FETCH=1` allows it.

## With conductor-dev and the suite

conductor-dev writes its documents into `docs/` of the project it runs in. Point the portal at your projects folder and they appear, without a copy step.

In the Bulletproof suite the portal runs already. Its pages are shown on the Documentation page. The suite adds the token itself, after it has checked the admin's session.

## What is new in 0.2.11

- Updated: FastAPI, Starlette, Uvicorn, Markdown and Pygments.
- Release images are built, scanned and signed by a shared release workflow.
- The README explains the use with conductor-dev.
- What the app shows has not changed.

## Install

Clone the repository and set the token as the [README](../README.md#run-in-docker) shows. Then:

```
docker compose up -d
curl -s http://127.0.0.1:8094/healthz
```

By default the portal shows the projects next to its own folder, mounted read-only. `DOCS_HOST_ROOT` chooses another folder. It also runs without Docker; PDF export then needs Cairo and Pango on the computer.

## Known limits

- A browser does not send the token by itself. Use a header extension, a proxy that adds it, or the suite.
- One token for everyone; there are no accounts.
- No search and no editing.
