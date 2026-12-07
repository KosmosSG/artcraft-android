# VectorCraft 0.25.2 migration checkpoint — source only

Inspected PR #185 at `453ed2a74d0d4eb38a4fe879dbe41cef2b244ee3`. Latest candidate workflow run #3 (47630276387) was on `d911465aeaec5ddefa1ff7c6e012f1096ca0bd26`; no APK or ARM64 build. Do not rerun it or change the trigger file until the remaining source migration passes.

## Preserved, separated overlays

- Android.5 popup-only point-wheel Y transform is now independently callable as `patch_menu`; legacy wrapper still applies the original canvas patch.
- Android.7 adapter trackpad transform is independently callable as `patch_trackpad`. Existing Java `patch_startup` is unchanged, including main-loop heartbeat, destruction cleanup and bounded splash release. Legacy wrapper still requires the old pinch guard.
- The new isolation test uses a temporary adapter and Activity with no upstream canvas directory. These are source transformation tests, not device behavior tests. No active build stage has been switched to the new callables yet.

## Confirmed remaining blockers

- The v0.25.2 Canvas host is `crates/ui-egui/src/canvas.rs::show_document`. The host raw-input seam is `crates/ui-egui/src/app.rs::raw_input`. The old adapter allowlist excludes 0.25.2; verify actual host API before changing it.
- The pinned craft-libs `crates/ui-contract/src/runtime/wheel.rs::begin` creates a wheel share only when both a frame and a hover/position exist. `crates/ui-canvas/src/canvas/mod.rs` uses canvas center when a delivered share has no anchor. The center fallback alone does not prove the first hoverless pinch can arrive. Implement a canvas-only routing path, not a synthetic pointer move.
- Native touch translation already feeds `WheelInput.touch_pan` and `WheelNavigation::classify` in craft-libs. Preserve native pan once. Android.8 superseded the earlier inverted-Y Android.6 logic with same-direction centroid pan; the requested fallback should only apply when native multi-touch is absent.
- Android.9 glass touch native backend emits point-wheel packets without raw Touch and tags provenance using a frame-local counter. The existing counter is not an event-level identity if glass and trackpad input coexist; do not infer a reliable mixed-device classification from that count alone. Preserve trackpad gain, glass gain, cursor suppression and real stylus hover.
- Android.8 still edits `canvas/input.rs` and also installs the stylus wheel/IME vendor hook; do not skip its non-canvas work.
- Android.9 glass patch still targets the obsolete `canvas_cursor` function and `canvas/input.rs`; its source/staged tests and final build assertions also require migration.
- Android.13/14/16 heavy-document overlays are not proven on the new canvas architecture. Android.13 uses obsolete canvas selection and app panel anchors; Android.16 refers to removed `canvas/selection_marks.rs`. Preserve performance behavior through reviewed equivalents, not bypasses.
- Candidate workflow has old canvas path checks in preflight, staging and post-build, and old Rust test filters. Replace with real tests of the new wheel routing and generated source; do not accept zero matched tests.

## Required gates before trigger

1. Verify all overlay anchors on immutable builder, upstream and craft-libs checkouts; preserve baseline source history and isolated package.
2. Test native touch vs legacy fallback, mixed source exclusion, hoverless pinch with a registered live canvas, popup/modal exclusion, glass cursor and stylus routing, keyboard/IME, updater and lifecycle.
3. Verify generated builder tree and all post-vendor hooks before ARM64; ensure no production publication workflow consumes the candidate.
4. Only after passing source gates trigger the disposable candidate. Do not merge, sign with production key, tag, publish or change the protected baseline.

No workflow trigger or signing changes in this checkpoint.
