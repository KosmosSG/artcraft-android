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
