#!/usr/bin/env python3
"""FilmCraft-only generated Android shell overlay; refuses unexpected templates.

No shared templates, official source, keystores or other apps are mutated.
Run only for APP=filmcraft after the generic launcher has been generated.
"""
from __future__ import annotations

import argparse
from pathlib import Path


def require_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    if source.count(old) != 1:
        raise RuntimeError(f"{label}: expected one stable source anchor, found {source.count(old)}")
    return source.replace(old, new, 1)


LEGACY_EGUI_ANDROID_ACTIVITY = '    egui_winit::android_activity::set_activity(android_app.activity_as_ptr());'
DIRECT_ANDROID_ACTIVITY = '    // FilmCraft v0.19: AndroidApp is passed directly to the launcher.'

def remove_legacy_activity_registration(rust: str) -> str:
    """Remove Android-activity setter available only in stale egui-winit 0.36 fork.

    Current egui-winit 0.37 lacks this registry; app shell still uses the
    owned AndroidApp directly for SAF, IME, JNI and clipboard.
    Fail closed if the generated launcher changes or duplicates this call.
    """
    return require_once(
        rust, LEGACY_EGUI_ANDROID_ACTIVITY, DIRECT_ANDROID_ACTIVITY,
        "Legacy egui-winit Android Activity registration",
    )

def patch_text(rust: str, java: str, manifest: str, java_overlay: str) -> tuple[str, str, str]:
    if 'struct AndroidShell {' not in rust or 'fn android_main(' not in rust:
        raise RuntimeError("Refusing to patch an unknown FilmCraft Android launcher")
    if 'public final class FilmCraftActivity extends GameActivity' not in java:
        raise RuntimeError("Expected FilmCraft's own SAF/IME Java activity")
    if "package com.artcraft.filmcraft.candidate_v0211a9;" not in java:
        raise RuntimeError("Generated FilmCraft Java package differs from the isolated candidate")
    if "com.artcraft.filmcraft.test" in java_overlay or "com.artcraft.filmcraft.candidate_v0211a9" not in java_overlay:
        raise RuntimeError("FilmCraft updater overlay does not recognize the candidate package")
    for bridge in ('safRequestOpen(', 'safRequestSave(', 'imeShow(', 'imeHide('):
        if bridge not in java:
            raise RuntimeError(f"FilmCraft SAF/IME bridge is missing: {bridge}")
    if 'package = "com.artcraft.filmcraft.candidate_v0211a9"' not in manifest:
        raise RuntimeError("FilmCraft package identity differs; inspect before porting features")
    if 'java_sources = "java"' not in manifest:
        raise RuntimeError("FilmCraft Java SAF bridge is missing")

    # v0.19's matching storyTold egui-winit 0.37 does not export the older
    # builder's android_activity registry. Avoid a stale E0433 at link stage.
    rust = remove_legacy_activity_registration(rust)
    # v0.21 uses craft-ui's runtime for dock theme, focus and commands.
    # Initialize the supported single-window NoWindows host before first input.
    rust = require_once(rust, "Box::new(move |_cc| Ok(Box::new(shell)))", "Box::new(move |cc| {\n            filmcraft_ui_egui::framework::install_headless(&cc.egui_ctx);\n            filmcraft_stylus_wheel::install_hover_wake(&cc.egui_ctx);\n            Ok(Box::new(shell))\n        })", "Initialize FilmCraft shared runtime")
    rust = require_once(rust, "        self.inner.raw_input_hook(ctx, raw);", "        if self.inner.android_unsaved_dcs_active() {\n            // Keep modal keys and IME commits out of the editor, before the shared UI runtime sees them.\n            let mut action: Option<u8> = None;\n            raw.events.retain(|event| match event {\n                egui::Event::Key { key, pressed, repeat, modifiers, .. } => {\n                    let code = match key {\n                        egui::Key::D => 1, egui::Key::C | egui::Key::Escape => 2,\n                        egui::Key::S => 3, _ => 0,\n                    };\n                    if code != 0 && *pressed && !*repeat && !modifiers.any() && action.is_none() {\n                        action = Some(code);\n                    }\n                    false\n                }\n                egui::Event::Text(_) | egui::Event::Ime(_) | egui::Event::Copy\n                | egui::Event::Cut | egui::Event::Paste(_) => false,\n                _ => true,\n            });\n            if let Some(action) = action {\n                ctx.data_mut(|d| d.insert_temp(egui::Id::new(\"filmcraft.unsaved.dcs\"), action));\n            }\n            ctx.memory_mut(|m| {\n                if let Some(focus) = m.focused() { m.surrender_focus(focus); }\n            });\n        }\n        self.inner.raw_input_hook(ctx, raw);", "Isolate unsaved modal raw keyboard input")

    # A disposable candidate can verify downloads, but may not install updates.
    # Do not request the production-only package installer privilege.
    if 'name = "android.permission.REQUEST_INSTALL_PACKAGES"' in manifest:
        raise RuntimeError("Test package must not request installation privilege")
    rust = require_once(rust, '        self.inner.ui(ui, frame);', '        self.inner.ui(ui, frame);\n        if android_escape && self.inner.dialog.is_none() && !egui::Popup::is_any_open(ui.ctx())\n            && ui.ctx().text_edit_focused() {\n            ui.memory_mut(|m| {\n                if let Some(focus) = m.focused() { m.surrender_focus(focus); }\n            });\n        }\n', "Release Android field focus")
    rust = require_once(rust, '        self.handle_clipboard_shortcuts(raw);', '        self.handle_clipboard_shortcuts(raw);\n        // Capture Escape before egui focus traversal or widget consumption.\n        // Some Android tablet keyboards report their Esc key as BrowserBack.\n        // Normalize the keyboard event before egui and app text-edit guards.\n        for event in &mut raw.events {\n            if let egui::Event::Key { key, physical_key, modifiers, .. } = event {\n                if *key == egui::Key::BrowserBack && !modifiers.any() {\n                    *key = egui::Key::Escape;\n                    *physical_key = Some(egui::Key::Escape);\n                }\n            }\n        }\n        if raw.events.iter().any(|event| matches!(event,\n            egui::Event::Key { key: egui::Key::Escape, pressed: true, repeat: false, modifiers, .. }\n                if !modifiers.any())) {\n            ctx.data_mut(|d| d.insert_temp(egui::Id::new("artcraft.exit_typing"), true));\n        }\n', 'Capture Android Escape')
    rust = require_once(rust, '        system_fonts::install_system_fonts(ui.ctx());', '        let android_escape = ui.ctx().data_mut(|d|\n            d.remove_temp::<bool>(egui::Id::new("artcraft.exit_typing"))).unwrap_or(false);\n        if android_escape && self.inner.dialog.is_none()\n            && !egui::Popup::is_any_open(ui.ctx()) && self.inner.ui.gfx_edit.is_some()\n            && ui.memory(|m| m.focused().is_none_or(|id| id == egui::Id::new("gfx-text-edit"))) {\n            // Same editing-state cleanup as the monitor\'s end_edit; keep layer selection.\n            self.inner.ui.gfx_edit = None;\n            ui.memory_mut(|m| m.surrender_focus(egui::Id::new("gfx-text-edit")));\n            ui.input_mut(|i| i.consume_key(egui::Modifiers::NONE, egui::Key::Escape));\n        }\n        system_fonts::install_system_fonts(ui.ctx());', 'End Android text edit')
    rust = require_once(
        rust, 'mod system_fonts;', 'mod system_fonts;\nmod filmcraft_features;',
        "Rust feature module")
    rust = require_once(
        rust, '    probe: InputProbe,',
        '    probe: InputProbe,\n    features: filmcraft_features::FilmcraftFeatures,',
        "Feature shell field")
    rust = require_once(
        rust, 'let ime = ime_bridge::ime::ImeBridge::new(&app);',
        'let ime = ime_bridge::ime::ImeBridge::new(&app);\n'
        '        let fc_features = filmcraft_features::FilmcraftFeatures::new(&app);',
        "Feature shell constructor")
    rust = require_once(
        rust, 'probe: InputProbe::default(),',
        'probe: InputProbe::default(), features: fc_features,',
        "Feature shell initialization")
    rust = require_once(
        rust, '        self.inner.logic(ctx, frame);',
        '        self.features.poll(ctx);\n        self.inner.logic(ctx, frame);',
        "Feature event polling")
    rust = require_once(
        rust, '        system_fonts::install_system_fonts(ui.ctx());',
        '        system_fonts::install_system_fonts(ui.ctx());\n'
        '        self.features.toolbar(ui);',
        "Docked FilmCraft controls")

    java = require_once(
        java,
        '        super.onActivityResult(requestCode, resultCode, data);',
        '        super.onActivityResult(requestCode, resultCode, data);\n'
        '        if (fcHandleActivityResult(requestCode, resultCode, data)) return;',
        "FilmCraft-specific SAF results")
    # The invisible Android IME EditText can retain focus after text entry, even
    # on physical keyboards. Clear that view's focus before dispatching Escape
    # through GameActivity so the editor receives its normal Escape event.
    # Never consume printable keys or bypass the upstream text-editor guards.
    if 'public boolean dispatchKeyEvent(' in java:
        raise RuntimeError("Review existing FilmCraft hardware key dispatch before overlay")
    java = require_once(
        java, 'public final class FilmCraftActivity extends GameActivity {',
        'public final class FilmCraftActivity extends GameActivity {\n'
        '    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {\n'
        '        if (event != null && event.getKeyCode() == android.view.KeyEvent.KEYCODE_ESCAPE\n'
        '                && event.getAction() == android.view.KeyEvent.ACTION_DOWN && imeWanted && event.getRepeatCount() == 0 && event.hasNoModifiers()) {\n'
        '            if (imeView != null) imeView.clearFocus();\n'
        '            imeHide();\n'
        '            // Never focus a different overlay or a container: GameActivity\'s\n'
        '            // actual SurfaceView owns the hardware-key dispatch.\n'
        '            android.view.View surface = fcFindNativeSurface(getWindow().getDecorView());\n'
        '            if (surface != null) {\n'
        '                surface.setFocusable(true);\n'
        '                surface.setFocusableInTouchMode(true);\n'
        '                surface.requestFocus();\n'
        '            }\n'
        '        }\n'
        '        if (!imeWanted) artcraftRestoreCanvasFocus();\n'
        '        if (event != null && (event.getFlags() & android.view.KeyEvent.FLAG_SOFT_KEYBOARD) == 0) {\n'
        '            int key = event.getKeyCode();\n'
        '            if (event.getAction() == android.view.KeyEvent.ACTION_UP && fcCtrlKeys.remove(key)) {\n'
        '                super.onKeyUp(key, event);\n'
        '                return true;\n'
        '            }\n'
        '            if (event.getAction() == android.view.KeyEvent.ACTION_DOWN && event.isCtrlPressed() && !event.isSystem()) fcCtrlKeys.add(key);\n'
        '        }\n'
        "        // Bypass focused EditText/SurfaceView dispatch: GameActivity's public\n"
        '        // handlers enqueue the original event (including modifiers and key-up).\n'
        '        // Let the IME keep printable input while editing; Escape always reaches\n'
        '        // the native editor, even if Android has already hidden its keyboard.\n'
        '        if (event != null\n'
        '                && (event.getFlags() & android.view.KeyEvent.FLAG_SOFT_KEYBOARD) == 0\n'
        '                && (event.getKeyCode() == android.view.KeyEvent.KEYCODE_ESCAPE\n'
        '                    || event.getKeyCode() == android.view.KeyEvent.KEYCODE_CTRL_LEFT\n'
        '                    || event.getKeyCode() == android.view.KeyEvent.KEYCODE_CTRL_RIGHT\n'
        '                    || event.isCtrlPressed()\n'
        '                    || (!imeWanted && !event.isSystem()))) {\n'
        '            if (event.getAction() == android.view.KeyEvent.ACTION_DOWN) {\n'
        '                super.onKeyDown(event.getKeyCode(), event);\n'
        '                return true;\n'
        '            }\n'
        '            if (event.getAction() == android.view.KeyEvent.ACTION_UP) {\n'
        '                super.onKeyUp(event.getKeyCode(), event);\n'
        '                return true;\n'
        '            }\n'
        '        }\n'
        '        return super.dispatchKeyEvent(event);\n'
        '    }\n'
        '    private android.view.View fcFindNativeSurface(android.view.View node) {\n'
        '        if (node == null || !node.isShown()) return null;\n'
        '        if (node instanceof android.view.SurfaceView) return node;\n'
        '        if (node instanceof android.view.ViewGroup) {\n'
        '            android.view.ViewGroup group = (android.view.ViewGroup) node;\n'
        '            for (int i = 0; i < group.getChildCount(); i++) {\n'
        '                android.view.View found = fcFindNativeSurface(group.getChildAt(i));\n'
        '                if (found != null) return found;\n'
        '            }\n'
        '        }\n'
        '        return null;\n'
        '    }\n',
        "Escape release Android IME focus")
    java = require_once(java, '                view.clearFocus();', '                view.clearFocus();\n                artcraftRestoreCanvasFocus();', 'Restore native surface after any text exit')
    java = java[:java.rfind('}')] + """
    private android.view.View artcraftNativeSurface(android.view.View node) {
        if (node == null || !node.isShown()) return null;
        if (node instanceof android.view.SurfaceView) return node;
        if (node instanceof android.view.ViewGroup) {
            android.view.ViewGroup group = (android.view.ViewGroup) node;
            for (int i = 0; i < group.getChildCount(); i++) {
                android.view.View child = artcraftNativeSurface(group.getChildAt(i));
                if (child != null) return child;
            }
        }
        return null;
    }
    private void artcraftRestoreCanvasFocus() {
        android.view.Window win = getWindow();
        android.view.View surface = win == null ? null : artcraftNativeSurface(win.getDecorView());
        if (surface != null && !surface.hasFocus()) {
            surface.setFocusable(true);
            surface.setFocusableInTouchMode(true);
            surface.requestFocus();
        }
    }
""" + java[java.rfind('}'):]
    if 'private static final int FC_FONT_PICK' not in java:
        if not java.rstrip().endswith('}'):
            raise RuntimeError("Java activity is not a complete class")
        pos = java.rfind('}')
        java = java[:pos] + '\n' + java_overlay + '\n' + java[pos:]

    manifest = require_once(
        manifest,
        '[dependencies]\n',
        '[dependencies]\nfilmcraft-text = { path = "../../crates/text" }\n',
        "FilmCraft text registry dependency")
    if 'name = "android.permission.INTERNET"' not in manifest:
        first_permission = '[[package.metadata.android.uses_permission]]'
        if first_permission not in manifest:
            raise RuntimeError("FilmCraft manifest lacks the standard Android permission section")
        manifest = manifest.replace(
            first_permission,
            first_permission + '\nname = "android.permission.INTERNET"\n\n'
            + first_permission,
            1,
        )
    rust = require_once(rust, '        self.inner.ui(ui, frame);',
        '        self.inner.android_capture_unsaved_dcs(ui.ctx());\n'
        '        self.features.unsaved_dialog(self.inner.android_unsaved_dcs_active(), ui.ctx());\n'
        '        self.inner.ui(ui, frame);\n'
        '        self.features.unsaved_dialog(self.inner.android_unsaved_dcs_active(), ui.ctx());', 'FilmCraft modal keys')
    java = require_once(java, '    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {\n',
        '\n    private final java.util.concurrent.atomic.AtomicInteger fcDialogAction = new java.util.concurrent.atomic.AtomicInteger();\n    private volatile boolean fcDialogActive;\n    private final java.util.HashSet<Integer> fcDialogKeys = new java.util.HashSet<>();\n    private final java.util.HashSet<Integer> fcCtrlKeys = new java.util.HashSet<>();\n    public int fcUnsavedDialog(boolean active) {\n        fcDialogActive = active;\n        int action = fcDialogAction.getAndSet(0);\n        return active ? action : 0;\n    }\n    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {\n        if (event != null && (event.getFlags() & android.view.KeyEvent.FLAG_SOFT_KEYBOARD) == 0) {\n            int code = event.getKeyCode();\n            if (fcDialogKeys.contains(code)) {\n                if (event.getAction() == android.view.KeyEvent.ACTION_UP) fcDialogKeys.remove(code);\n                return true;\n            }\n            int action = code == android.view.KeyEvent.KEYCODE_D ? 1 : (code == android.view.KeyEvent.KEYCODE_C || code == android.view.KeyEvent.KEYCODE_ESCAPE) ? 2 : code == android.view.KeyEvent.KEYCODE_S ? 3 : 0;\n            if (fcDialogActive && !event.isSystem()) {\n                if (event.getAction() == android.view.KeyEvent.ACTION_DOWN) {\n                    fcDialogKeys.add(code);\n                    if (action != 0 && event.hasNoModifiers() && event.getRepeatCount() == 0) fcDialogAction.compareAndSet(0, action);\n                }\n                return true;\n            }\n        }\n\n', 'FilmCraft modal dispatch')
    # Back belongs to the Android task; keep keyboard Escape and modal routes.
    java = require_once(java, "    @Override\n    protected void onCreate(Bundle savedInstanceState) {",
        "    // Only a committed system-confirmed edge swipe may background the task.\n    private void fcCancelEditorFromBack() {\n        if (fcDialogActive) fcDialogAction.compareAndSet(0, 2);\n        else fcEscapePending.set(true);\n        if (imeWanted) { if (imeView != null) imeView.clearFocus(); imeHide(); artcraftRestoreCanvasFocus(); }\n        try { fcWheelWakeNative(); } catch (UnsatisfiedLinkError ignored) {}\n    }\n    private void fcCommitNavigation(boolean confirmedSwipe) {\n        if (!confirmedSwipe) {\n            fcCancelEditorFromBack();\n            return;\n        }\n        if (!isFinishing() && !isDestroyed()) {\n            moveTaskToBack(true);\n        }\n    }\n    @Override public void onBackPressed() {\n        fcCommitNavigation(false);\n    }\n    private Object fcBackCallback;\n    private static final class FcBackApi33 {\n        static Object register(FilmCraftActivity activity) {\n            android.window.OnBackInvokedCallback callback;\n            if (android.os.Build.VERSION.SDK_INT >= 34) {\n                callback = FcBackApi34.create(activity);\n            } else {\n                callback = () -> activity.fcCommitNavigation(false);\n            }\n            activity.getOnBackInvokedDispatcher().registerOnBackInvokedCallback(\n                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, callback);\n            return callback;\n        }\n        static void unregister(FilmCraftActivity activity, Object callback) {\n            activity.getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(\n                    (android.window.OnBackInvokedCallback) callback);\n        }\n    }\n    // Match the owner-tested CADCraft Android.7 Back lifecycle.\n    // No progress requirement: some OEMs send start and commit only.\n    static final class FcEdgeConfirmation {\n        private boolean edgeStarted;\n        void start(boolean validEdge) { edgeStarted = validEdge; }\n        void cancel() { edgeStarted = false; }\n        boolean commit() {\n            boolean confirmed = edgeStarted;\n            edgeStarted = false;\n            return confirmed;\n        }\n    }\n    private static final class FcBackApi34 {\n        static android.window.OnBackInvokedCallback create(FilmCraftActivity activity) {\n            return new android.window.OnBackAnimationCallback() {\n                private final FcEdgeConfirmation gesture = new FcEdgeConfirmation();\n                @Override public void onBackStarted(android.window.BackEvent event) {\n                    int edge = event.getSwipeEdge();\n                    gesture.start(edge == android.window.BackEvent.EDGE_LEFT\n                        || edge == android.window.BackEvent.EDGE_RIGHT);\n                }\n                @Override public void onBackProgressed(android.window.BackEvent event) {\n                    // The platform-confirmed edge start is sufficient; progress is optional.\n                }\n                @Override public void onBackCancelled() { gesture.cancel(); }\n                @Override public void onBackInvoked() {\n                    boolean confirmed = gesture.commit();\n                    activity.fcCommitNavigation(confirmed);\n                }\n            };\n        }\n    }\n    @Override\n    protected void onCreate(Bundle savedInstanceState) {", "Background task Back callbacks")
    java = require_once(java, "        super.onCreate(savedInstanceState);",
        "        super.onCreate(savedInstanceState);\n"
        "        if (android.os.Build.VERSION.SDK_INT >= 33) fcBackCallback = FcBackApi33.register(this);",
        "Register modern Android Back")
    java = require_once(java, "    protected void onDestroy() {",
        "    protected void onDestroy() {\n"
        "        if (android.os.Build.VERSION.SDK_INT >= 33 && fcBackCallback != null) {\n"
        "            FcBackApi33.unregister(this, fcBackCallback);\n"
        "            fcBackCallback = null;\n"
        "        }", "Unregister modern Android Back")
    java = require_once(java, "    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {",
        "    private final java.util.concurrent.atomic.AtomicBoolean fcEscapePending = new java.util.concurrent.atomic.AtomicBoolean();\n"
        "    public boolean fcTakeEditorEscape() { return fcEscapePending.getAndSet(false); }\n"
        "    private boolean fcIsEditorEscape(android.view.KeyEvent event) {\n"
        "        if (event == null) return false;\n"
        "        if (event.getKeyCode() == android.view.KeyEvent.KEYCODE_ESCAPE) return true;\n"
        "        if (event.getKeyCode() != android.view.KeyEvent.KEYCODE_BACK) return false;\n"
        "        android.view.InputDevice device = event.getDevice();\n"
        "        return event.getScanCode() == 1 || (device != null && !device.isVirtual()\n"
        "            && (device.getKeyboardType() == android.view.InputDevice.KEYBOARD_TYPE_ALPHABETIC\n"
        "                || (android.os.Build.VERSION.SDK_INT >= 29 && device.isExternal()\n"
        "                    && event.getScanCode() != 0)));\n"
        "    }\n"
        "    private boolean fcConsumeEditorEscape(android.view.KeyEvent event) {\n"
        "        if (!fcIsEditorEscape(event)) return false;\n"
        "        if (event.getAction() == android.view.KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0 && event.hasNoModifiers()) {\n"
        "            if (fcDialogActive) fcDialogAction.compareAndSet(0, 2);\n"
        "            else fcEscapePending.set(true);\n"
        "            if (imeWanted) { if (imeView != null) imeView.clearFocus(); imeHide(); artcraftRestoreCanvasFocus(); }\n"
        "            try { fcWheelWakeNative(); } catch (UnsatisfiedLinkError ignored) {}\n"
        "        }\n"
        "        return true;\n"
        "    }\n"
        "    @Override public boolean onKeyDown(int code, android.view.KeyEvent event) {\n"
        "        if (fcConsumeEditorEscape(event)) return true;\n"
        "        if (code == android.view.KeyEvent.KEYCODE_BACK) { if (event.getRepeatCount() == 0) fcCancelEditorFromBack(); return true; }\n"
        "        return super.onKeyDown(code, event);\n"
        "    }\n"
        "    @Override public boolean onKeyUp(int code, android.view.KeyEvent event) {\n"
        "        if (fcConsumeEditorEscape(event)) return true;\n"
        "        if (code == android.view.KeyEvent.KEYCODE_BACK) return true;\n"
        "        return super.onKeyUp(code, event);\n"
        "    }\n"
        "    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {\n"
        "        if (fcConsumeEditorEscape(event)) return true;\n"
        "        if (event != null && event.getKeyCode() == android.view.KeyEvent.KEYCODE_BACK) {\n"
        "            if (event.getAction() == android.view.KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0) fcCancelEditorFromBack();\n"
        "            return true;\n"
        "        }\n", "Keep system Back separate from editor shortcuts")
    rust = require_once(rust, "        self.handle_clipboard_shortcuts(raw);",
        "        if self.features.take_editor_escape() {\n"
        "            for pressed in [true, false] {\n"
        "                raw.events.push(egui::Event::Key { key: egui::Key::Escape, physical_key: Some(egui::Key::Escape), pressed, repeat: false, modifiers: egui::Modifiers::NONE });\n"
        "            }\n"
        "        }\n"
        "        self.handle_clipboard_shortcuts(raw);", "Direct editor Escape event")
    # Both fullscreen paths used to hide navigation again on focus changes.
    # Keep edge-to-edge layout and hide the status bar, not the navigation bar.
    java = require_once(java, "controller.hide(WindowInsets.Type.systemBars());",
        "controller.hide(WindowInsets.Type.statusBars());\n                controller.show(WindowInsets.Type.navigationBars());",
        "Keep Java system navigation gestures available")
    legacy_hide = "                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION\n"
    if java.count(legacy_hide) != 1:
        raise RuntimeError("Legacy Java navigation hiding anchor drift")
    java = java.replace(legacy_hide, "", 1)
    rust = require_once(rust,
        "0x0000_0100 | 0x0000_0002 | 0x0000_0004 | 0x0000_0200 | 0x0000_0400 | 0x0000_1000",
        "0x0000_0100 | 0x0000_0004 | 0x0000_0200 | 0x0000_0400 | 0x0000_1000",
        "Keep Rust fullscreen refresh from hiding navigation")
    return rust, java, manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("android_dir", type=Path, nargs="?")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    overlay = Path(__file__).with_name("FilmCraftActivity.features.v019.bottom-feedback.java.inc").read_text()
    if args.self_test:
        assert remove_legacy_activity_registration(LEGACY_EGUI_ANDROID_ACTIVITY) == DIRECT_ANDROID_ACTIVITY
        try:
            remove_legacy_activity_registration("not a FilmCraft launcher")
        except RuntimeError as err:
            assert "expected one stable source anchor" in str(err)
        else:
            raise AssertionError("Legacy activity check must fail closed")
        try:
            remove_legacy_activity_registration(LEGACY_EGUI_ANDROID_ACTIVITY * 2)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Duplicate old activity registration must be rejected")
        # A real staging fixture is not available in this branch-only audit.
        # These assertions check that the injected Java bridge matches the Rust caller.
        rust = Path(__file__).with_name("filmcraft_features_v019_bottom_feedback.rs").read_text()
        assert 'filmcraft_text::fonts::add_font_data(bytes)' in rust
        for name in ("fcRequestFontImport", "fcRequestSharedFontFolder",
                     "fcRefreshSharedFonts", "fcFeaturePoll", "fcCheckForUpdates",
                     "fcStartupUpdatesEnabled", "fcSetStartupUpdatesEnabled",
                     "fcOpenUpdatePage", "fcFeatureFilesDir",
                     "fcDownloadVerifiedUpdate", "fcInstallVerifiedDownload"):
            assert name in overlay, name
            assert name in rust, name
        assert 'filmcraft-v[0-9]+' in overlay
        assert "com.artcraft.filmcraft.test" not in overlay
        assert overlay.count('"com.artcraft.filmcraft.candidate_v0211a9".equals(getPackageName())') == 6
        assert 'private static final String FC_PUBLIC_PACKAGE = "com.artcraft.filmcraft";' in overlay
        assert 'Test APK cannot install an update to the published FilmCraft package' in overlay
        # Fail before making any writes when given a wrong Java package.
        try:
            patch_text("struct AndroidShell { fn android_main(",
                       "package com.artcraft.filmcraft; public final class FilmCraftActivity extends GameActivity", "", overlay)
        except RuntimeError as err:
            assert "Java package differs" in str(err)
        else:
            raise AssertionError("Production package must be rejected")
        # Exercise the actual replacement logic against a minimal TOML fixture.
        # Previously this silently replaced the first SAF permission instead of
        # appending a new entry, resulting in a duplicate `name` TOML key.
        import tomllib
        permissions = (
            '[[package.metadata.android.uses_permission]]\n'
            'name = "android.permission.READ_EXTERNAL_STORAGE"\n'
            'max_sdk_version = 32\n'
        )
        patched = permissions.replace(
            '[[package.metadata.android.uses_permission]]',
            '[[package.metadata.android.uses_permission]]\n'
            'name = "android.permission.INTERNET"\n\n'
            '[[package.metadata.android.uses_permission]]', 1)
        parsed = tomllib.loads(patched)
        names = [p['name'] for p in parsed['package']['metadata']['android']['uses_permission']]
        assert names == ['android.permission.INTERNET',
                         'android.permission.READ_EXTERNAL_STORAGE'], names
        print("FilmCraft overlay static API + permission TOML: PASS (not an APK test)")
        return

    if args.android_dir is None:
        parser.error("android_dir is required except with --self-test")
    project = args.android_dir.resolve()
    if project.name != "filmcraft-android":
        raise SystemExit("Refusing to change anything except generated filmcraft-android")
    if not (project / ".artcraft-android-builder-generated").is_file():
        raise SystemExit("Not a builder-owned generated FilmCraft crate")
    src = project / "src" / "lib.rs"
    java = project / "java" / Path(*"com.artcraft.filmcraft.candidate_v0211a9".split(".")) / "FilmCraftActivity.java"
    manifest = project / "Cargo.toml"
    if not all(path.is_file() for path in (src, java, manifest)):
        raise SystemExit("Incomplete FilmCraft SAF launcher; no changes made")
    original = [file.read_text() for file in (src, java, manifest)]
    patched = patch_text(*original, overlay)
    # Only after all guards pass is any file written.
    for file, text in zip((src, java, manifest), patched):
        if file.read_text() != text:
            file.write_text(text)
    (project / "src" / "filmcraft_features.rs").write_text(
        Path(__file__).with_name("filmcraft_features_v019_bottom_feedback.rs").read_text())
    print("FilmCraft native font/update integration overlaid on generated crate")


if __name__ == "__main__":
    main()
