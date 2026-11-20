# Security Policy

## Supported Versions

Security fixes are applied to the latest release on the `main` branch. Older
releases do not receive backported fixes.

## Reporting a Vulnerability

**Please do not open a public GitHub issue for security vulnerabilities.**

Report vulnerabilities privately via
[GitHub Security Advisories](https://github.com/BulletproofSoftwareAI/bulletproof-docs-portal/security/advisories/new)
("Report a vulnerability" on the repository's Security tab). Private vulnerability reporting is
enabled on this repository when it is published.

Include where possible:

1. **Affected component** — file, module, or endpoint
2. **Vulnerability class** — e.g. injection, SSRF, auth bypass, information disclosure
3. **Impact** — what an attacker can achieve
4. **Reproduction steps** — a minimal proof of concept
5. **Affected version** — git SHA or release tag

## Response Expectations

| Phase | Target |
|-------|--------|
| Acknowledgement | 3 business days |
| Triage and severity assignment | 7 days |
| Fix for critical/high issues | 30 days from triage |
| Coordinated disclosure | after a fix is available |

We support coordinated vulnerability disclosure and will credit reporters in
release notes unless anonymity is requested. We will not pursue legal action
against researchers acting in good faith under this policy.

## The base path rule

`DOCS_BASE_PATH` is the only source of the prefix the portal writes in front of its links and its
redirect `Location`. It is read once at start from the environment. No request changes it: not
`X-Forwarded-Prefix` or any other `X-Forwarded-*` header, not `Forwarded`, not `Host`, and the app
takes no ASGI `root_path`.

At start the value must be empty, or start with `/`, not end with `/`, be at most 200 characters,
and each `/`-separated segment must match `^[A-Za-z0-9][A-Za-z0-9._-]*$` (the whole segment). That
leaves no `.` or `..` segment, no empty segment (`//`), no `\`, `%`, `?`, `#` or `:`, no scheme, no
host, and no whitespace or control character. Any other value stops the start; the error repeats
the value only when it is 64 characters or fewer, escaped.

In pages the value is HTML-escaped as well. A URL the portal writes holds only the base path and the
already-validated project and document segments; the trailing-slash redirect carries nothing else
from the request (no host, no query string). A request that can change a URL the portal writes is
in scope for a report.

Known limits of the base path (the 0.2.7 security review, all Low):

- On `/docs` and `/redoc` the base path goes into FastAPI's own page, inside a JavaScript string
  and an attribute, and it also goes into the redirect `Location` header. These places are not
  escaped for their context. The start rule alone keeps them safe, because it leaves only letters,
  digits, `.`, `_`, `-` and `/`. Loosening the rule needs escaping in all three places and a test.
- uvicorn's `--root-path` is not supported. With it, a redirect `Location` would carry the root
  path after the base path. It would still be a path on this site, never another host.
- The OpenAPI document has no `servers` entry, so the "Try it out" button on `/docs` sends requests
  to the host's root, outside the base path. No credential goes with them: the schema declares no
  security scheme.

## Scope Notes

- Vulnerabilities in third-party dependencies with an existing public CVE are
  tracked through the normal dependency-update workflow.
- Findings that require physical access to the host are out of scope.
