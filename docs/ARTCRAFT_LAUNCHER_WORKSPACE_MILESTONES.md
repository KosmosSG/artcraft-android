# ArtCraft Launcher workspace milestones 00–01 — preliminary audit

Audited Android fork main: 3e198f03a1c1e7f3c49b9c622f4ecd0fabf1ef04. Upstream workspace version in this tree: 0.14.0; official upstream latest release observed: storytold/craft-launcher v0.20.7, target 4a2e255709e4882fa3f9abfc6c2e08baf884e3d9. The exact imported upstream source commit has not been established; version alone does not establish parity.

Published owner repository baseline observed in the releases API: stable artcraft-launcher-v0.1.0-android.10, APK digest eaf08f2ba88f2a86a6cc6b0ab772653c6ce2db16bab0053eb0f05bbc9c68e33d; preview Android.12, digest 58aff54322dc8e4faa9f80f7eddef242c5f58d1c4be4fe0801a949f9e4eda01b. Android.13 has a review-only signing workflow, not evidence of publication or owner acceptance. Independent certificate and payload comparisons remain pending. Production package com.artcraft.launcher remains unchanged.

## Blocking findings
- The Rust Android install worker previously invoked the uninstaller on certificate mismatch; this change stops that fallback. Explicit user-requested uninstall remains available.
- Current imported catalogue defaults to MostafaXS1/artcraft-android and processes one shared release per repository; Java self-update also targets that repository. Owner releases use app-specific tags and assets in KosmosSG/artcraft-android. Reconcile exact trusted sources and per-app release resolution, preserve approved community entries, and verify package/versionCode/ABI/certificate before enabling bulk installs. Do not simply replace the repository string.
- Shared UI contains an Update All function but the current toolbar does not call it. Android backend ignores Configure (version track options) and queues installs without deduplication. Automatic install settings need explicit consent and safe channel enforcement.
- Generic launcher build uses production package and may use builder signing fallback. A dedicated isolated package and disposable signer are required before candidate delivery.
- Existing Java legacy download and launcher self-update paths permit missing checksum; audit every reachable entry point, including permission-resume races.
- Do not merge or distribute this branch until all blocking findings are resolved.

## Milestone 01 remaining
Implement explicit batch selection and confirmation, deduplicated bounded sequential jobs, persistent release-bound download state, cancellation and recovery without automatic installation after process death. Keep upstream UI and localization conventions. Add tests for retry, queue cancellation, process death, low storage, source/channel filtering, signing mismatch and unchanged existing app data.

## Preflight
Use docs/ARTCRAFT_RELEASE_GOLDEN_RULES.md and tools/golden_pretest_gate.py. All ten gates must have real commit- and artifact-bound evidence; hardware measurements must be marked device pending. No APK has been built or validated by this commit. No signing keys, tags, or production releases changed. This is an isolated preliminary source change; not a release.

## Follow-up implementation
- Previous Claude review log reported billing_error; no actual review findings returned. Shared review workflow left unchanged.
- Android install jobs now snapshot the selected release, deduplicate by app ID until installer completion, display queued state, and honor queued cancellation before download. Completed APKs remain available for explicit installation retry.
- Java bridge preflights archive package, installed current signer set and non-decreasing versionCode; Android still enforces cryptographic signature on install. Pending permission requests require explicit retry and cannot automatically resume orphaned bridge installs. Fresh-install certificate pinning, official app-specific feed, callback timeout/session recovery, durable queue recovery and batch UI remain blockers. Self-update now requires a well-formed SHA-256 digest on download.
- These changes are source-level only, not compiled or device verified. No candidate APK is authorized yet.

## Owner release source implementation
- Managed 13 apps in configs/release-gates/suite.json now use owner-specific GitHub release discovery instead of the reference builder's global latest. Existing nonmanaged catalogue entries keep their original sources. Exact app tag, revision, uploaded nonempty ARM64 name, release URL and published SHA-256 checked; explicit observed legacy WordCraft and PDFCraft asset patterns retained. No silent fallback to an older asset on malformed newest release. Drafts excluded and preview preference read from existing settings; full preview and pin UI behavior still needs testing. Five 30-item API pages with per-page ETag cache bound the search; incomplete scans may omit older releases. Owner source failure blocks new jobs rather than falling back to another publisher. Download file name includes checksum to prevent partial data from a different release being mixed. Existing partial files from the old naming scheme are not migrated yet. Tests authored in owner_releases.rs; not executed. Certificate trust, queue journal, self-update source, bulk UI, and artifact gates are still pending.
