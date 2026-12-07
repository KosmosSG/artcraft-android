# Android.5 security rescan triage — 2026-12-08

Run 47883050991 scanned 719 subjects, including 711 registry package versions from the exact retained Cargo.lock and pinned git revisions. The previous four affected families no longer appeared as advisory findings. Seven remaining records were independently reviewed at the official RustSec database:

| Exact package | RustSec ID | Type | Observed compiled in Android.5 |
|---|---|---|---|
| chrono 0.4.45 | [2026-0543](https://rustsec.org/advisories/RUSTSEC-2026-0543.html) | INFO Unmaintained | Yes |
| rustybuzz 0.20.1 | [2026-0206](https://rustsec.org/advisories/RUSTSEC-2026-0206.html) | INFO Unmaintained | Yes |
| ttf-parser 0.25.1 | [2026-0192](https://rustsec.org/advisories/RUSTSEC-2026-0192.html) | INFO Unmaintained | Yes |
| proc-macro-error 1.0.4 | [2024-0370](https://rustsec.org/advisories/RUSTSEC-2024-0370.html) | INFO Unmaintained | No |
| zbus_names 4.3.5 | [2026-0371](https://rustsec.org/advisories/RUSTSEC-2026-0371.html) | INFO Unmaintained | No |
| zvariant 5.15.1 | [2026-0370](https://rustsec.org/advisories/RUSTSEC-2026-0370.html) | INFO Unmaintained | No |
| zvariant_derive 5.15.1 | [2026-0372](https://rustsec.org/advisories/RUSTSEC-2026-0372.html) | INFO Unmaintained | No |

Absence from observed compilation is not proof of unreachability; full lockfile scanning remains required. These exact informational records identify maintenance risk, not a demonstrated vulnerability or a patched version. Retain the already-tested date/font paths rather than introduce unreviewed migrations in a Back gesture hotfix. Track migration to maintained alternatives (jiff/time, harfrust, skrifa, maintained macro diagnostics, zbus 6) in later upstream integration. No CVE/GHSA, unsoundness, severity-bearing or unknown advisory is accepted by this classification. The audit now checks live authoritative RustSec TOML metadata and exact advisory/package/version match; any mismatch or unavailable source blocks the workflow. Continue format regression tests and original-package payload preparation only after rescan success. Full Golden Rules evidence and final signature/payload/acceptance checks remain mandatory. No publication or key change here.
