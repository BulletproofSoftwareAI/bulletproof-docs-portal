# Security Policy

## Supported Versions

Security fixes are applied to the latest release on the `main` branch. Older
releases do not receive backported fixes.

## Reporting a Vulnerability

**Please do not open a public GitHub issue for security vulnerabilities.**

Report vulnerabilities privately via
[GitHub Security Advisories](https://github.com/BulletproofSoftwareAI/bulletproof-docs-portal/security/advisories/new)
("Report a vulnerability" on the repository's Security tab). Private vulnerability reporting is
enabled on this repository.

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

## Framing (0.2.9)

Pages and "View Raw" may be framed by the portal's own origin (`frame-ancestors 'self'`,
`X-Frame-Options: SAMEORIGIN`); downloads, JSON answers and the API pages may not be framed at all
(`'none'`, `DENY`). Behind a reverse proxy the origin is the proxy's, so any page served there can
frame the portal; a page has no script, and its only form is
the sign-out button of a browser session. The sign-in form may not be framed. A response
framed from another origin is in scope for a report.

Known limits of the framing change, accepted after its second review (2026-11-23; all Low, and
after round two only a High blocks):

- Raw is recognised by its type (`text/plain`) and its route (`app.py`, `_RAW_PATH_RE`). The route
  check has a test only through a test-added `text/plain` route; no test sends a `text/plain`
  answer on a raw-lookalike path that must not be framed. No route other than raw sends
  `text/plain` today, so a looser route check changes nothing a browser receives. (Review 2, Low 1;
  `tests/test_framing.py`.)
- The exact-policy tests compare a dictionary of directives, so a repeated or differently cased
  directive name would hide behind the last copy, where a browser uses the first. The policies are
  constant strings in `app.py`; a change to them shows in review. (Review 2, Low 2.)
- The project-named-raw test runs without a base path only; every other framing test runs with
  and without one, and the stack's `/docs` base path has its own test. (Review 2, Low 3.)
- Raw combines `sandbox` with `frame-ancestors 'self'`. By the CSP specification `'self'` is matched
  against the response's own origin, so a same-origin frame may show it; no browser was run here.
  If a browser refuses it, "View Raw" does not load in the frame, and nothing is exposed. The
  installer's in-frame browser check covers it. (Review 1, Low 3.)
- An exception that no route handles reaches the server's outer error handler, and that 500 answer
  has none of the portal's headers, framing restriction included. It carries no doc content. This
  predates 0.2.9 and is a follow-up. (Review 1, Low 4.)

## Scope Notes

- Vulnerabilities in third-party dependencies with an existing public CVE are
  tracked through the normal dependency-update workflow.
- Findings that require physical access to the host are out of scope.
