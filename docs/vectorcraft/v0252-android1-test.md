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


## v0.25.2 compatibility port — current blocker (2026-12-06)

The third candidate preflight run stopped before SDK/NDK setup and before Rust compilation:
- Run: https://github.com/KosmosSG/artcraft-android/actions/runs/47630276387
- The preflight still requires the removed `crates/ui-egui/src/canvas/input.rs`.
- The previous Android.5/Android.6 overlays directly rewrite that file, and later guards inspect its generated contents. They cannot be treated as compatible merely by changing the path.

The pinned v0.25.2 source has a different ownership model:
- `crates/ui-egui/src/canvas.rs` now hosts the document canvas through `craft::ui::canvas::Canvas`, `Canvas::new(...)`, and `canvas.show(...)`.
- `crates/ui-egui/src/app/input.rs` is the application keyboard/input module, not the old canvas gesture implementation.
- Canvas interaction is split between the UI host and the pinned `craft-libs` canvas behavior/navigation framework.

Required port before another Actions run:
1. Trace the new framework's canvas navigation input path and the host's raw-input seam at the pinned commits.
2. Port Android touchscreen early two-contact pan and natural direction to the new canvas host/behavior API without double-applying egui multi-touch translation.
3. Port first hoverless trackpad pinch anchoring separately from touchscreen pan, preserving popup/menu scrolling.
4. Keep the native Android trackpad axis bridge, pointer/stylus routing, and Android-specific event classification isolated from ordinary touchscreen and mouse input.
5. Replace every stale `canvas/input.rs` preflight assertion with behavior-level tests against the new source and verify the final generated builder tree.
6. Run the inexpensive Python/Rust source tests first; only dispatch the ARM64 candidate build after all source guards pass.

Do not bypass the missing-file checks, copy the old canvas module into v0.25.2, or claim gesture compatibility based on a successful compile. No candidate APK has been produced yet.


### Framework trace update (pinned source inspection)

The exact navigation path has now been located in `storytold/craft-libs@052344f6f86bbcbf44d97259a5720bf7049b2637`:

- `crates/ui-canvas/src/canvas/mod.rs` owns the canvas settle/read path. `Canvas::settle` takes the wheel share and calls `read_wheel`; `read_wheel` delegates classification and application to `WheelNavigation`.
- `crates/ui-canvas/src/canvas/navigate/wheel.rs` defines `WheelInput.touch_pan` and classifies native two-finger touch pan as `WheelAction::Pan(input.touch_pan)`. Trackpad scroll is separately represented by the ordinary wheel scroll/source fields.
- `crates/ui-canvas/src/canvas/navigate/options.rs` exposes `touch_gestures` and `pinch_zooms`, but no Android-specific natural-pan option.
- `crates/ui-egui/src/app.rs::raw_input` is the host raw-input seam; `crates/ui-egui/src/app/input.rs` only handles app shortcuts/window keys.

Port implications:
1. Natural vertical touchscreen direction can be applied to the framework's touch-pan classification, while leaving ordinary trackpad wheel scroll untouched.
2. The legacy Android.6 raw two-touch fallback is not yet ported. It must be implemented at a new, canvas-scoped input boundary and must only supplement native multi-touch when egui has not supplied it; otherwise it would double-pan.
3. The legacy Android.5 hoverless pinch anchor belongs in the new canvas wheel/anchor handling, and must remain trackpad-only (not touchscreen, popup, or mouse-wheel input).
4. The Android.5 popup-only vertical trackpad scroll remains an adapter/raw-input concern and must not be conflated with canvas navigation.

No code-level gesture port has been committed in this update. The old Android.5/Android.6 patch scripts and the workflow dry-run still target the deleted path, so the candidate workflow remains intentionally blocked. Do not trigger another build until all four behaviors and the generated-tree tests are implemented.
