# DesignCraft v0.22.0 Android.1 — isolated integration

Baseline: `designcraft-v0.20.1-android.10` (`b4631b66b8ab2c81be54838d493ccb2921b6ff4b`), production `com.artcraft.designcraft`, versionCode 16800014. The owner tested the disposable Android.10 candidate, not the exact production-signed APK.

Official upstream: https://github.com/storytold/designcraft/releases/tag/v0.22.0, direct tag commit `d1cedf0989c950dabd1204e6e343b40510f42feb`. Rust MSRV 1.95, egui 0.37 and the same Storytold egui/winit revisions as v0.20.1; craft-libs revision changed to `33be35625e252cc4f06aa375b3b428521faea37d`.

Reuse the Android.10 overlays and the successful v0.21.1 test workflow (run 46056577535) as a compatibility reference only. Apply pinned official source, fail-closed legacy Android patches, wheel and native pen overlays, APK verification, monotonic test versionCode 16800016, ARM64-only `com.artcraft.designcraft.test` with temporary signer. No automatic promotion. The prior test package may need uninstalling if disposable signing certificates differ; do not remove production.

## Acceptance gates

- Source anchor probe and Android build on exact official tag; fix API drift, do not bypass failing checks.
- Test actual touchscreen taps/drags, trackpad clicking and scrolling, pinch/zoom, keyboard shortcuts, text input/IME, and D/C/S save/close on HONOR MagicPad 4.
- Preserve stylus hover and wheel, approved artwork, SAF import/open/save/export, persistent custom/shared fonts, updater options and identity, undo/redo, adaptive cursor and typography. Check PDF export and IDML open/save against upstream changes.
- Verify exact candidate APK checksum, ABI, package, version, signature and runtime functionality; exact production-signed APK requires separate device acceptance and authorization. Do not publish, sign with production key or change other apps.

Status at initial commit: staged integration only; source probe, compilation and device verification not yet confirmed.

## First compilation correction

Run [47745531023](https://github.com/KosmosSG/artcraft-android/actions/runs/47745531023) passed upstream and source-overlay checks, but Rust E0063 reported a missing `ImportRequest.wanted` field in the Android font adapter. Official v0.22.0 `crates/ui-egui/src/state.rs` defines `wanted: Vec<String>` as the lower-case filename filter for Relink to Folder; empty means any. Set `wanted: Vec::new()` only on the disposable font import overlay. Preserve the original published overlay hash, existing request purpose and target, native picker and error cleanup. The workflow checks the staged and generated source. Rebuild and device verification remain required.

## Android.2 compact wheel follow-up

Owner reported Android.1 overall OK on 7 December 2026 and requested a smaller wheel; accepted recommendation: 75% → 60% default (15 percentage points, 20% smaller diameter at default). Minimum also becomes 60%, maximum stays 125%; Restore Default and label match. Existing saved custom sizes remain valid; Restore Default applies 60% to a previously saved 75% setting. Opacity remains 100% default, slots and pen/input behavior remain unchanged. The v0.22.0 font-import fix and all earlier overlays remain in place. Separate test version 0.22.0-android.2, versionCode 16800017, existing isolated .test package and disposable signer. No production promotion. New workflow verifies the exact requested source replacements, generated wheel module, and APK integrity. Screenshot also shows a read-only save status; not diagnosed or changed as part of this wheel-only request.

## Owner-approved Android.2 optimization and original signing

Owner confirmed Android.2 testing and requested size optimization, signing and publication. Accepted test run 47815466205, commit 9eda4742a0d8959108111d3ab424ee903f095ec1, APK size 154539942 bytes. Build original package with the exact same feature overlays and versionName, versionCode 16800017; use size-focused Rust z/full LTO/single codegen unit (previous DesignCraft optimization method). Verify output is smaller, ARM64-only, and temporarily signed; preserve all assets and source features. No production key in public CI. Private signing must check pinned certificate and exact payload provenance. Because compiler profile and package differ from tested APK, exact permanently signed APK device test remains pending before public promotion.

## Android.3 release-only newline fix

Owner reported literal `\\n` in installed Android.2 updater dialog and explicitly requested direct publication without a separate test APK. Correct exactly three Java string escapes in the disposable production builder; preserve Android.2 source, wheel sizing, optimizer, package and signing identity. Android.3 versionCode 16800018. Automated source/generated Java assertions, build, APK identity and signing checks required. No claim of Android.3 device testing. Android.2 release remains unchanged.
