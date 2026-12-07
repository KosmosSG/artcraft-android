#!/usr/bin/env bash
# Verbatim protected Android.16 test workflow staging block, derived from
# 615b313563043cacf0f3118e3d0b8c56d5c427b8, WITHOUT SDK/build/sign/release.
# Run in a disposable directory with baseline owner checkout at android-port
# and the pinned builder/old upstream. All baseline assertions are retained.
set -euo pipefail
test "$(git -C android-port rev-parse HEAD)" = "615b313563043cacf0f3118e3d0b8c56d5c427b8"
test "$(git -C builder rev-parse HEAD)" = "52308fbcb26d8d8625f35fc1f048813f8e1e12a8"
test "$(git -C builder/source/vectorcraft rev-parse HEAD)" = "f4922aa7ac99a4f6d56fc68a83a44945207ec610"
test ! -e builder/keys/artcraft-builder.jks
test ! -e android-port/keys/artcraft-builder.jks
rm -rf builder/adapters/vectorcraft
cp -a android-port/adapters/vectorcraft builder/adapters/vectorcraft
python3 android-port/tools/vectorcraft/patch_android_menus_v020.py builder
python3 android-port/tools/vectorcraft/patch_vc_icon_menu_v021.py builder
python3 android-port/tools/vectorcraft/patch_android_about_updates.py builder
# The builder replaces upstream android-activity and winit during the full APK build.
# Its native-activity 0.6.1 lacked classification() despite winit calling it.
# Safely resolve the Android API-29+ symbol at runtime; on API 28 return None.
python3 android-port/tools/vectorcraft/patch_android_native_classification.py builder
# VectorCraft v0.21's official egui-winit expects Storytold winit's
# ImeResetCompleted and reset_ime_with_request APIs; this builder's
# older vendored winit has neither. Preserve all custom touch/mouse
# code while adding exactly the upstream public IME interface.
python3 android-port/tools/vectorcraft/patch_android_winit_ime_v020.py builder
# The reference builder copies adapters/vectorcraft again during packaging.
# Patch THAT source, not only the compatibility check's temporary apps crate.
python3 - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0,"android-port/tools/vectorcraft")
from patch_android_adapter_v020 import patch_staged_source
manifest=Path("builder/source/vectorcraft/Cargo.toml").read_text()
path=Path("builder/adapters/vectorcraft/src/lib.rs")
path.write_text(patch_staged_source(manifest,path.read_text()))
print("PASS: v0.21 MIME filters and input hook fixed in builder-owned Android adapter")
PY
python3 android-port/tools/vectorcraft/patch_stability_v021.py builder
python3 android-port/tools/vectorcraft/patch_android24_startup_menu.py builder
python3 android-port/tools/vectorcraft/patch_android24_startup_menu.py builder --install-backend-hook
python3 android-port/tools/vectorcraft/patch_android25_reference_gestures.py builder
python3 android-port/tools/vectorcraft/patch_android25_reference_gestures.py builder --install-hook
python3 android-port/tools/vectorcraft/patch_android1_native_trackpad.py builder
python3 android-port/tools/vectorcraft/patch_android2_native_quit.py builder
python3 android-port/tools/vectorcraft/patch_android4_quit_trace.py builder
python3 android-port/tools/vectorcraft/patch_android5_first_pinch_menu.py builder
python3 android-port/tools/vectorcraft/patch_android6_touch_canvas.py builder
python3 android-port/tools/vectorcraft/patch_android7_trackpad_relaunch.py builder
python3 android-port/tools/vectorcraft/patch_v0241_android9_glass_pan_source.py builder --staged
python3 android-port/tools/vectorcraft/test_v0241_android9_glass_cursor.py --staged builder
python3 android-port/tools/vectorcraft/patch_android1_native_trackpad.py builder --install-hook
python3 android-port/tools/vectorcraft/patch_v0241_android9_glass_pan_source.py builder --install-hook
python3 -m py_compile android-port/tools/vectorcraft/patch_android9_ime_hover_menu.py
python3 android-port/tools/vectorcraft/patch_android8_wheel_touch.py builder
python3 android-port/tools/vectorcraft/patch_android8_ime_reset.py builder
python3 android-port/tools/vectorcraft/patch_android9_ime_hover_menu.py builder
# Run after Android.8 selected-text fallback; fail before NDK/ARM64 compile.
python3 android-port/tools/vectorcraft/patch_android10_imported_ai_text.py builder
python3 android-port/tools/vectorcraft/patch_android11_typing_trace.py builder
python3 android-port/tools/vectorcraft/patch_android11_pointer_retry.py builder
python3 android-port/tools/vectorcraft/patch_android12_relaunch_ime.py builder
python3 android-port/tools/vectorcraft/patch_android13_document_ime_fence.py builder
python3 android-port/tools/vectorcraft/patch_v0241_android7_physical_typing.py builder
python3 android-port/tools/vectorcraft/patch_v0241_android8_physical_text.py builder
python3 android-port/tools/vectorcraft/patch_v0241_android9_ctrlq_focus.py builder
# Android.10: Java reset bridge existed but winit/egui-winit never
# delivered the editor's ordered reset IDs. The builder copies
# these vendor paths into the app during packaging, so patch
# BOTH source vendors here, not just the temporary adapter.
python3 android-port/tools/vectorcraft/patch_android8_ime_reset.py builder --vendor
python3 android-port/tools/vectorcraft/patch_v0241_android10_ime_reset_delivery.py builder
python3 android-port/tools/vectorcraft/patch_v0241_android10_ime_reset_delivery.py builder --verify
grep -Fq 'VC_IME8 physical_text_application' builder/adapters/vectorcraft/java/com/artcraft/vectorcraft/VectorCraftActivity.java
VC_ANDROID8_STAGED=builder PYTHONPATH=android-port/tools/vectorcraft python3 android-port/tools/vectorcraft/test_v0241_android8_physical_text.py
VC_ANDROID13_STAGED=builder PYTHONPATH=android-port/tools/vectorcraft python3 android-port/tools/vectorcraft/test_android13_document_ime_fence.py
VC_ANDROID12_STAGED=builder PYTHONPATH=android-port/tools/vectorcraft python3 android-port/tools/vectorcraft/test_android12_relaunch_ime.py
VC_ANDROID11_STAGED=builder PYTHONPATH=android-port/tools/vectorcraft python3 android-port/tools/vectorcraft/test_android11_trace.py
# Cheap source-preflight for eight editable slots and SharedPreferences.
# Keep before ARM64 native compilation to conserve CI minutes.
python3 - <<'PY'
from pathlib import Path
wheel=Path("builder/adapters/vectorcraft/src/stylus_wheel.rs").read_text()
patch=Path("android-port/tools/vectorcraft/patch_android8_wheel_touch.py").read_text()
java=Path("builder/adapters/vectorcraft/java/com/artcraft/vectorcraft/VectorCraftActivity.java").read_text()
host=Path("builder/adapters/vectorcraft/src/lib.rs").read_text()
menus=Path("builder/source/vectorcraft/crates/ui-egui/src/menus/tree.rs").read_text()
# The tapped Vc icon is rendered by android_vc_menu in menus.rs,
# NOT by the upstream tree: verify the actual onscreen menu.
visible_menu=Path("builder/source/vectorcraft/crates/ui-egui/src/menus.rs").read_text()
commands=Path("builder/source/vectorcraft/crates/ui-egui/src/menus/run.rs").read_text()
assert "const DEFAULT_LAYOUT: [usize; 8] = [0, 1, 2, 3, 4, 5, 6, 7]" in wheel
assert "const COMMANDS: [&str; 12]" in wheel and "Restore Default" in wheel
assert 'ui.label("Wheel size")' in wheel
assert 'ui.label("Opacity")' in wheel
assert 'saved.push_str(&format!(",{},{}", self.size_percent, self.opacity_percent))' in wheel
assert 'values.len() == 8 || values.len() == 10' in wheel
assert 'self.size_percent = 84;' in wheel and 'self.opacity_percent = 78;' in wheel

assert "size_percent: 84, opacity_percent: 78" in wheel
assert 'Stylus Wheel — Default' in wheel
assert 'fn external_preview(&self, ctx: &Context)' in wheel
assert '.default_width(400.0)' in wheel
assert 'self.external_preview(&ctx);' in wheel
assert 'fn controls(' not in wheel
assert '.step_by(1.0)' in wheel
assert '.width(236.0)' in wheel
# Android.6 exact PhotoCraft-style parity while preserving Vc colors.
assert 'Stylus Wheel — Default' in wheel
assert 'format!("Slot {}", slot + 1)' in wheel
assert 'Existing' in wheel and 'selections swap positions.' in wheel
assert 'Color32::from_rgb(43, 43, 45)' in wheel
assert 'Color32::from_rgb(49, 49, 51)' in wheel
assert 'let width = screen.width().min(450.0).max(120.0);' in wheel
assert 'vec2(width, 38.0)' in wheel
assert 'egui::DragValue::new(&mut self.size_percent)' in wheel
assert 'egui::DragValue::new(&mut self.opacity_percent)' in wheel
assert 'self.size_percent = 84;' in wheel and 'self.opacity_percent = 78;' in wheel
assert 'fn external_preview(&self, ctx: &Context)' in wheel
assert wheel.count('self.paint_wheel(ui, rect, scale, highlighted);') == 2
assert 'Button::new("Done")' not in wheel

assert "self.layout[i]" in wheel and "set_layout_string" in wheel
assert "vcStylusGetLayout" in java and "vcStylusSetLayout" in java
assert "vc_stylus_get_layout" in host and "vc_stylus_set_layout" in host
assert 'sub("Stylus Wheel", vec![' in menus and 'stylusWheelCustomize" => 512' in commands
assert 'pub(crate) fn android_vc_menu(' in visible_menu
assert 'ui.menu_button("Stylus Wheel", |ui| {' in visible_menu
assert 'ui.checkbox(&mut wheel_enabled, "Stylus Wheel On").changed()' in visible_menu
assert 'clicked = Some(("android.vectorcraft.stylusWheel".into()' in visible_menu
assert 'ui.button("Customization").clicked()' in visible_menu
assert 'clicked = Some(("android.vectorcraft.stylusWheelCustomize".into()' in visible_menu
assert 'ANDROID_WHEEL_ENABLED.load(std::sync::atomic::Ordering::Acquire)' in visible_menu
assert "self.stylus_wheel.open_customizer(ui.ctx())" in host
assert "take_layout_change" in host and "take_layout_change" in wheel
assert "vc_stylus_native_take" in host
assert "patch_android8_ime_reset" in patch
# Verify opaque egui reset tokens use Option<T>: the upstream IdTypeMap
# remove_temp<T>() requires Default, which ImeResetId does not implement.
ime=Path("builder/source/vectorcraft/crates/ui-egui/src/ime.rs").read_text()
ime_bridge=Path("builder/adapters/vectorcraft/src/ime_bridge.rs").read_text()
assert "data.insert_temp(key, Some(request_id));" in ime
assert "remove_temp::<Option<egui::ImeResetId>>(key)" in ime
assert "get_temp::<Option<egui::ImeResetId>>(key).flatten()" in ime_bridge
assert "remove_temp::<Option<egui::ImeResetId>>(key)" in ime_bridge
assert "remove_temp::<egui::ImeResetId>" not in ime + ime_bridge
# Opened .ai text edit: active Type host and selected live text fallback.
live_text=Path("builder/source/vectorcraft/crates/tools/src/text.rs").read_text()
assert 'cx.selection.objects.iter().copied().find' in live_text
assert 'let text_id = h?.leaf' in live_text  # desktop unaffected
assert 'let top_hit_parent = h.as_ref()' in live_text
assert 'node.geometric_bounds()' in live_text
assert 'is_editable_with(&cx.doc.locked_artboards(), *id)' in live_text
assert 'if (imeWanted)' in java and 'imeView.requestFocus()' in java
# Touchscreen X/Y follows centroid only on canvas; trackpad unchanged.
canvas=Path("builder/source/vectorcraft/crates/ui-egui/src/canvas/input.rs").read_text()
assert 'if active { translated } else { egui::Vec2::ZERO }' in canvas
assert 'scroll = if early_pan != egui::Vec2::ZERO' in canvas
# Android.9 published canvas code unchanged; actual native glass pan
# arrives as a wheel and is source-tagged to the adapter.
assert '                -early_pan' not in canvas
assert 'vc_glass_pan_take()' in host
assert 'let gain = if vc_glass_canvas_pan { 1.15 } else { -1.15 };' in host
assert '#[cfg(target_os = "android")]\n    {\n        // This whole block is Android-only' in canvas
assert 'native_canvas_touch.map_or(egui::Vec2::ZERO, |t| t.translation_delta)' in canvas
assert 'scroll.y -= 2.0 * native_pan.y' not in canvas
# Android.9 original -1.15 gain is now a conditional. The staged
# native glass wheel must use +1.15 while trackpad keeps -1.15.
assert 'let gain = if vc_glass_canvas_pan { 1.15 } else { -1.15 };' in host
assert 'delta.x *= gain;' in host and 'delta.y *= gain;' in host
assert 'vc_glass_canvas_applied_note();' in host
# Android.9: imported .ai → close → new blank document must not
# inherit an asynchronous IME hide/reset from the previous document.
assert 'com.artcraft.vectorcraft.test' in Path("builder/lib/android_project.py").read_text() or 'com.artcraft.vectorcraft.test' in Path("builder/adapters/vectorcraft/src/lib.rs").read_text() or 'com.artcraft.vectorcraft.test' in Path("android-port/tools/vectorcraft/patch_test_package_v021.py").read_text()
assert 'vcImeFocusEpoch.incrementAndGet()' in java
assert 'vcDocumentChanged()' in java, "Missing vcDocumentChanged Java method"
assert 'imeEvents.clear();' in java, "Missing synchronous stale IME queue clear"
assert 'public boolean vcStylusHoverActive()' in java
assert 'setOnHoverListener((view, motion) -> {' in java
assert 'return false;' in java  # native pointer delivery not consumed
assert 'vc_last_doc_uid: Option<u64>' in host
assert 'self.bridge.vc_document_changed()' in host
assert 'self.ime.poll(ctx, raw);' in host
assert host.index('self.bridge.vc_document_changed()') < host.index('self.ime.poll(ctx, raw);')
assert 'vc_stylus_hovering()' in host
assert 'ui.menu_button("Stylus Wheel", |ui| {' in visible_menu
assert 'ui.checkbox(&mut wheel_enabled, "Stylus Wheel On")' in visible_menu
assert 'ui.button("Customization").clicked()' in visible_menu
assert 'sub("Stylus Wheel", vec![' in menus
assert 'getWindow().getDecorView().post(() -> {' in java
assert 'if (!imeWanted && imeView != null && imeView.hasFocus()) vcEndTypeEditing();' in java
print("PASS: Android.9 IME document-switch epoch, no stale SAF cleanup, passive stylus hover, nested Vc wheel menu")
print("PASS: Android.9 typing retained; native glass pan source tagged and canvas-only direction corrected")
print("PASS: editor-owned IME reset IDs use Default-safe Option storage; stale IDs remain guarded")
print("PASS: actual tapped Vc menu displays checked Stylus Wheel and Customize action; routes to host")
print("PASS: eight configurable wheel slots, safe actions, persisted settings and baseline wheel routing")
PY
python3 android-port/tools/vectorcraft/patch_v0241_android2.py builder
python3 android-port/tools/vectorcraft/test_v0241_android2.py builder
# Android.5 verified download + PackageInstaller are applied only
# after the preserved Android.4 wheel, keyboard and IME overlays.
python3 android-port/tools/vectorcraft/patch_v0241_android5_updater.py builder android-port
VC_ANDROID5_STAGED=builder python3 android-port/tools/vectorcraft/test_v0241_android5_updater.py
# Android.11 changes only disposable staged Java/Rust sources after all previous overlays.
# Fast idempotent source and IME preservation checks occur before ARM64 compilation.
python3 android-port/tools/vectorcraft/patch_v0241_android11_wheel_history.py builder
python3 android-port/tools/vectorcraft/test_v0241_android11_wheel_history.py builder
# PhotoCraft v0.23.1-android.5 uses an Android-native bottom app-icon
# Toast when manually checking updates. Preserve VectorCraft's
# verified downloader and secure PackageInstaller consent flow.
python3 android-port/tools/vectorcraft/patch_v0241_android11_photocraft_update_toast.py builder
python3 android-port/tools/vectorcraft/test_v0241_android11_photocraft_update_toast.py builder
# Android.13: cap heavyweight selection overlays on the Android UI thread.
# This modifies only the temporary builder's pinned v0.24.1 UI source.
python3 android-port/tools/vectorcraft/patch_v0241_android13_heavy_ai_performance.py builder
python3 android-port/tools/vectorcraft/test_v0241_android13_heavy_ai_performance.py builder
# Android.14: reuse the worker's owned frame bytes while panning.
python3 android-port/tools/vectorcraft/patch_v0241_android14_inplace_pan.py builder
python3 android-port/tools/vectorcraft/test_v0241_android14_inplace_pan.py builder
# Android.16: restore Android.14 as baseline and optimize only complex selection UI.
python3 android-port/tools/vectorcraft/patch_v0241_android16_heavy_selection_ui.py builder
python3 android-port/tools/vectorcraft/test_v0241_android16_heavy_selection_ui.py builder

# Android.3 Ctrl+Z: the real adapter must call document Undo once.
# This is checked before expensive native ARM64 compilation.
python3 - <<'PY'
from pathlib import Path
host=Path("builder/adapters/vectorcraft/src/lib.rs").read_text()
input=Path("builder/adapters/vectorcraft/src/android_modifiers.rs").read_text()
assert 'has_android_undo_chord(' in host
assert 'self.inner.run("edit.undo", serde_json::json!({}))' in host
assert 'consume_android_undo_chord(raw);' in host
assert 'pub fn has_android_undo_chord(' in input
assert 'pub fn consume_android_undo_chord(' in input
# The generated adapter is patched by earlier upstream overlays,
# which omit #[cfg(test)] modules. Source tests live in the owner
# module and are compiled explicitly by the behavioral-gates step.
owner_input=Path("android-port/adapters/vectorcraft/src/android_modifiers.rs").read_text()
assert 'fn ctrl_z_undo_chord_is_scoped_to_open_document_and_single_command()' in owner_input
assert 'fn ctrl_z_never_swallow_shift_redo_alt_plain_or_repeat()' in owner_input
print("PASS: Android.3 Ctrl+Z generated runtime handlers and owner tests")
PY

