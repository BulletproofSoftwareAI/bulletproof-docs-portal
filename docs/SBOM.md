# Software Bill of Materials — bulletproof-docs-portal

This document summarizes the dependency inventory for `bulletproof-docs-portal`. The
machine-readable SBOM is committed alongside it in **CycloneDX 1.x** format:

- [`bulletproof-docs-portal.cyclonedx.json`](bulletproof-docs-portal.cyclonedx.json)

It was generated from a clean virtualenv install of [`requirements.txt`](../requirements.txt)
using `cyclonedx-py` 7.3.1, so it captures the full runtime dependency tree — not just the
six direct packages. In 0.2.0 the `weasyprint` entry was edited by hand from 69.0 to 70.0
(version, purl, hash) rather than regenerated; run the command under "Regenerating the SBOM"
to get pure generator output.

---

## Direct dependencies

These are the packages the application declares in `requirements.txt`:

| Package | Version | License | Role |
|---------|---------|---------|------|
| [fastapi](https://pypi.org/project/fastapi/) | 0.140.7 | MIT | Web framework, routing, responses |
| [starlette](https://pypi.org/project/starlette/) | 1.3.1 | BSD-3-Clause | ASGI toolkit under FastAPI, pinned directly |
| [uvicorn[standard]](https://pypi.org/project/uvicorn/) | 0.32.0 | BSD-3-Clause | ASGI server |
| [markdown](https://pypi.org/project/Markdown/) | 3.8.1 | BSD | Markdown → HTML rendering |
| [pygments](https://pypi.org/project/Pygments/) | 2.20.0 | BSD-2-Clause | Code syntax highlighting |
| [weasyprint](https://pypi.org/project/weasyprint/) | 70.0 | BSD | HTML → PDF conversion |

> **Security-relevant pins.** `weasyprint` is held at **70.0+** (fixes CVE-2026-106443, arbitrary code
> execution via PostScript image processing, and [CVE-2025-68616](https://nvd.nist.gov/vuln/detail/CVE-2025-68616), SSRF
> protection bypass) and `markdown`
> at **3.8.1+** (fixes [CVE-2025-69534](https://nvd.nist.gov/vuln/detail/CVE-2025-69534), an uncaught
> parser exception). See the [Scan Report](scan/scan-report.md).

---

## Transitive inventory

The full graph resolves to **34 components** (direct + transitive). The
[CycloneDX JSON](bulletproof-docs-portal.cyclonedx.json) is the authoritative list; the
notable transitive libraries include:

| Component | Provides | Pulled in by |
|-----------|----------|--------------|
| `starlette` | ASGI toolkit underlying FastAPI | fastapi |
| `pydantic`, `pydantic-core` | Request/response data modeling | fastapi |
| `anyio`, `sniffio` | Async I/O abstraction | starlette / fastapi |
| `httptools`, `websockets`, `uvloop`, `watchfiles`, `python-dotenv` | Uvicorn "standard" extras | uvicorn[standard] |
| `pydyf`, `tinycss2`, `cssselect2`, `pyphen`, `Pillow`, `fonttools`, `tinyhtml5` | PDF rasterization / CSS / fonts / images | weasyprint |
| `cffi`, `pycparser` | Native binding layer (Cairo/Pango via CFFI) | weasyprint |

---

## License distribution

Across all 34 components (licenses as declared by upstream package metadata, counted from the
CycloneDX JSON):

| License | Components |
|---------|-----------|
| MIT | 14 |
| BSD-3-Clause | 8 |
| BSD (OSI classifier, variant unspecified) | 5 |
| BSD-2-Clause | 1 |
| MIT-0 | 1 |
| MIT-CMU | 1 |
| PSF-2.0 | 1 |
| Apache-2.0 | 1 |
| MIT / Apache-2.0 (dual) | 1 |
| GPL-2.0-or-later / LGPL-2.0+ / MPL-1.1 (multi-licensed) | 1 |

All are permissive or weak-copyleft licenses compatible with distributing this Apache-2.0
project. The single component with a `GPL-2.0-or-later` option (`Pyphen`) is **multi-licensed**
and also offered under LGPL-2.0+ and MPL-1.1, which are compatible; no dependency imposes a
strong-copyleft obligation on the portal itself. The seven "license unknown" low findings in
the scan reflect components whose upstream metadata does not machine-declare a SPDX id (the
license is stated in their project text); they are cataloged, not license-free.

---

## Base images and runtime

The app runs on a host Python 3.10+ interpreter (CI uses 3.12) plus the system-level native
libraries WeasyPrint requires (Cairo, Pango, GDK-PixBuf, libffi), which are installed via the
OS package manager rather than pip. Those native libraries are outside the Python SBOM; see
[INSTALL.md](INSTALL.md) for the platform packages.

The optional standalone image ([`Dockerfile`](../Dockerfile); [`compose.yaml`](../compose.yaml)
pulls the release image built from it, pinned by digest) is built from `python:3.12-slim` (Python 3.12, Debian 13),
pinned by digest. At build time it upgrades the Debian packages, installs `libcairo2`,
`libpango-1.0-0`, `libpangoft2-1.0-0`, `libgdk-pixbuf-2.0-0` and `fonts-dejavu-core` with apt,
then the pinned `requirements.txt`, and it runs as the non-root `appuser` (uid 10001). The
image's Debian packages that carry HIGH/CRITICAL CVEs with no published fix are listed in
[SECURITY-ACCEPTED-RISK.md](SECURITY-ACCEPTED-RISK.md).

---

## Regenerating the SBOM

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pip install cyclonedx-bom
.venv/bin/cyclonedx-py environment .venv --output-format json \
  > docs/bulletproof-docs-portal.cyclonedx.json
```

---

Apache-2.0 © 2026 bulletproofsoftware-ai. See [LICENSE](../LICENSE) and [NOTICE](../NOTICE).
