# bulletproof-docs-portal, standalone image. Used by compose.yaml; the suite
# (bulletproofsoftware) builds its own image and does not use this file.
#
# Pinned by digest: the python:3.12-slim build of 2026-10-28 (Python 3.12.16, Debian 13),
# the same base bulletproof-process-knowledge-mcp pins.
FROM python:3.12-slim@sha256:aa943ce411423c7582288f18707ff66eddcbaeb510502d747a72aeb34f30d159

# WeasyPrint (PDF export) needs Pango from the OS; the CI job installs the same libraries.
# A font package so PDFs have a face to render with. OS packages are upgraded at build
# time so fixed Debian CVEs are picked up on every rebuild.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
         libcairo2 libpango-1.0-0 libpangoft2-1.0-0 libgdk-pixbuf-2.0-0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py /app/app.py

RUN useradd --create-home --uid 10001 appuser
USER appuser

ENV PYTHONUNBUFFERED=1 \
    DOCS_ROOT=/docs
EXPOSE 8094

HEALTHCHECK --interval=10s --timeout=3s --retries=6 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8094/healthz', timeout=2).status == 200 else 1)"]

# 0.0.0.0 inside the container only; compose.yaml publishes it on 127.0.0.1.
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8094"]
