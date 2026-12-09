#!/usr/bin/env python3
"""Exercise the actual builder's guarded patches and generator against a source checkout."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

root = Path(__file__).resolve().parents[1]
source = Path(sys.argv[1]).resolve()
script = (root / 'lib/build-common.sh').read_text()
workflow = (root / '.github/workflows/pdfcraft-candidate.yml').read_text()
assert 'tools/pdfcraft/pc_brand.py' in workflow, 'candidate does not stage the protected Android.10 Pc artwork'
assert '-appicon=tools/approved-branding/assets/PDFCraft.png' in workflow, 'candidate launcher icon is not the protected Pc artwork'
assert 'assets/pdfcraft/approved-icon.webp' not in workflow, 'candidate still overrides the protected launcher artwork'
# Regression guard: pinned upstream v0.19.0/v0.20.0 must receive the Android IME-reset
# winit overlay; a skipped guard compiled but failed at egui-winit previously.
assert '"\u0024{PDFCRAFT_REF:-}" == "v0.19.0"' in script
assert '"\u0024{PDFCRAFT_REF:-}" == "v0.20.0"' in script, 'v0.19 IME winit overlay was skipped by builder'
assert '"\u0024{PDFCRAFT_REF:-}" == "v0.22.0"' in script and '"\u0024{PDFCRAFT_REF:-}" == "v0.23.2"' in script, 'v0.22/v0.23.2 IME winit overlay was skipped by builder'
compat = (root / 'tools/pdfcraft/winit_v015_compat.py').read_text()
assert '"0.23.2"' in compat and "0dfcec0eb62fda5904137a63a6dd0c3d83295f45" in compat and "f5025284445ea19c35f746d96fc0b75468b3f560" in compat, 'v0.23.2 winit/egui immutable pins are not audited'
assert 'grep -qE' in script and '^name = "arboard"$' in script and '"$SRC/Cargo.lock"' in script, 'Cargo.lock arboard detection missing'
assert 'cp -a "$ROOT/vendor/arboard" "$SRC/vendor/arboard"' in script, 'Android arboard JNI vendor step missing'
assert 'arboard = { path = "vendor/arboard" }' in script, 'Android arboard path override missing'
clipboard_patch = (root / 'tools/pdfcraft/android_craft_platform_clipboard_patch.py').read_text()
compile(clipboard_patch, '<craft-platform-clipboard-patch>', 'exec')
assert 'PDFCRAFT_ANDROID_DCS' in clipboard_patch
assert 'PDFCRAFT_ANDROID_SAVE_AS_STACKED_FIELDS' in clipboard_patch
assert 'PDFCRAFT_ANDROID_SAVE_AS_CAD_STYLE' in clipboard_patch
assert 'widget.tint(craft_theme::Rgba::rgb(184, 38, 56))' in clipboard_patch
assert 'quiet && !button.android_dcs && !pdf_save_as' in clipboard_patch
assert 'PDFCRAFT_ANDROID_PALETTE_EMPTY_LAYOUT' in clipboard_patch
assert 'keys.push(Line::Heading)' in clipboard_patch
assert 'enabled: false, heading: true, separator: false' in clipboard_patch
assert 'ui.set_min_height(44.0)' in clipboard_patch
assert 'button.android_dcs && chorded' in clipboard_patch
assert 'Chord::plain(Key::Escape)' in clipboard_patch
assert '9888a585552d872ec94734daf064f96a0a25c41e' in clipboard_patch, 'craft-platform patch is not pinned to PDFCraft v0.23.2 lockfile revision'
assert 'not(any(target_os = "macos", target_os = "android"))' in clipboard_patch, 'Android is still selected into the Unix Wayland clipboard module'
assert 'mod android;' in clipboard_patch and 'use self::android as platform;' in clipboard_patch, 'Android clipboard adapter module is not selected'
assert 'handle.set_text(text.text.clone())' in clipboard_patch, 'Android clipboard adapter does not use JNI text clipboard'
assert 'wl_clipboard_rs::' not in clipboard_patch, 'Android adapter must not compile the Wayland clipboard module'
assert 'fn has(&mut self, mimes: &[&str]) -> bool' in clipboard_patch and 'target_os = "android"' in clipboard_patch, 'Android clipboard availability probe is missing'


blocks = re.findall(r"<<'PY'\n(.*?)\nPY", script, re.S)
patch = next(b for b in blocks if 'src, app, title =' in b)
generator = next(b for b in blocks if 'root, src_s, app, title,' in b)
for block in blocks:
    compile(block, '<builder>', 'exec')
with tempfile.TemporaryDirectory() as folder:
    dst = Path(folder) / 'source'
    shutil.copytree(source, dst, ignore=shutil.ignore_patterns('.git', 'target'))
    test_package = os.environ.get('PDFCRAFT_ANDROID_TEST_PACKAGE', 'com.artcraft.pdfcraft.v0232test2')
    # Rebuild the exact original Pc raster artwork used by protected Android.10.
    subprocess.run([sys.executable, str(root / 'tools/pdfcraft/pc_brand.py')], check=True)
    approved_icon = root / 'tools' / 'approved-branding' / 'assets' / 'PDFCraft.png'
    assert approved_icon.is_file(), 'protected Android.10 PDFCraft Pc launcher icon is missing'
    original_icon = (root / 'tools/pdfcraft/pc-icon.b64').read_text().strip()
    import base64
    assert approved_icon.read_bytes() == base64.b64decode(original_icon, validate=True)
    runner_script = Path(folder) / 'pdfcraft-adapter-runner.py'
    def run(code, *args):
        # The generated builder is larger than the OS per-argument limit. Store
        # the Python program in a temporary file and pass only its short path.
        runner_script.write_text(code)
        subprocess.run([sys.executable, str(runner_script), *map(str, args)], check=True,
                       env={**os.environ,
                            'PDFCRAFT_ANDROID_VERSION_NAME': os.environ.get('PDFCRAFT_ANDROID_VERSION_NAME', '0.23.2-android.1'),
                            'PDFCRAFT_ANDROID_TEST_PACKAGE': test_package})
    run(patch, dst, 'pdfcraft', 'PDFCraft')
    scanner = (dst / 'crates/engine/src/text_fonts.rs').read_text()
    assert 'PDFCRAFT_ANDROID_FONT_DIR' in scanner
    assert 'PathBuf::from(folder)' in scanner
    assert 'craft_font_catalog::font_dirs' in scanner or 'dirs.extend([home.join(".local/share/fonts"), home.join(".fonts")]);' in scanner
    before = scanner
    run(patch, dst, 'pdfcraft', 'PDFCraft')
    assert (dst / 'crates/engine/src/text_fonts.rs').read_text() == before
    run(generator, root, dst, 'pdfcraft', 'PDFCraft', '35', 'PDFCraft', test_package, str(approved_icon))
    android = dst / 'apps/pdfcraft-android'
    cargo = tomllib.loads((android / 'Cargo.toml').read_text())
    assert cargo['package']['version'] == os.environ.get('PDFCRAFT_ANDROID_VERSION_NAME', '0.23.2-android.1')
    assert cargo['dependencies']['egui-winit']['path'] == '../../vendor/egui-winit'
    assert cargo['dependencies']['sha2'] == '0.10'
    assert cargo['package']['metadata']['android']['assets'] == 'ocr-assets'
    assert cargo['package']['metadata']['android']['package'] == test_package
    for density in ('mdpi', 'hdpi', 'xhdpi', 'xxhdpi', 'xxxhdpi'):
        assert (android / 'res' / f'mipmap-{density}' / 'ic_launcher.png').is_file()
    if not (root / 'assets' / 'pdfcraft' / 'approved-foreground.png').is_file():
        assert not (android / 'res' / 'mipmap-anydpi-v26' / 'ic_launcher.xml').exists()
    native = (android / 'src/lib.rs').read_text()
    # PDFCraft v0.23.2 pins the storytold egui fork at 0.37.0; guard the public APIs
    # used by the generated Android shell and stylus wheel against API drift.
    assert 'self.inner.android_wheel_input_blocked(ctx)' in native
    assert 'ctx.egui_wants_keyboard_input()' not in native
    assert 'ctx.wants_keyboard_input()' not in native
    wheel_template = (root / 'templates/android/pdfcraft_stylus_wheel.rs').read_text()
    assert 'ctx.global_style().visuals.clone()' in wheel_template
    assert 'ctx.style().visuals.clone()' not in wheel_template
    assert '"mouse_pointer_2"' in wheel_template and '"undo", "redo"' in wheel_template and '"zoom_in"' in wheel_template
    assert '"mouse-pointer"' not in wheel_template and '"undo-2"' not in wheel_template and '"redo-2"' not in wheel_template and '"zoom-in"' not in wheel_template
    assert 'mod dcs_keys;' in native and 'dialog_keys: dcs_keys::DialogKeys' in native
    assert native.index('self.dialog_keys.route(') < native.index('self.handle_clipboard_shortcuts(raw)')
    assert cargo['package']['metadata']['android']['application']['activity'][0]['enable_on_back_invoked_callback'] is True
    assert 'modifiers: AndroidModifiers' in native
    assert 'mod pdfcraft_ocr;' in native
    assert 'fn finish_pdfcraft_android_activity(' in native
    assert 'finish_pdfcraft_android_activity(&exit_activity);' not in native
    assert 'jni_str!("pdfFinishNativeLoop")' in native
    assert native.count('finish_pdfcraft_android_activity(') == 2
    # eframe's on_exit signature is feature/version dependent (the optional
    # context type is not consistently exposed as eframe::glow::Context).
    # Verify the generated override and its lifecycle body, then let Cargo's
    # real target build type-check the exact trait signature.
    assert 'fn on_exit(' in native
    assert native.index('fn on_exit(') < native.index('let result = eframe::run_native(')
    assert 'self.persist_now();\n        finish_pdfcraft_android_activity(&self.app);' in native
    assert 'vm.attach_current_thread(' in native
    exit_helper = native.split('fn finish_pdfcraft_android_activity(', 1)[1].split('#[unsafe(no_mangle)]', 1)[0]
    assert 'run_on_java_main_thread' not in exit_helper
    # Stale singleTask intents must recreate rather than target a dead native loop.
    java_file = android / 'java' / 'com' / 'artcraft' / 'pdfcraft' / 'PdfCraftActivity.java'
    java_sources = list((android / 'java').rglob('*.java'))
    assert len(java_sources) == 1, java_sources
    java = java_sources[0].read_text()
    assert 'controller.show(WindowInsets.Type.navigationBars());' in java
    assert 'controller.hide(WindowInsets.Type.systemBars());' not in java
    assert 'View.SYSTEM_UI_FLAG_HIDE_NAVIGATION' not in java
    assert 'event.getKeyCode() == KeyEvent.KEYCODE_BACK' in java
    assert 'event.getFlags() & KeyEvent.FLAG_FALLBACK' in java and 'event.getScanCode() == 1' in java
    assert 'KEYBOARD_TYPE_ALPHABETIC' in java
    assert 'pdfPaletteIntercept(event)' in java
    assert 'pdfPaletteExchange' in java
    assert 'pdfPaletteDismissFromBack()' in java
    assert 'else pdfPaletteDismissFromBack();' in java
    assert 'dcs_keys::route_palette_escape(palette, raw)' in native
    assert 'android_activity::pdf_palette_native_exchange(open)' in (root/'templates/android/pdfcraft_mobile.rs').read_text()
    assert 'crate::pdf_palette_native_capture(code, scan, action, repeat, meta, flags)' in (root/'tools/pdfcraft/stylus_native_patch.py').read_text()
    assert 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' in java
    assert 'application/vnd.openxmlformats-officedocument.presentationml.presentation' in java
    assert 'application/rtf' in java
    assert 'self.pdf_mobile.palette_exchange(palette)' in native
    assert 'self.inner.palette_open = false;' in native
    assert 'PDFCRAFT_ANDROID_PALETTE_ESCAPE' in native
    if tomllib.loads((dst / 'Cargo.toml').read_text())['workspace']['package']['version'] == '0.23.2':
        export = (dst / 'crates/ui-egui/src/workflows/export_ui.rs').read_text()
        assert 'open_android_save_as' in export
        assert 'android_pdfcraft_filename' in export
        assert 'android_pdfcraft_filetype' in export
        assert 'ParamKind::text(name.clone())' in export
        assert 'ParamKind::choice(formats' in export
        assert 'Choose location' in export
        assert 'File format' in export
        assert 'dialog.roomy(true)' in export
        assert 'SizeLimits::new' in export
        assert 'alt_resets(false)' in export
        assert 'self.android_save_as_name.take()' in (dst / 'crates/ui-egui/src/editing/save.rs').read_text()
        assert 'android_name.unwrap_or(stem)' in (dst / 'crates/ui-egui/src/workflows/files.rs').read_text()
        assert 'app.save_active(ctx, crate::SaveTarget::As)' in export
        assert 'PickRequest::save("export.file")' in export
        assert 'PickRequest::folder("export.folder")' in export
        assert 'app.export_office_dialog(ctx, OfficeFormat::Docx)' in export
        assert 'target != app.active_ids().map(|(_, id)| id)' in export
    assert 'if (pdfKeyboardBack(event)) {' in java
    assert 'new android.window.OnBackAnimationCallback()' in java
    assert 'event.getTouchX() != 0f || event.getTouchY() != 0f' in java
    assert 'boolean commit = edgeGesture;' in java and 'if (commit) pdfMoveTaskToBackground();' in java
    assert 'android.os.Build.VERSION.SDK_INT < 34 && !pdfRecentKeyboardBack()' in java
    assert 'pdfBackCallback = this::pdfMoveTaskToBackground' not in java
    assert 'onBackCancelled()' in java and 'edgeGesture = false;' in java
    assert 'KeyEvent.KEYCODE_BACK && pdfKeyboardBack(event)' in java
    assert 'inner.android_attach_settings(dir);' in native
    assert 'inner.android_flush_settings();' in native
    assert 'self.attach_settings(store);' in (dst/'crates/ui-egui/src/app/prefs.rs').read_text()
    assert 'moveTaskToBack(true)' in java
    assert 'pdfRegisterBackCallback();' in java
    assert 'PDFCRAFT_ANDROID_DCS_PRE_IME' in java
    assert 'public boolean onKeyPreIme(int keyCode, KeyEvent event)' in java
    assert 'pdfDcsDownTime == event.getDownTime()' in java
    assert 'event.isFromSource(android.view.InputDevice.SOURCE_KEYBOARD)' in java
    assert 'if (pdfDcsSession >= 0L) return;' in java
    assert 'native_key.or(fallback_key)' in native
    assert 'unregisterOnBackInvokedCallback(pdfBackCallback)' in java
    assert 'runOnUiThread(this::applyImmersiveFullscreen)' in java
    background = java.split('private void pdfMoveTaskToBackground()', 1)[1].split('}', 1)[0]
    assert 'moveTaskToBack(true)' in background and 'finish' not in background
    assert 'uris.removeIf(uri -> !pdfIncomingUriAllowed(uri));' in java
    assert 'createDeviceProtectedStorageContext().getDataDir().getCanonicalFile()' in java
    assert java.index('uris.removeIf') < java.index('for (Uri uri : uris) persistPermission(uri, intent)')
    # Android.6: validate the generated Activity, not only the extension template.
    assert 'PDFCRAFT_ANDROID6_LIFECYCLE_TRACE' in java
    for callback in ('onPause', 'onStop', 'onDestroy'):
        assert java.count('protected void ' + callback + '()') == 1, callback
        assert 'pdfLifecycleTrace("' + callback + ':before")' in java, callback
        assert 'pdfLifecycleTrace("' + callback + ':after")' in java, callback
    assert 'android.util.Log.i("PDFCraftLifecycle"' in java
    assert 'android.os.Process.myPid()' in java
    assert 'PDFCRAFT_ANDROID_RELAUNCH_STALE_INTENT' in java
    assert 'if (pdfNativeLoopFinished)' in java
    assert 'recreate();' in java
    assert 'public void pdfFinishNativeLoop()' in java
    # Android.7 targeted fix: never remove the task while an Activity relaunch races.
    assert 'finishAndRemoveTask();' not in java
    assert 'pdfLifecycleTrace("finish:before")' in java
    assert 'finish();' in java
    assert 'pdfNativeLoopFinished = true;' in java
    assert 'PDFCRAFT_ANDROID4_LIFECYCLE_HANDOFF' in java
    assert 'runOnUiThread(finishNativeActivity);' in java
    assert 'std::process::exit(' not in native
    assert 'PDFCRAFT_ANDROID4_SYNC_EXIT_JNI' in (root/'lib/build-common.sh').read_text()
    assert 'tools/pdfcraft/android_native_exit_patch.py' in (root/'lib/build-common.sh').read_text()
    assert native.index('pdfcraft_ocr::initialize(&android_app);') < native.index('let saf_bridge = saf::Bridge::new(&android_app);')
    assert (android / 'src/pdfcraft_ocr.rs').is_file()
    assert 'android_input_patch' in (root/'tools/pdfcraft/winit_v015_compat.py').read_text()
    assert 'ctrl_shortcuts_without_separate_modifier_key_event' in (root/'templates/android/pdfcraft_modifiers.rs').read_text()
    assert 'shell.pdf_mobile.set_renderer(description)' in native
    assert 'egui_winit::pdfcraft_adaptive_cursor::set_activity(app.activity_as_ptr() as usize);' in native
    assert 'egui_winit::pdfcraft_adaptive_cursor::apply(ui.ctx().output(|o| o.cursor_icon));' in native
    assert 'PDFCRAFT_ANDROID_POST_UI_CURSOR_FALLBACK' in (root / 'lib/build-common.sh').read_text()
    assert 'self.pdf_mobile.dialog(ui.ctx(), self.inner.android_home_input_snapshot());' in native
    assert 'self.pdf_mobile.observe_raw_input(raw);' in native
    assert 'self.pdf_mobile.handle_menu(self.inner.take_android_tools_request())' in native
    assert 'self.pdf_mobile.take_open_picker_request() { self.inner.open_dialog(); }' in native
    assert 'self.pdf_mobile.dialog(ui.ctx(), self.inner.android_home_input_snapshot());' in native
    assert 'renderer: eframe::Renderer::Wgpu' in native
    assert 'Hardware GPU reported' in native
    assert 'Software CPU adapter reported' in native
    assert 'PDF pages: hayro CPU rasterization' in native
    mobile = (root / 'templates/android/pdfcraft_mobile.rs').read_text()
    home = (dst / 'crates/ui-egui/src/home.rs').read_text()
    assert 'PDFCRAFT_ANDROID_HOME_INPUT_DIAGNOSTICS' in home
    assert 'android_home_input_snapshot' in home
    assert 'PDFCRAFT_HOME_OPEN_DISPATCHES' in home
    assert 'Home tile activations:' in mobile
    assert 'open_picker_requested' in mobile
    assert 'take_open_picker_request' in mobile
    assert 'Test Open PDF picker' in (dst / 'crates/ui-egui/src/menus.rs').read_text()
    assert 'GPU info' in mobile
    assert 'gpu_details_open' in mobile
    assert 'self.gpu_details_open = !self.gpu_details_open' in mobile
    assert 'ui.label(&self.renderer)' in mobile
    assert 'if self.inner.android_tools_visible() {' in native
    assert native.index('self.pdf_mobile.toolbar(ui)') < native.index('self.inner.ui(ui, frame)')
    assert 'inner.set_android_tools_visible(pdf_mobile.toolbar_shown());' in native
    assert 'self.pdf_mobile.sync_toolbar_preference(self.inner.android_tools_visible());' in native
    menu = (dst / 'crates/ui-egui/src/menus.rs').read_text()
    canvas = (dst / 'crates/ui-egui/src/canvas.rs').read_text()
    app = (dst / 'crates/ui-egui/src/app.rs').read_text()
    version = tomllib.loads((dst / 'Cargo.toml').read_text())['workspace']['package']['version']
    if version == '0.23.2':
        # PageView in craft-ui owns the canvas press; no legacy egui ScrollArea
        # exists. Gesture translation stays in the isolated Android winit adapter.
        assert 'PageView::new(tl!("Pages")' in canvas and '.navigation(navigation)' in canvas
        assert 'egui::ScrollArea' not in canvas and 'DragScroll::' not in canvas
        gesture = (root/'tools/pdfcraft/android_input_patch.py').read_text()
        onefinger = (root/'tools/pdfcraft/android_onefinger_patch.py').read_text()
        trackpad = (root/'tools/pdfcraft/android_trackpad_patch.py').read_text()
        assert 'WindowEvent::PanGesture' in gesture
        assert 'PDFCRAFT_ANDROID_ONE_FINGER_NAVIGATION' in onefinger
        assert 'PdfTouchMode::SinglePan' in onefinger and 'PdfTouchMode::SingleSelect' in onefinger
        assert 'std::time::Duration::from_millis(300)' in onefinger
        assert 'finger_primary' not in gesture, 'do not convert finger touches into mouse clicks'
        assert 'PDFCRAFT_ANDROID_RUNTIME_BOOTSTRAP' in app
        assert 'Self::install_android_runtime(ctx)' in app
        assert 'PDFCRAFT_ANDROID_WHEEL_ICON_API' in (dst / 'crates/ui-egui/src/lib.rs').read_text()
        assert 'android_wheel_icon' in wheel_template and 'ICON_GLYPHS' not in wheel_template
        assert 'MotionAction::Down' in gesture and 'MotionAction::Up | MotionAction::Cancel' in gesture
        assert 'PDFCRAFT_ANDROID_TRACKPAD_SCROLL_LOCK' in trackpad
    else:
        assert 'PDFCRAFT_ANDROID_SELECT_TOUCH_NOT_SCROLL' in canvas
        assert 'PDFCRAFT_ANDROID_BARE_TOOL_KEYS' in app
        keys = (dst / 'crates/ui-egui/src/app/keys.rs').read_text()
        prompt = (dst / 'crates/ui-egui/src/dialogs/prompts.rs').read_text()
        assert 'ARTCRAFT_ANDROID_DCS' in prompt
        assert 'PDFCRAFT_ANDROID_DCS_MODAL_FALLBACK' in prompt
        assert 'egui::ImeEvent::Commit(text)' in prompt
        assert 'PDFCRAFT_ANDROID_REPEAT_VH' in keys
        assert 'PDFCRAFT_ANDROID_VH_EVENT_FALLBACK' in keys
        assert 'event::WindowEvent::PanGesture' in (root/'tools/pdfcraft/android_input_patch.py').read_text()
        assert 'ARTCRAFT_ANDROID_REPEAT_TOOL_KEYS' in keys
        assert 'pdfcraft-touch-select-hint' not in canvas
        assert 'Touch: swipe to scroll' not in canvas
        assert 'PDFCRAFT_ANDROID_TOUCH_HINT_REMOVED' in (root / 'tools/pdfcraft/android_interaction_patch.py').read_text()
        # Android.8 deliberately removes the duplicate H/V command consumer.
        assert 'self.android_bare_tool_keys(ctx);' not in app
        assert 'ARTCRAFT_ANDROID_REPEAT_KEYS' in app
        assert 'QuickTool::Hand' in app and 'Key::H' in app and 'QuickTool::Select' in app
    if tomllib.loads((dst / 'Cargo.toml').read_text())['workspace']['package']['version'] == '0.23.2':
        commands = (dst / 'crates/ui-egui/src/commands.rs').read_text()
        assert 'PDFCRAFT_ANDROID_V0232_MENU' in menu
        assert 'PDFCRAFT_ANDROID_PC_APPEARANCE' in menu
        assert 'PDFCRAFT_ANDROID_DECKCRAFT_APP_UPDATES' in menu
        assert 'pub(crate) const ANDROID_TOOLS: &str = "view.android_tools";' in menu
        assert 'view.push(self.menu_item(ANDROID_TOOLS, None, mac));' in menu
        assert 'crate::menus::ANDROID_TOOLS => crate::menus::toggle_android_tools_visible()' in commands
        assert 'pub(crate) fn toggle_android_tools_visible()' in menu
        assert 'pub fn android_wheel_action(&mut self, ctx: &egui::Context' in commands
    else:
        assert 'ARTCRAFT_ANDROID_TOOLS_VISIBLE' in menu
        assert 'PDFCRAFT_ANDROID_PC_APPEARANCE' in menu
        assert 'ui.menu_button("Appearance", |ui|' in menu
        assert 'self.set_theme_preference(preference)' in menu
    comments_input_path = dst / 'crates/ui-egui/src/tools/comments/input.rs'
    comments_state_path = dst / 'crates/ui-egui/src/tools/comments/state.rs'
    comments_input = comments_input_path.read_text() if comments_input_path.is_file() else ''
    comments_state = comments_state_path.read_text() if comments_state_path.is_file() else ''
    if tomllib.loads((dst / 'Cargo.toml').read_text())['workspace']['package']['version'] == '0.23.2':
        # v0.23.2 moved comment interaction into tool/bridge/composer modules;
        # the legacy input.rs file is gone. Do not inject old pressure hooks.
        assert not comments_input_path.exists()
        assert comments_state_path.is_file()
        assert 'PDFCRAFT_ANDROID_INK_PRESSURE_CAPTURE' not in comments_input
        assert 'PDFCRAFT_ANDROID_INK_PRESSURE_STATE' not in comments_state
        assert 'PDFCRAFT_ANDROID_INK_PRESSURE_COMMIT' not in comments_input
    else:
        assert 'PDFCRAFT_ANDROID_INK_PRESSURE_CAPTURE' in comments_input
        assert 'PDFCRAFT_ANDROID_INK_PRESSURE_STATE' in comments_state
        assert 'PDFCRAFT_ANDROID_INK_PRESSURE_COMMIT' in comments_input
        assert 'PDFCRAFT_ANDROID4_LOW_LATENCY_INK' in comments_input
    assert 'PDFCRAFT_ANDROID_HONOR_FINGER_MOUSE' in (root / 'tools/pdfcraft/android_trackpad_patch.py').read_text()
    assert 'pub fn android_tools_visible(&self) -> bool' in menu
    assert 'pub fn set_android_tools_visible(&self, visible: bool)' in menu
    assert 'view.push(self.menu_item(ANDROID_TOOLS, None, false))' in menu or 'view.push(self.menu_item(ANDROID_TOOLS, None, mac))' in menu
    assert 'PDFCRAFT_ANDROID_HELP_REQUEST' in menu
    assert 'PDFCRAFT_ANDROID_ICON_MENU' in menu
    assert 'crate::android_approved_brand::paint(ui.ctx(), ui.painter(), rect.shrink(2.0))' in menu
    brand_module = (dst / 'crates/ui-egui/src/android_approved_brand.rs').read_text()
    assert 'PDFCRAFT_ANDROID_APPROVED_PC_BRAND' in brand_module
    assert 'image::load_from_memory(include_bytes!("android_pc_icon.png"))' in brand_module
    assert (dst / 'crates/ui-egui/src/android_pc_icon.png').read_bytes() == base64.b64decode(original_icon, validate=True)
    ui_cargo = (dst / 'crates/ui-egui/Cargo.toml').read_text()
    assert 'image = { version = "0.25", default-features = false, features = ["png"] }' in ui_cargo
    assert 'mod android_approved_brand;' in (dst / 'crates/ui-egui/src/lib.rs').read_text()
    assert '"Import Fonts…"' in menu and '"Check for Updates…"' in menu
    assert '"Automatic update check…"' not in menu
    assert 'PDFCRAFT_ANDROID_DECKCRAFT_APP_UPDATES' in menu
    assert 'ui.menu_button("App Updates", |ui|' in menu
    assert '"✓  Toggle Update Check at Startup"' in menu
    assert '"    Toggle Update Check at Startup"' in menu
    assert 'egui::Id::new("pdfcraft.android.startup.enabled")' in menu
    assert '"About PDFCraft"' in menu
    assert '"Trackpad diagnostics…"' not in menu
    assert '"GPU diagnostics…"' not in menu
    assert '"android.import_fonts"' not in menu
    assert 'PDFCRAFT_ANDROID_BIDIRECTIONAL_PINCH' in (root / 'tools/pdfcraft/android_input_patch.py').read_text()
    assert 'PDFCRAFT_ANDROID_TRACKPAD_PINCH' in (root / 'tools/pdfcraft/android_trackpad_patch.py').read_text()
    assert 'PDFCRAFT_ANDROID_PRECISE_TRACKPAD_SCROLL' in (root / 'tools/pdfcraft/android_trackpad_patch.py').read_text()
    assert 'PDFCRAFT_ANDROID_GESTURE_AXES_34' in (root / 'tools/pdfcraft/android_trackpad_patch.py').read_text()
    assert 'PDFCRAFT_ANDROID_TRACKPAD_SCROLL_LOCK' in (root / 'tools/pdfcraft/android_trackpad_patch.py').read_text()
    assert 'PDFCRAFT_ANDROID_TRACKPAD_PHASED_SCROLL' in (root / 'tools/pdfcraft/android_trackpad_patch.py').read_text()
    assert 'PDFCRAFT_ANDROID4_TRACKPAD_NO_BUTTON_NO_CLICK' in (root / 'tools/pdfcraft/android_trackpad_patch.py').read_text()
    assert 'ANDROID_TOOLS => Some(ARTCRAFT_ANDROID_TOOLS_VISIBLE.load(' in menu or 'crate::menus::ANDROID_TOOLS => crate::menus::toggle_android_tools_visible()' in (dst / 'crates/ui-egui/src/commands.rs').read_text()
    # The optional View toolbar and the separately approved stable Help dialog
    # are different interfaces. The Help dialog legitimately retains fonts_open.
    assert 'pub fn handle_menu(&mut self, action: u8)' in mobile
    assert 'self.do_update_check();' in mobile and 'self.gpu_details_open = true;' in mobile
    assert 'PDFCRAFT_ANDROID_EGUI_SCROLL_DIAGNOSTICS' in mobile
    assert 'egui::Event::MouseWheel { unit, delta, .. }' in mobile
    assert 'egui::Event::Zoom(factor)' in mobile
    assert 'read_trackpad_status' in mobile
    assert '"Adaptive cursor diagnostics"' in mobile
    assert 'PDFCRAFT_ANDROID_CURSOR_OUTPUT_DIAGNOSTICS' in mobile
    assert 'i.pointer.latest_pos()' in mobile
    assert 'ui.ctx().output(|o| o.cursor_icon)' in mobile
    assert '"Android cursor requests: {}"' in mobile
    assert 'pub fn dialog(&mut self, ctx: &egui::Context, home_input: (u64, u64, u64))' in mobile
    assert 'panel_open: bool' in mobile and 'fonts_open: bool' in mobile
    assert 'toolbar_shown: false' in mobile
    mobile_toolbar = mobile.split('    pub fn toolbar(&mut self, parent: &mut egui::Ui) -> bool', 1)[1].split('    pub fn handle_menu(&mut self, action: u8)', 1)[0]
    # Optional toolbar controls remain visible whenever the user opens it,
    # while the published Help dialog remains available without that toolbar.
    for label in ('Import Font…', 'Choose Shared Font Folder…', 'Refresh Font Folder'):
        assert 'ui.button("' + label + '")' in mobile_toolbar
    assert 'fonts_open' not in mobile_toolbar
    assert 'ui.button("Hide panel")' in mobile_toolbar
    # PDFCraft light theme sets dark text, so a transparent group drew black
    # system surface behind it. The panel MUST paint its own dynamic theme fill.
    assert 'egui::Frame::group(parent.style())' in mobile_toolbar
    assert '.fill(parent.visuals().panel_fill)' in mobile_toolbar
    assert 'ui.set_min_width((available_width - 14.0).max(0.0))' in mobile_toolbar
    assert 'parent.group(|ui|' not in mobile_toolbar
    assert 'pub fn toolbar(&mut self, parent: &mut egui::Ui) -> bool' in mobile
    assert 'pub fn sync_toolbar_preference(&mut self, visible: bool)' in mobile
    assert 'egui::Panel::bottom("pdfcraft_android_tools")' not in mobile_toolbar
    assert mobile_toolbar.index('ui.button("Import Font…")') < mobile_toolbar.index('ui.button("Check updates")')
    assert 'take_android_update_request()' in native
    assert 'self.pdf_mobile.do_update_check()' in native
    assert 'ANDROID_UPDATE_REQUEST' in (dst / 'crates/ui-egui/src/platform/updates.rs').read_text()
    # Updater must search beyond page 1 of the multi-app release feed.
    bridge = (root / 'templates/android/pdfcraft_mobile_java.txt').read_text()
    assert 'releases?per_page=100&page=' in bridge
    assert 'PDF_RELEASES_MAX_PAGES = 3' in bridge
    assert 'pdfToolbarVisible()' in bridge and 'pdfSetToolbarVisible(boolean visible)' in bridge
    assert 'PDF_TOOLBAR_VISIBILITY_PREF' in bridge
    assert 'PDFCRAFT_ANDROID_ACTIVITY_CLEANUP' in bridge
    assert 'pdfBackground.shutdownNow();' in bridge
    assert 'protected void onDestroy()' in bridge
    assert 'PDFCRAFT_ANDROID_TRACKPAD_DIAGNOSTICS' in bridge
    assert 'public boolean dispatchGenericMotionEvent(android.view.MotionEvent event)' in bridge
    assert 'return super.dispatchGenericMotionEvent(event)' in bridge
    assert 'event.getAxisValue(50)' in bridge and 'event.getAxisValue(51)' in bridge
    assert 'PDFCRAFT_ANDROID_CURSOR_FEEDBACK' in bridge
    assert 'status.put("cursorRequests", pdfCursorRequests.get())' in bridge
    assert 'status.put("cursorApplied", pdfCursorApplied.get())' in bridge
    assert 'public String pdfTrackpadStatus()' in bridge
    assert 'public void pdfApplyAdaptiveCursor(int type)' in bridge
    assert 'PDF_FONT_SCAN_MAX_BYTES = 4L * 1024 * 1024 * 1024' in bridge
    assert 'PDF_FONT_SCAN_MAX_FILES = 5000' in bridge
    assert 'PDF_FONT_SCAN_MAX_FOLDERS = 10000' in bridge
    assert 'pdfCopyFont(font, name, scanBytes)' in bridge
    assert 'PDF_RELEASES_API + page' in bridge
    assert 'if (conn != null) conn.disconnect();' in bridge
    assert 'PDFCraft-v' in bridge and '-arm64-release.apk' in bridge
    assert 'pdfCompareVersions(latest, installed) > 0' in bridge
    # The version shown in Updates and About must come from PackageManager,
    # never from the former 0.19.0-android.3 test candidate.
    assert 'public String pdfInstalledBuildInfo()' in bridge
    assert 'getPackageManager().getPackageInfo(getPackageName(), 0)' in bridge
    assert 'PDFCRAFT_ANDROID_RUNTIME_BUILD_IDENTITY' in bridge
    assert 'boolean standardPackage = "com.artcraft.pdfcraft".equals(getPackageName())' in bridge
    assert 'if (standardPackage) {' in bridge
    assert 'Separate PDFCraft test package: ' in bridge
    assert 'read_installed_build_info()' in mobile
    assert 'jni_str!("pdfInstalledBuildInfo")' in mobile
    assert 'Installed: PDFCraft {} ({package_type})' in mobile
    assert 'Version {}' in mobile
    assert 'Android package: {}' in mobile
    assert '0.19.0-android.3' not in mobile
    assert 'Temporary signing — not a production release' not in mobile
    # Generated Java Activity must contain the exact runtime metadata bridge.
    assert 'public String pdfInstalledBuildInfo()' in java
    # PhotoCraft-style native Android Toast feedback: routine checks must
    # never open the modal, while a new stable release retains Download/Install.
    assert 'enum Action { ImportFont, SelectFolder, RefreshFonts, CheckUpdates { manual: bool } }' in mobile
    assert 'jni_str!("pdfCheckForUpdates"), jni_sig!("(Z)V")' in mobile
    assert 'self.check_updates(true);' in mobile
    assert 'if self.startup_check { self.check_updates(false); }' in mobile
    assert 'self.updates_open = false;' in mobile.split('fn check_updates(&mut self, manual: bool)', 1)[1].split('pub fn poll(', 1)[0]
    assert 'if self.update_asset_url.is_some() {' in mobile
    assert 'self.updates_open = true;' in mobile.split('if self.update_asset_url.is_some() {', 1)[1]
    assert 'public void pdfCheckForUpdates(boolean manual)' in bridge
    assert 'private void pdfUpdateToast(String message)' in bridge
    assert 'android.widget.Toast.makeText(this, message, android.widget.Toast.LENGTH_LONG).show()' in bridge
    assert 'if (manual) pdfUpdateToast("Checking for PDFCraft updates…");' in bridge
    assert 'PDFCraft is up to date (' in bridge
    assert "Couldn't check PDFCraft updates:" in bridge
    assert 'public void pdfCheckForUpdates(boolean manual)' in java
    assert 'android.widget.Toast.makeText(this, message, android.widget.Toast.LENGTH_LONG).show()' in java
    # PDFCraft Android browser-only update path, tested after Play Protect permission isolation.
    assert 'View GitHub release' in mobile and 'View release' in mobile
    assert 'egui::Button::new("Download APK")' in mobile
    assert 'Install downloaded APK' not in mobile
    assert 'self.install_download()' not in mobile
    assert 'self.download_update(' in mobile
    assert 'jni_str!("pdfOpenReleasePage")' in mobile
    assert 'In-app APK installation is disabled.' in java
    assert 'PackageInstaller' not in java
    # On fresh installations startup checks default OFF; an existing ON
    # preference remains ON. Toggling gives a native bottom Toast.
    assert 'mobile.read_startup_setting().unwrap_or(false)' in mobile
    assert 'startup_check: false, first_frame: true' in mobile
    assert 'egui::Id::new("pdfcraft.android.startup.enabled"), self.startup_check' in mobile
    assert 'let enabled = !self.startup_check;' in mobile
    assert 'match self.save_startup_setting(enabled)' in mobile
    assert 'getBoolean(PDF_STARTUP_UPDATE_PREF, false)' in bridge
    assert 'pdfUpdateToast("PDFCraft update checks at startup: " + (enabled ? "ON" : "OFF"))' in bridge
    assert 'if self.startup_check { self.check_updates(false); }' in mobile
    # PDFCraft v0.23.2 moved the sidebar from egui ScrollArea to craft-ui Stack/Panel.
    # Keep the guarded adapter aligned with that upstream implementation and fail closed on drift.
    if version == "0.23.2":
        tools_ui = (dst / "crates/ui-egui/src/panels/tools.rs").read_text()
        all_tools_ui = (dst / "crates/ui-egui/src/panels/all_tools_ui.rs").read_text()
        assert tools_ui.count("Stack::new().fill().scroll(Scroll::vertical()).show(ui, |ui, _| all_tools_body(app, ui));") == 1
        assert "pdfcraft_tools_scroll_area" not in tools_ui
        assert "egui::ScrollArea" not in tools_ui and "egui::ScrollArea" not in all_tools_ui
        assert 'Panel::new(tl!("All tools").to_owned())' in all_tools_ui
print('PASS: embedded Python syntax, guarded patches, idempotence, Android generator, identity/version and Help bridge')
