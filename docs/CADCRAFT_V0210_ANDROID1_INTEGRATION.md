# CADCraft 0.21.0-android.1 isolated upstream integration

- Base: published stable cadcraft-v0.20.1-android.1, commit 36326f6065bcab0d557665739c3431067717a888.
- Official source: storytold/cadcraft v0.21.0, commit 8c0f7658a3cadea9c9b303bd1cc80b5108328bc6; retain upstream changes.
- Reference: MostafaXS1/artcraft-android, pinned 52308fbcb26d8d8625f35fc1f048813f8e1e12a8.
- Candidate: com.artcraft.cadcraft.candidatev0210a1; no production signing secrets, no release publication.
- Verified source anchors: menus, preference fields and serialization, wheel show hook, close dialog labels, target-specific dependency section. Adapted Escape anchor from direct egui input to upstream framework helper, preserving helper semantics.
- Existing Cc wheel, automatic stylus metadata/pairing, SAF, Android updater and modal keyboard controls retained in overlay. JNI symbols and candidate package changed together. Updated updater comparison to candidate version.
- Upstream Craft libraries and rendering/input dependencies have changed; pinned reference builder compatibility is not yet proven. Fail closed on source changes, compilation errors, APK metadata, JNI or signature failures.

## Device acceptance (not yet performed)
- Launch/start screen and all menu/tool activation via touch and trackpad; verify click vs drag and pan/zoom.
- Draw/select line, circle, trim, extend; undo/redo; layer and block controls; grid/snap/UCS.
- Physical keyboard command line, IME, modal D/S/C and Escape; Android back.
- SAF open/save DXF/DWG, close/reopen edited drawings, file intent, preference persistence.
- HONOR Magic-Pencil 4s hover, auto-recognition, single barrel event, pairing fallback and wheel configuration.
- Verify candidate installs alongside production without overwriting it.
- No merge or stable signing/promotion without device approval.
