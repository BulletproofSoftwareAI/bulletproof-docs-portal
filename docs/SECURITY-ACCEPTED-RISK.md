# Accepted security risk — container image — bulletproof-docs-portal

Generated 2026-11-28 by `image-risk.py` from `trivy image --severity HIGH,CRITICAL` on the release image.
Base OS: debian 13.8.

These HIGH/CRITICAL findings are in **base operating-system packages for which the distribution has published no fixed version**. They cannot be removed by upgrading. They are accepted until a fix ships; rebuilding the image picks the fix up automatically if the Dockerfile upgrades OS packages at build time (check that it does).
Any vulnerability that HAS a fix, and any vulnerability in an application (language) dependency, blocks a release instead and is never listed here.

Accepted: **70** (CRITICAL 1, HIGH 69).

| Severity | Package | Installed | CVE |
|---|---|---|---|
| CRITICAL | libxml2 | 2.12.7+dfsg+really2.9.14-2.1+deb13u3 | CVE-2026-6653 |
| HIGH | bsdutils | 1:2.41.5-0+deb13u1 | CVE-2026-76642 |
| HIGH | bsdutils | 1:2.41.5-0+deb13u1 | CVE-2026-78408 |
| HIGH | bsdutils | 1:2.41.5-0+deb13u1 | CVE-2026-78409 |
| HIGH | bsdutils | 1:2.41.5-0+deb13u1 | CVE-2026-78410 |
| HIGH | libacl1 | 2.3.2-2+b1 | CVE-2026-54369 |
| HIGH | libblkid1 | 2.41.5-0+deb13u1 | CVE-2026-76642 |
| HIGH | libblkid1 | 2.41.5-0+deb13u1 | CVE-2026-78408 |
| HIGH | libblkid1 | 2.41.5-0+deb13u1 | CVE-2026-78409 |
| HIGH | libblkid1 | 2.41.5-0+deb13u1 | CVE-2026-78410 |
| HIGH | libexpat1 | 2.9.0-1~deb13u1 | CVE-2026-113351 |
| HIGH | libexpat1 | 2.9.0-1~deb13u1 | CVE-2026-115506 |
| HIGH | libexpat1 | 2.9.0-1~deb13u1 | CVE-2026-117610 |
| HIGH | libexpat1 | 2.9.0-1~deb13u1 | CVE-2026-118370 |
| HIGH | liblastlog2-2 | 2.41.5-0+deb13u1 | CVE-2026-76642 |
| HIGH | liblastlog2-2 | 2.41.5-0+deb13u1 | CVE-2026-78408 |
| HIGH | liblastlog2-2 | 2.41.5-0+deb13u1 | CVE-2026-78409 |
| HIGH | liblastlog2-2 | 2.41.5-0+deb13u1 | CVE-2026-78410 |
| HIGH | libmount1 | 2.41.5-0+deb13u1 | CVE-2026-76642 |
| HIGH | libmount1 | 2.41.5-0+deb13u1 | CVE-2026-78408 |
| HIGH | libmount1 | 2.41.5-0+deb13u1 | CVE-2026-78409 |
| HIGH | libmount1 | 2.41.5-0+deb13u1 | CVE-2026-78410 |
| HIGH | libncursesw6 | 6.5+20250216-2 | CVE-2025-69720 |
| HIGH | libsmartcols1 | 2.41.5-0+deb13u1 | CVE-2026-76642 |
| HIGH | libsmartcols1 | 2.41.5-0+deb13u1 | CVE-2026-78408 |
| HIGH | libsmartcols1 | 2.41.5-0+deb13u1 | CVE-2026-78409 |
| HIGH | libsmartcols1 | 2.41.5-0+deb13u1 | CVE-2026-78410 |
| HIGH | libsqlite3-0 | 3.46.1-7+deb13u2 | CVE-2026-119373 |
| HIGH | libsqlite3-0 | 3.46.1-7+deb13u2 | CVE-2026-119374 |
| HIGH | libsqlite3-0 | 3.46.1-7+deb13u2 | CVE-2026-119379 |
| HIGH | libssl3t64 | 3.5.9-1~deb13u1 | CVE-2026-107494 |
| HIGH | libssl3t64 | 3.5.9-1~deb13u1 | CVE-2026-124709 |
| HIGH | libsystemd0 | 257.13-1~deb13u1 | CVE-2026-16742 |
| HIGH | libtiff6 | 4.7.0-3+deb13u3 | CVE-2026-36849 |
| HIGH | libtiff6 | 4.7.0-3+deb13u3 | CVE-2026-52490 |
| HIGH | libtinfo6 | 6.5+20250216-2 | CVE-2025-69720 |
| HIGH | libudev1 | 257.13-1~deb13u1 | CVE-2026-16742 |
| HIGH | libuuid1 | 2.41.5-0+deb13u1 | CVE-2026-76642 |
| HIGH | libuuid1 | 2.41.5-0+deb13u1 | CVE-2026-78408 |
| HIGH | libuuid1 | 2.41.5-0+deb13u1 | CVE-2026-78409 |
| HIGH | libuuid1 | 2.41.5-0+deb13u1 | CVE-2026-78410 |
| HIGH | libx11-6 | 2:1.8.12-1 | CVE-2026-88806 |
| HIGH | libx11-data | 2:1.8.12-1 | CVE-2026-88806 |
| HIGH | libxml2 | 2.12.7+dfsg+really2.9.14-2.1+deb13u3 | CVE-2026-74860 |
| HIGH | libxml2 | 2.12.7+dfsg+really2.9.14-2.1+deb13u3 | CVE-2026-86138 |
| HIGH | libxml2 | 2.12.7+dfsg+really2.9.14-2.1+deb13u3 | CVE-2026-86139 |
| HIGH | libxml2 | 2.12.7+dfsg+really2.9.14-2.1+deb13u3 | CVE-2026-86140 |
| HIGH | libxml2 | 2.12.7+dfsg+really2.9.14-2.1+deb13u3 | CVE-2026-86142 |
| HIGH | libxml2 | 2.12.7+dfsg+really2.9.14-2.1+deb13u3 | CVE-2026-86143 |
| HIGH | libxml2 | 2.12.7+dfsg+really2.9.14-2.1+deb13u3 | CVE-2026-86144 |
| HIGH | libxrender1 | 1:0.9.12-1 | CVE-2026-88807 |
| HIGH | login | 1:4.16.0-2+really2.41.5-0+deb13u1 | CVE-2026-76642 |
| HIGH | login | 1:4.16.0-2+really2.41.5-0+deb13u1 | CVE-2026-78408 |
| HIGH | login | 1:4.16.0-2+really2.41.5-0+deb13u1 | CVE-2026-78409 |
| HIGH | login | 1:4.16.0-2+really2.41.5-0+deb13u1 | CVE-2026-78410 |
| HIGH | mount | 2.41.5-0+deb13u1 | CVE-2026-76642 |
| HIGH | mount | 2.41.5-0+deb13u1 | CVE-2026-78408 |
| HIGH | mount | 2.41.5-0+deb13u1 | CVE-2026-78409 |
| HIGH | mount | 2.41.5-0+deb13u1 | CVE-2026-78410 |
| HIGH | ncurses-base | 6.5+20250216-2 | CVE-2025-69720 |
| HIGH | ncurses-bin | 6.5+20250216-2 | CVE-2025-69720 |
| HIGH | openssl | 3.5.9-1~deb13u1 | CVE-2026-107494 |
| HIGH | openssl | 3.5.9-1~deb13u1 | CVE-2026-124709 |
| HIGH | openssl-provider-legacy | 3.5.9-1~deb13u1 | CVE-2026-107494 |
| HIGH | openssl-provider-legacy | 3.5.9-1~deb13u1 | CVE-2026-124709 |
| HIGH | perl-base | 5.40.1-6+deb13u1 | CVE-2026-9538 |
| HIGH | util-linux | 2.41.5-0+deb13u1 | CVE-2026-76642 |
| HIGH | util-linux | 2.41.5-0+deb13u1 | CVE-2026-78408 |
| HIGH | util-linux | 2.41.5-0+deb13u1 | CVE-2026-78409 |
| HIGH | util-linux | 2.41.5-0+deb13u1 | CVE-2026-78410 |
