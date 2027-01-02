# Briefing Document: bulletproof-docs-portal 0.3.0

This document describes bulletproof-docs-portal 0.3.0, released 2027-01-01, public at github.com/BulletproofSoftwareAI/bulletproof-docs-portal, open for anyone to install.

## What it is

A small local web app that shows the documents of all your projects in one place. You name one folder; each subfolder is a project. The portal lists the projects that have documents, shows each document as a page, and exports it as PDF. All documents of a project can be downloaded as a ZIP file.

It only reads. There is no database and no cache: it reads the files at every request, so a new document appears at once. It is one Python process, built with FastAPI.

## What it finds

- `.md` files at the top of a project
- `.md` and `.html` files anywhere under `docs/`, and `.md` files under `docs-site/`
- `README.md` in any folder of the project

It leaves out `.git`, `node_modules`, `dist`, `build` and Python environment and cache folders.

## How it stays safe

- One shared token guards every page except the sign-in form and the two health checks, `/healthz` and `/health`. Without a token set, the portal answers 503; a missing or wrong token gets 401.
- In a browser you enter the token in a form and stay signed in for up to 12 hours. This needs one worker process.
- Paths with `..` and links that lead out of the folder are refused. Only listed documents are served.
- Scripts, styles, frames and form fields are removed from documents before they are shown.
- PDF export fetches nothing from the network. `DOCS_PORTAL_PDF_FETCH=1` allows it.

## With conductor-dev and the suite

conductor-dev writes its documents into `docs/` of the project it runs in. Point the portal at your projects folder and they appear, without a copy step.

In the Bulletproof suite the portal runs already. Its pages are shown on the Documentation page. The suite adds the token itself, after it has checked the admin's session.

## What is new in 0.3.0

- **Sign-in form.** A browser no longer needs something that adds the token as a header. `BROWSER_SIGNIN=0` switches the form off.
- Updated: Uvicorn and Starlette.

## What came with 0.2.12

- **Dark theme.** The pages follow the light or dark setting of the system. Print and PDF stay light. It needs no script.
- **`GET /health`** answers in the suite's common format, `health/v1`, beside `/healthz`. It needs no token. It says `down`, with HTTP 503, when the documents folder is missing or cannot be read, or when no token is set.

## Install

Clone the repository and set the token as the [README](../README.md#run-in-docker) shows. Then:

```
docker compose up -d
curl -s http://127.0.0.1:8094/healthz
```

The `compose.yaml` in the repository starts the release before, 0.2.12, which has no sign-in form. To start 0.3.0, see [Use the image of this release](../docs/INSTALL.md#use-the-image-of-this-release).

By default the portal shows the projects next to its own folder, mounted read-only. `DOCS_HOST_ROOT` chooses another folder. It also runs without Docker; PDF export then needs Cairo and Pango on the computer.

## Known limits

- One token for everyone; there are no accounts.
- No search and no editing.
