# Android hybrid layout

Open **Tools** at the bottom of the workspace. Choose staged files, export, or an available layer manager. The placement checkbox moves Tools to the other corner for this session. File browsing is confined to the app's staged media directory. Use the existing File > Open picker to grant access to another document.

## Build integration

The current eframe launchers implement separate logic, raw input and UI hooks. The launcher owns the upstream editor, so it also owns the shell. The local crate alias avoids a reverse dependency from the editor on its Android launcher. The patcher checks for one known constructor and one workspace call. An unknown layout fails the build. Regenerate the launcher after changing the injection template.

Keep these two lines together in stage 5, before font import.

```bash
bash "$ROOT/lib/fullscreen_toggle.sh" --wire-launcher "$ROOT/$SRC" "$APP" "$ANDROID_DIR"
bash "$ROOT/lib/ime.sh" "$SRC" "$APP" "$TITLE"
```

Stage 6 must finish copying egui-winit before its viewport is patched.

```bash
vendor_dependencies
python3 "$ROOT/lib/hybrid_layout.py" "$ANDROID_DIR" "$APP"
```

While a shell modal covers the editor, workspace logic and layout pause. Existing jobs keep their state. The editor processes pending results when it resumes. Focus-loss persistence and modal input stay enabled. The Activity registers a committed Back callback only while a modal is open on API 33+. Keyboard and system bottom insets use their maximum. egui-winit converts pixels to points once and egui computes the content rectangle.

| App | Export handoff | Layer manager |
| --- | --- | --- |
| PhotoCraft | Export As dialog | Top-level layers |
| VectorCraft | PNG, SVG, PDF, WebP with raster scale and background options | Top-level layers |
| DesignCraft | PNG or PDF | Top-level layers |
| EffectCraft | Add to render queue | Active composition, Add creates a null |
| GridCraft | PDF | Existing app controls |
| WordCraft, DeckCraft | PNG or PDF | Existing app controls |
| PDFCraft | Image export dialog | Existing app controls |
| FilmCraft | Export Frame dialog | Existing app controls |
| LightCraft | Export dialog | Existing app controls |

The shell reuses filter storage and passes borrowed row names. Directory enumeration runs on a worker. Widget internals, text editing, command dispatch and file loading may allocate. The shell does not override an editor's existing playback or rendering schedule outside its modals.

## Repeatable checks

Run from the builder root with Rust 1.96 and the aarch64-linux-android target installed.

```bash
python3 -m unittest discover -s test -p test_hybrid_layout.py
bash -n lib/build-common.sh
bash -n lib/ime.sh
tmp="$(mktemp -d)"
mkdir -p "$tmp/src"
cp src/hybrid_shell.rs "$tmp/src/lib.rs"
cat >"$tmp/Cargo.toml" <<'TOML'
[package]
name = "hybrid_check"
version = "0.1.0"
edition = "2024"
[dependencies]
egui = "=0.37.0"
jni = "=0.22.5"
TOML
cargo test --manifest-path "$tmp/Cargo.toml"
cargo check --target aarch64-linux-android --manifest-path "$tmp/Cargo.toml"
```

The isolated checks cover shell types, JNI compilation, key handling, filter indices, virtualization and idle repainting. Build each actual launcher against its pinned upstream before distributing it.

## ARM64 tablet verification

- Open a large document, make an undoable edit, and open Tools. In a frame trace, confirm zero inner UI calls while covered. After scrolling settles and the caret is unfocused, check for idle frames over 30 seconds. Confirm an async directory listing wakes the display once it arrives.
- Cancel a predictive gesture midway, then complete one from each edge. Try hardware Back and Escape separately. Each completed action should dismiss one shell modal without leaving the Activity. Verify zoom, textures, undo and redo on return.
- Focus the staged-file filter in landscape, show and hide the keyboard, rotate, then repeat in split screen. Check the last row and Close remain reachable. Verify no doubled bottom gap and restoration of the original bounds.
- Toggle a layer, undo it, and verify the selected document. Export a small test file, inspect its real format and dimensions, and confirm cancellation leaves the document unchanged.

## PhotoCraft Android.4 compatibility

The published Android.4 build reconstructs its own adapter from Panel R3. Its isolated candidate lives on [integration/photocraft-hybrid-r1](https://github.com/KosmosSG/artcraft-android/tree/integration/photocraft-hybrid-r1/tools/pc_glass/hybrid). Use the PhotoCraft menu and select **Mobile tools**. The floating shortcut is optional there. The dedicated build keeps the original edge gesture classifier and uses the existing Liquid Glass toggle. The generic suite build does not assemble this release overlay.
