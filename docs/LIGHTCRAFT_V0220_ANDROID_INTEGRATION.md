# LightCraft v0.22.0 Android.1 integration candidate

- Official source: storytold/lightcraft tag v0.22.0, commit 84fad67b66816941bd8b35adf86f60ec5155413c (published 2026-11-28 UTC).
- Protected production: lightcraft-v0.21.1-android.4, release commit 50ecfb4456233a0cb26bb537cdd28a37dae142a7, package com.artcraft.lightcraft.
- Owner-tested Android.4 source used as branch base: e594525e0edbd09d5dcbaaa8bf5d406ca2a0bfaa.
- Reference builder: MostafaXS1/artcraft-android at fbb4f66fcc868afdd8303d5227aa81db6a21d7fa, unchanged from baseline.
- Candidate: com.artcraft.lightcraft.candidate_v0220a1, disposable signing, artifact only, no publishing or production secrets.

## Source review
The v0.22.0 workspace remains Rust 1.95 / egui 0.37 / wgpu 30 and retains the winit fork a517b3846ee8457d84ee4975110bfda6797c44dc. Inspected original source anchors for menus, commands, About tabs, stylus preferences, frame and raw input; each inspected anchor still occurs exactly once. The v0.21.1 Android-specific patches have been copied to version-specific v0.22.0 scripts, maintaining fail-closed anchor checks and preserving baseline scripts. Help menu order changed to About, Check for Updates, Startup Update Settings. The unchanged Java hooks, SAF, pointer hover and stylus payload are reused from owner-tested source; semantic and compile compatibility must still be verified by CI. Do not infer successful runtime operation from anchor checks.

## Gates
1. Source and builder preflight, Rust/Android compilation, APK identity, ARM64 and temporary certificate checks, SHA-256 artifact evidence.
2. Tablet test on HONOR MagicPad 4: launch; touchscreen and trackpad activation; stylus hover/button/wheel; import JPEG/RAW via SAF, library navigation, edit, crop, export, restart, catalog and font/appearance behavior, updater manual/offline/startup/channel behavior. Use a separate test catalog. No production promotion until exact APK is tested.
3. Review full suite font/update parity requirements separately; this candidate is not a claim of full parity. No versionCode or permanent signing changes authorized. No main merge or release publication.
