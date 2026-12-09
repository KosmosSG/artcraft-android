"""Reuse the upstream GridCraft format selector and native Android SAF save service."""
from pathlib import Path

def once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError("GridCraft Save As anchor drift: " + old[:100])
    return s.replace(old, new, 1)

def port(root: Path):
    ui = root / "crates/ui-egui/src"
    commands = ui / "app/commands.rs"
    backstage = ui / "backstage.rs"
    c, b = commands.read_text(), backstage.read_text()
    c = once(c, '            "saveAs" => {\n                let suggested',
        '            "saveAs" => {\n'
        '                // GC_ANDROID_SAVE_AS_FORMAT_V1: ordinary Save As opens the chooser.\n'
        '                if params.get("androidNativePicker").and_then(Json::as_bool) != Some(true) {\n'
        '                    self.open_backstage(backstage::Page::SaveAs);\n'
        '                    return;\n'
        '                }\n'
        '                let suggested')
    b = once(b, '            app.open_dialog("saveAs", json!({}));',
        '            app.open_dialog("saveAs", json!({"androidNativePicker": true}));')
    b = once(b, 'let label = if web { format!("{} (.{fmt})", lang.tr("Download")) } else { lang.tr("Browse…").to_string() };',
        'let label = if web { format!("{} (.{fmt})", lang.tr("Browse…")) } else { lang.tr("Browse…").to_string() };')
    b = once(b, 'pub const SAVE_TYPES: [(&str, &str); 4] =',
        'pub const SAVE_TYPES: [(&str, &str); 6] =')
    b = once(b, '("csv", "CSV UTF-8 (Comma delimited) (*.csv)"), ("html", "Web Page (*.html)"), ("pdf", "PDF (*.pdf)")',
        '("csv", "CSV UTF-8 (Comma delimited) (*.csv)"), ("tsv", "Tab-separated values (*.tsv)"), ("json", "GridCraft Workbook (*.json)"), ("html", "Web Page (*.html)"), ("pdf", "PDF (*.pdf)")')
    b = once(b, '        "html" => "file.exportHtml",\n        _ => return false,',
        '        "html" => "file.exportHtml",\n        "tsv" | "json" => "file.saveAs",\n        _ => return false,')
    b = once(b, 'A CSV file, web page or PDF is a copy: the workbook keeps its own file.',
        'Non-XLSX formats are saved as copies: the workbook keeps its own file.')

    # GC_ANDROID_COMPACT_SAVE_AS_V1: one compact in-app dialog, then existing
    # async Android SAF picker. Keep the workbook-loss confirmation path.
    c = once(c, '                    self.open_backstage(backstage::Page::SaveAs);',
        '                    self.backstage = None;\n'
        '                    self.replace_dialog(|app| Some(dialogs::Dialog::android_save_as(app)));\n')
    b = once(b, 'Page::SaveAs => save_as(app, ui, &mut bs, &mut out),',
        'Page::SaveAs => {\n'
        '                        app.open_dialog("saveAs", json!({}));\n'
        '                        out.close = true;\n'
        '                    },')
    dialogs = ui / "dialogs.rs"
    d = dialogs.read_text()
    d = once(d, '    /// Creates a dialog whose body handles its own controls instead of a standard form.',
        '''    pub(crate) fn android_save_as(app: &SheetApp) -> Dialog {
        let title = app.session.active().map(|d| d.display_title()).unwrap_or_else(|| "Book1".into());
        let stem = std::path::Path::new(&title).file_stem().and_then(std::ffi::OsStr::to_str).unwrap_or("Book1");
        let mut dialog = Dialog::custom("androidCompactSaveAs", "Save As",
            json!({"filename": stem, "format": "xlsx"}));
        dialog.focus_first_field = true;
        dialog
    }

    /// Creates a dialog whose body handles its own controls instead of a standard form.''')
    show = ui / "dialogs/show.rs"
    s = show.read_text()
    s = once(s, '        "formatCells" => 560.0,',
        '        "androidCompactSaveAs" => (ctx.content_rect().width() - 48.0).clamp(220.0, 380.0),\n'
        '        "formatCells" => 560.0,')
    s = once(s, '                "formatCells" => format_cells(app, ui, &mut d, &mut confirm),',
        '                "androidCompactSaveAs" => android_compact_save_as(app, ui, &mut d, &mut open),\n'
        '                "formatCells" => format_cells(app, ui, &mut d, &mut confirm),')
    s += '''
// GC_ANDROID_COMPACT_SAVE_AS_V1: compact filename + format dropdown.
// The normal dialog host owns Escape, theme, window focus and restoration.
fn android_compact_save_as(app: &mut SheetApp, ui: &mut egui::Ui, d: &mut Dialog, open: &mut bool) {
    let width = ui.available_width().clamp(180.0, 360.0);
    ui.label(egui::RichText::new("Save a workbook, then choose its location.").small().weak());
    ui.add_space(10.0);
    ui.label("File name");
    let mut filename = d.values.get("filename").and_then(Json::as_str).unwrap_or("").to_owned();
    let edit = ui.add(egui::TextEdit::singleline(&mut filename).desired_width(width));
    take_first_focus(d, &edit);
    d.values.insert("filename".into(), json!(filename));
    ui.add_space(8.0);
    ui.label("File format");
    let mut format = d.values.get("format").and_then(Json::as_str).unwrap_or("xlsx").to_owned();
    let label = crate::backstage::SAVE_TYPES.iter().find(|(ext, _)| *ext == format).map(|(_, label)| *label).unwrap_or("Excel Workbook (*.xlsx)");
    egui::ComboBox::from_id_salt("gc_compact_save_format")
        .width(width)
        .selected_text(label)
        .show_ui(ui, |ui| {
            for (ext, label) in crate::backstage::SAVE_TYPES {
                if ui.selectable_label(format == ext, label).clicked() { format = ext.to_owned(); }
            }
        });
    d.values.insert("format".into(), json!(format));
    let name = android_save_filename(&filename, &format);
    if let Some(name) = &name {
        ui.label(egui::RichText::new(format!("File: {name}")).small().weak());
    } else {
        ui.label(egui::RichText::new("Enter a valid file name.").small().weak());
    }
    if format != "xlsx" && format != "json" {
        ui.label(egui::RichText::new("Export copy; some workbook features may not be retained.").small().weak());
    }
    ui.add_space(10.0);
    let mut choose = false;
    ui.horizontal(|ui| {
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            let t = crate::theme::Tokens::get(ui.ctx());
            choose = ui.add_enabled(name.is_some(), egui::Button::new(
                egui::RichText::new("Choose location").color(t.on_accent)).fill(t.accent)).clicked();
            if ui.button("Cancel").clicked() { *open = false; }
        });
    });
    let escape = ui.input(|i| i.key_pressed(Key::Escape));
    let enter = edit.lost_focus() && ui.input_mut(|i| i.consume_key(egui::Modifiers::NONE, Key::Enter));
    if *open && !escape && (choose || enter) {
        if let Some(name) = name {
            if app.android_save_named(&name, &format) { *open = false; }
        }
    }
}

fn android_save_filename(filename: &str, format: &str) -> Option<String> {
    if !crate::backstage::SAVE_TYPES.iter().any(|(ext, _)| *ext == format) { return None; }
    let name = filename.trim();
    if name.is_empty() || name == "." || name == ".." || name.chars().any(|c| c.is_control() || "/\\\\:*?\\"<>|".contains(c)) {
        return None;
    }
    let lower = name.to_ascii_lowercase();
    let stem = crate::backstage::SAVE_TYPES.iter()
        .find_map(|(ext, _)| lower.ends_with(&format!(".{ext}")).then(|| &name[..name.len() - ext.len() - 1]))
        .unwrap_or(name).trim_end_matches('.').trim();
    if stem.is_empty() || stem == "." || stem == ".." { return None; }
    Some(format!("{stem}.{format}"))
}

#[cfg(test)]
mod android_compact_save_tests {
    use super::android_save_filename;
    #[test]
    fn filename_extension_and_validation() {
        assert_eq!(android_save_filename("Budget.xlsx", "csv").as_deref(), Some("Budget.csv"));
        assert_eq!(android_save_filename("Budget.v2", "xlsx").as_deref(), Some("Budget.v2.xlsx"));
        assert_eq!(android_save_filename("BUDGET.XLSX", "xlsx").as_deref(), Some("BUDGET.xlsx"));
        assert_eq!(android_save_filename("../bad", "xlsx"), None);
        assert_eq!(android_save_filename("", "xlsx"), None);
        assert_eq!(android_save_filename("Book", "exe"), None);
    }
}
'''
    state = ui / "state.rs"
    st = once(state.read_text(), '    Download,\n}', '    Download,\n    NamedDownload(String),\n}')
    quit = ui / "app/quit.rs"
    q = quit.read_text()
    q = once(q, '            SaveRequest::Download => {\n                if !self.hold_save(SaveRequest::Download) {',
        '            SaveRequest::NamedDownload(name) => {\n'
        '                if !self.hold_save(SaveRequest::NamedDownload(name.clone())) {\n'
        '                    self.android_download_named(&name, "xlsx");\n'
        '                }\n'
        '            }\n'
        '            SaveRequest::Download => {\n                if !self.hold_save(SaveRequest::Download) {')
    q = once(q, '            SaveRequest::Download => xlsx_save_losses(&self.session),',
        '            SaveRequest::Download | SaveRequest::NamedDownload(_) => xlsx_save_losses(&self.session),')
    q = once(q, '                    self.download_workbook("json");',
        '                    if let SaveRequest::NamedDownload(name) = &pending.request {\n'
        '                        let json_name = std::path::Path::new(name).with_extension("json").to_string_lossy().into_owned();\n'
        '                        self.android_download_named(&json_name, "json");\n'
        '                    } else {\n'
        '                        self.download_workbook("json");\n'
        '                    }')
    q = once(q, '    /// Hands the workbook, encoded as \x60format\x60, to the browser.',
        '''    /// Android Save As: use the selected name in the existing SAF request.
    pub(crate) fn android_save_named(&mut self, name: &str, format: &str) -> bool {
        if !self.commit_edit(0, 0, false, false) { return false; }
        if format == "xlsx" && self.hold_save(SaveRequest::NamedDownload(name.to_owned())) {
            return true;
        }
        self.android_download_named(name, format)
    }

    fn android_download_named(&mut self, name: &str, format: &str) -> bool {
        if self.services.download.is_none() {
            self.alert("Android file picker is unavailable.".into());
            return false;
        }
        self.store_view_state();
        // PDF uses its real export encoder; other types use the same bytes
        // pipeline as the upstream Save As. No fake extension conversions.
        let result = if format == "pdf" {
            self.session.run("file.exportPdf", json!({}))
        } else {
            self.run("file.saveBytes", json!({"format": format}))
        };
        match result {
            Ok(r) => {
                if let Some(bytes) = r.get("base64").and_then(Json::as_str).and_then(gridcraft_engine::io::base64_decode) {
                    if let Some(download) = &self.services.download {
                        download(name, &bytes);
                        return true;
                    }
                }
                self.alert("The workbook could not be encoded for saving.".into());
                false
            }
            Err(e) => { self.alert(e); false }
        }
    }

    /// Hands the workbook, encoded as \x60format\x60, to the browser.''')
    dialogs.write_text(d)
    show.write_text(s)
    state.write_text(st)
    quit.write_text(q)
    print("PASS: compact GridCraft filename and format dialog staged; existing Android SAF retained")

    commands.write_text(c)
    backstage.write_text(b)
    print("PASS: GridCraft format selection staged; existing SAF save service retained")
