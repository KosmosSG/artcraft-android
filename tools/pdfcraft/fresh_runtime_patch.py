#!/usr/bin/env python3
"""Stage the v0.23.2 runtime bootstrap, without rewriting native gestures."""
from pathlib import Path
import sys
import tomllib

def patch(src: Path, *, test_harness: bool = False) -> None:
    if tomllib.loads((src / "Cargo.toml").read_text())["workspace"]["package"]["version"] != "0.23.2":
        raise SystemExit("Expected the audited PDFCraft v0.23.2 source")
    path = src / "crates/ui-egui/src/app.rs"
    old = path.read_text()
    anchor = """    pub fn new(ctx: &egui::Context) -> Self {
        let (intake, _) = FileIntake::new(wake_of(ctx));"""
    replacement = """    pub fn new(ctx: &egui::Context) -> Self {
        #[cfg(target_os = "android")]
        Self::install_android_runtime(ctx).expect("PDFCraft Android runtime initialization failed");
        let (intake, _) = FileIntake::new(wake_of(ctx));"""
    helper = """    // PDFCRAFT_ANDROID_RUNTIME_BOOTSTRAP: install the framework hooks before
    // the first UI pass. NoWindows avoids desktop window services on Android.
    #[cfg(not(target_arch = "wasm32"))]
    pub fn install_android_runtime(ctx: &egui::Context) -> Result<(), String> {
        let spec = craft::ui::InstallSpec::new(
            craft::host::target::ShellInfo::default(),
            std::sync::Arc::new(craft::window::system::NoWindows),
        ).app_id("pdfcraft");
        craft::ui::shell::embed::install(ctx, spec, &crate::fonts::ui_fonts(i18n::Lang::EN))
            .map(drop)
            .map_err(|error| error.to_string())
    }

"""
    if "PDFCRAFT_ANDROID_RUNTIME_BOOTSTRAP" not in old:
        if old.count(anchor) != 1:
            raise SystemExit("PDFCraft runtime bootstrap anchor changed")
        doc_start = old.rfind("    /// The app over the desktop", 0, old.index(anchor))
        if doc_start < 0:
            raise SystemExit("PDFCraft runtime bootstrap doc anchor changed")
        new = old[:doc_start] + helper + old[doc_start:].replace(anchor, replacement, 1)
        path.write_text(new)
    elif replacement not in old or helper not in old:
        raise SystemExit("Incomplete PDFCraft runtime bootstrap")
    # PDFCRAFT_ANDROID_SETTINGS: the desktop creator attaches the store;
    # Android's standalone eframe wrapper never did. Match the real upstream
    # apply/attach lifecycle, using the Android configuration directory.
    prefs = src / "crates/ui-egui/src/app/prefs.rs"
    prefs_code = prefs.read_text()
    prefs_before = """    pub fn set_theme_preference(&mut self, preference: ModeChoice) {
        self.theme_preference = preference;
    }"""
    prefs_after = """    pub fn set_theme_preference(&mut self, preference: ModeChoice) {
        if self.theme_preference == preference { return; }
        self.theme_preference = preference;
        #[cfg(target_os = "android")]
        self.save_settings();
    }

    // Android's generated launcher owns the persistent configuration folder.
    // Explicit directory avoids desktop-only platform path resolution.
    pub fn android_attach_settings(&mut self, dir: &std::path::Path) {
        let store = settings::Store::open_with(craft::settings::OpenOptions::new(
            craft::settings::Location::Dir(dir.join("pdfcraft")),
        )).0;
        self.apply_settings(store.get());
        self.attach_settings(store);
    }

    pub fn android_flush_settings(&mut self) {
        self.save_settings();
    }"""
    if prefs_after not in prefs_code:
        if prefs_code.count(prefs_before) != 1:
            raise SystemExit("PDFCraft settings API changed")
        prefs.write_text(prefs_code.replace(prefs_before, prefs_after, 1))
    # Use the live stack entry and its monotonically assigned opening serial.
    # Completing through DialogHost restores focus and preserves the close guard.
    close = src / "crates/ui-egui/src/editing/close.rs"
    code = close.read_text()
    anchor = "    /// Takes the answer of the unsaved-changes dialog"
    methods = """    pub fn android_dcs_session(&self) -> Option<u64> {
        let id = self.close_guard_dialog?;
        if self.close_guard.as_ref()?.scope() == CloseScope::Revert || !self.dialogs.stack().is_top(id) {
            return None;
        }
        self.dialogs.open_serial(id)
    }

    pub fn android_answer_dcs(&mut self, ctx: &egui::Context, serial: u64, key: egui::Key) {
        if self.android_dcs_session() != Some(serial) { return; }
        let Some(id) = self.close_guard_dialog else { return };
        let answer = match key {
            egui::Key::C | egui::Key::Escape => CloseAnswer::Cancel,
            egui::Key::S => CloseAnswer::Save,
            egui::Key::D => CloseAnswer::DontSave,
            _ => return,
        };
        if let Some(dialog) = self.dialogs.get_mut_by_id::<UnsavedChangesDialog>(id) {
            dialog.set_answer(answer);
            self.dialogs.confirm_by_id(ctx, id);
            ctx.request_repaint();
        }
    }

"""
    if methods not in code:
        if code.count(anchor) != 1:
            raise SystemExit("Close guard API changed")
        close.write_text(code.replace(anchor, methods + anchor, 1))
    if test_harness:
        rig = src / "crates/ui-egui/tests/it/pickers.rs"
        text = rig.read_text()
        before = "        crate::support::install_runtime(&cc.egui_ctx);"
        after = """        PdfCraftApp::install_android_runtime(&cc.egui_ctx).unwrap();
        crate::support::pin_shell_os(&cc.egui_ctx);"""
        if after not in text:
            if text.count(before) != 1:
                raise SystemExit("Picker harness installation anchor changed")
            rig.write_text(text.replace(before, after, 1))
    print("PASS: staged PDFCraft Android runtime bootstrap")

if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--test-harness"):
        raise SystemExit("usage: fresh_runtime_patch.py SOURCE [--test-harness]")
    patch(Path(sys.argv[1]), test_harness=len(sys.argv) == 3)
