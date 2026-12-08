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
    # PDFCRAFT_ANDROID_SAVE_AS_FORMATS: route the command through the existing
    # framework modal and real upstream encoders. A PDF save is still SaveTarget::As.
    def exact(path, before, after):
        code = path.read_text()
        if after in code:
            return
        if code.count(before) != 1:
            raise SystemExit(f"PDFCraft Save As anchor changed: {path}")
        path.write_text(code.replace(before, after, 1))

    ui = src / "crates/ui-egui/src"
    exact(ui / "lib.rs", "    pub palette_open: bool,",
          """    pub palette_open: bool,
    #[cfg(target_os = "android")]
    pub(crate) android_save_as_target: Option<pdfcraft_engine::DocId>,""")
    exact(ui / "app.rs", "            palette_open: false,",
          """            palette_open: false,
            #[cfg(target_os = "android")]
            android_save_as_target: None,""")
    exact(ui / "commands.rs", """            "file.save_as" => {
                self.save_active(ctx, SaveTarget::As);
            }""", """            "file.save_as" => {
                #[cfg(target_os = "android")]
                crate::export_ui::open_android_save_as(self, ctx);
                #[cfg(not(target_os = "android"))]
                self.save_active(ctx, SaveTarget::As);
            }""")
    export = ui / "workflows/export_ui.rs"
    anchor = "/// Takes what the Export dialogs answered this pass: OK stores the values and starts the export."
    selector = '''// PDFCRAFT_ANDROID_SAVE_AS_FORMATS
#[cfg(target_os = "android")]
const ANDROID_SAVE_AS: &str = "android.save_as.format";

#[cfg(target_os = "android")]
pub(crate) fn open_android_save_as(app: &mut PdfCraftApp, ctx: &egui::Context) {
    let Some((_, id)) = app.active_ids() else { return };
    app.android_save_as_target = Some(id);
    let mut fields = DialogFields::new();
    fields.set("format", FieldValue::Text("pdf".into()));
    let dialog = HostedParamDialog::new(ctx, ANDROID_SAVE_AS, fields, |fields| {
        let formats = [
            ("pdf", "PDF document (.pdf)"),
            ("docx", "Word document (.docx)"),
            ("pptx", "PowerPoint presentation (.pptx)"),
            ("png", "PNG image (.png)"),
            ("jpeg", "JPEG image (.jpg)"),
            ("tiff", "TIFF image (.tif)"),
            ("txt", "Plain text (.txt)"),
            ("html", "HTML document (.html)"),
            ("rtf", "Rich text (.rtf)"),
        ].into_iter().map(|(key, label)| (key.to_string(), Label::from(label))).collect();
        ParamDialog::new(ANDROID_SAVE_AS, "Save As", vec![
            Param::new("format", "File format", ParamKind::choice(formats, Some("pdf".into())))
        ])
        .values(Bind::bound(fields))
        .ok_label("Continue".into())
        .footer_note("PDF keeps the editable document. Other formats export a separate copy; images may require one file per page.".to_string())
    });
    crate::dialogs::host::open(app, dialog);
}

#[cfg(target_os = "android")]
fn pass_android_save_as(ctx: &egui::Context, app: &mut PdfCraftApp) {
    use pdfcraft_engine::compare::OfficeFormat;
    let Some(result) = app.dialogs.take_by_id::<HostedParamDialog>(dialog_id(ANDROID_SAVE_AS)) else { return };
    let target = app.android_save_as_target.take();
    let DialogResult::Ok(result) = result else { return };
    if target.is_none() || target != app.active_ids().map(|(_, id)| id) {
        app.notify_tr("The document was closed before it could be saved.");
        return;
    }
    match result.fields.text("format") {
        Some("pdf") => { app.save_active(ctx, crate::SaveTarget::As); }
        Some("docx") => app.export_office_dialog(ctx, OfficeFormat::Docx),
        Some("pptx") => app.export_office_dialog(ctx, OfficeFormat::Pptx),
        Some("html") => app.export_office_dialog(ctx, OfficeFormat::Html),
        Some("rtf") => app.export_office_dialog(ctx, OfficeFormat::Rtf),
        Some("txt") => open(app, ctx, ExportKind::Text),
        Some("png") | Some("jpeg") | Some("tiff") => {
            app.export_draft.format = match result.fields.text("format") {
                Some("jpeg") => ImageFormat::Jpeg { quality: DEFAULT_QUALITY },
                Some("tiff") => ImageFormat::Tiff,
                _ => ImageFormat::Png,
            };
            open(app, ctx, ExportKind::Image);
        }
        _ => {}
    }
}

'''
    exact(export, anchor, selector + anchor)
    exact(export, "pub(crate) fn pass(ctx: &egui::Context, app: &mut PdfCraftApp) {\n",
          """pub(crate) fn pass(ctx: &egui::Context, app: &mut PdfCraftApp) {
    #[cfg(target_os = "android")]
    pass_android_save_as(ctx, app);
""")
    # Single-output exports use Android's ACTION_CREATE_DOCUMENT through the
    # existing host picker/SAF staging bridge. Multi-page images keep the folder flow.
    old_task = "        let task = move |app: &mut Self, dir: PathBuf| app.submit_export(id, ExportTask_ { src, kind, dpi, format, min_side, pages, stem }, dir);"
    new_task = '''        #[cfg(target_os = "android")]
        if kind == ExportKind::Text || (kind == ExportKind::Image && pages.len() == 1) {
            let (name, ext) = if kind == ExportKind::Text {
                (format!("{stem}.txt"), "txt")
            } else {
                let ext = format.extension();
                (format!("{stem}_page_{}.{}", pages[0] + 1, ext), ext)
            };
            let request = PickRequest::save("export.file")
                .title("Save As").filter(ext.to_uppercase(), &[ext]).file_name(name);
            self.pick_first(request, None, move |app, _, file| {
                app.submit_export(id, ExportTask_ { src, kind, dpi, format, min_side, pages, stem }, file, true);
            });
            return;
        }
        let task = move |app: &mut Self, dir: PathBuf| app.submit_export(id, ExportTask_ { src, kind, dpi, format, min_side, pages, stem }, dir, false);'''
    exact(export, old_task, new_task)
    exact(export, "fn submit_export(&mut self, id: crate::DocId, task: ExportTask_, dir: PathBuf) {",
          "fn submit_export(&mut self, id: crate::DocId, task: ExportTask_, dir: PathBuf, single_file: bool) {")
    exact(export, "                host.files().write(&dir.join(name), &bytes, WriteIntent::SaveAs).map(|_| ()).map_err(|e| format!(\"{name}: {e}\"))",
          """                let path = if single_file { dir.clone() } else { dir.join(name) };
                host.files().write(&path, &bytes, WriteIntent::SaveAs).map(|_| ()).map_err(|e| format!("{name}: {e}"))""")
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
