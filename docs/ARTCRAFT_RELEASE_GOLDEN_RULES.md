# ArtCraft release golden rules — review-only policy

Owner-approved 8 December 2026. Applies to ArtCraft Launcher, every current and future ArtCraft Android app, upstream integrations, hotfixes and previews. This policy supersedes the earlier mandatory ten-gate optimization policy. The Golden Rules are review records, not a requirement to repeat optimization or validation until every review passes.

## The ten Golden Rules

| ID | Rule | Requirement |
|---|---|---|
| code_review | Code review | Best effort; prioritize changed Android adapters, JNI, dependencies, correctness and error handling. |
| performance | Performance optimization | Review startup, responsiveness and representative workloads; record failed or unavailable checks and move on. |
| memory | Memory optimization | Review memory use, caches and resource lifecycle; record and move on. |
| gpu | GPU optimization | Review rendering, GPU resources and fallback paths; record and move on. |
| input | Input optimization | Review touch, stylus, trackpad, keyboard, IME and modal behavior; record and move on. |
| battery_thermal | Battery and thermal optimization | Review idle/active workload, wakeups and thermal behavior; record and move on. |
| security | Security hardening | Review permissions, parsing, dependencies, network and updater protections; record optional hardening failures and move on, without waiving actual release blockers. |
| ui_ux | UI/UX optimization | Review branding, themes, menus, layouts and accessibility; record and move on. |
| apk_size | APK size optimization | Best effort; pursue safe reductions when practical. No mandatory cap, reduction, additional approval for growth, or repeated build solely for size. |
| regression | Regression and feature verification | Review available evidence against the approved baseline; record failed or unavailable review checks and move on, without waiving known release-blocking regressions. |

## Review procedure

Record all ten assessments once per candidate using the available evidence. Do not invent tests, measurements, passes or device acceptance. Code review and size optimization are best effort. For other rules, record failure or skipped/unavailable work with the reason and continue to the next step; do not launch repeated remediation cycles solely to satisfy the Golden Rules. Preserve approved features, branding and signing identities. Revalidate affected artifact identity when the actual payload changes.

Independent requirements remain in force: successful build, applicable package/ABI/version and APK integrity verification, trusted source and artifact provenance, original permanent signing certificate, release authorization, and existing signed-payload equivalence/device-evidence requirements. Confirmed critical/high security, data loss, serious integrity risks and known release-blocking regressions must not be relabeled as optional review failures. A review status does not waive an independent release blocker. Do not sign or publish without the applicable authorization.

### App-specific priorities

| App | Primary workload checks (in addition to all ten gates) |
|---|---|
| PhotoCraft | Large images, layers, GPU canvas and image processing |
| VectorCraft | Complex vector paths, zoom/pan, selection and stylus |
| DesignCraft | Large multi-page documents, typography, layout and wheel |
| PDFCraft | Large PDF page rendering, cache bounds and annotation input |
| FilmCraft | Hardware video decode/encode, playback, timeline and export |
| EffectCraft | GPU effects, preview frame time and render fidelity |
| LightCraft | GPU rendering, preview and memory/resource lifetime |
| CADCraft | Complex geometry, precision, large drawings and navigation |
| WordCraft | Pagination, typing latency, IME, text rendering and fonts |
| GridCraft | Formula calculation, large sheets and scrolling |
| DeckCraft | Slide rendering, media caching and presentation |
| SoundCraft | Audio latency, playback/recording, underruns and background lifecycle |
| FigCraft | Complex vector canvas, interaction and rendering |
| ArtCraft Launcher | Startup, release-feed caching, update latency and background network use |
| Future apps | Define workload-specific scenarios from the approved baseline |

## Pre-test evidence format (v1)

Use `tools/golden_pretest_gate.py` with the candidate APK and independently trusted app, source commit and digest. Retain `golden-pretest-evidence.json` bound to the exact artifact. Include:

- `schema_version: 1`, `app`, `source_commit`, `apk_sha256`, `apk_size_bytes`, `baseline`, `review_method`, and `blocking_findings: []` (only when no independent blockers remain).
- `gates`: exactly the ten canonical IDs. Each record includes `preflight_status`, `method`, nonempty `evidence`, and `device_pending`. Allowed statuses: `pass`; `not_applicable` for defensible optional non-applicability; `best_effort` for code review and APK size; `failed` or `skipped` for other review-only assessments. Non-pass statuses require a factual reason. For failed or skipped work the evidence must describe actual findings or why evidence was unavailable, not claim a pass. A pass is a preflight record, not physical-device certification.
- `optimization`: `reference_size_bytes` when available, `decision` (`reduced` or `retained`), and `reason`. Retained size or growth is allowed. A claimed reduction requires a measured reference larger than the actual candidate.

Malformed, stale or mismatched evidence and unresolved independent blockers still fail validation. App-specific and private signing workflows must adopt the review-only policy consistently; the central validator alone does not authorize release or prove runtime behavior.

## Release sequence

Pin source and baseline → Android implementation → one best-effort Golden Rules review → test APK build and identity verification → authorized production build → original permanent signing and exact artifact verification → authorized public release. Do not repeat optional optimization, reviewer requests, or equivalent validation merely to satisfy review goals. Where the existing owner-approved release path permits skipping duplicate final acceptance, preserve the required tested-to-signed payload equivalence evidence. Existing published assets remain unchanged.
