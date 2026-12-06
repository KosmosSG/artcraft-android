# VectorCraft v0.25.2 Android.1 — test-only upstream integration

## Immutable inputs
- Official upstream: `storytold/vectorcraft`
- Upstream tag: `v0.25.2`
- Exact upstream commit: `b8e28a9f71e78638233896dab6fd709b423c83e5`
- Android builder: `MostafaXS1/artcraft-android@52308fbcb26d8d8625f35fc1f048813f8e1e12a8`
- Protected Android base: `release/vectorcraft-v0241-android16-stable-20261117` at `615b313563043cacf0f3118e3d0b8c56d5c427b8`

## Safety
- Candidate only: `com.artcraft.vectorcraft.candidate_v0252a1`
- Candidate version: `0.25.2-android.1`; versionCode `16784923`
- Disposable CI signing only. The production package, permanent signing key, installed app/data and published releases must remain untouched.
- No merge, permanent signing, tag, release publication or production APK replacement.
- Upstream patch compatibility is not assumed. Every existing Android overlay must pass its source guards and tests against the exact v0.25.2 checkout. A stale or missing source anchor must fail closed before compilation.

## Required HONOR MagicPad 4 checks after a candidate APK exists
1. Cold launch and relaunch; no ANR after Ctrl+Q.
2. Physical keyboard, Type tool, Escape, V/T/H, Ctrl+W and D/S/C unsaved-document flow.
3. HONOR Magic-Pencil hover pointer and stylus wheel; pressure/tilt and touch behavior.
4. Two-finger trackpad pan in all directions and pinch zoom; no accidental object selection.
5. Adaptive 60/90/120/144/165 Hz behavior; no forced 120 Hz cap.
6. Shared fonts and 4 GiB SAF scan, file open/save, updater and app data preservation.
7. Upstream v0.25.2 zoom, pen, panel, PDF/AI import/export changes.
8. APK package, ARM64 libraries, disposable signature, version, SHA-256 and optimized size report.

CI success is not device acceptance. Keep the protected v0.24.1 Android.16 release unchanged until explicit approval.
