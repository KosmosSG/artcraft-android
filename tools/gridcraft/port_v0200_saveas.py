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
    s = once(s, '    if d.name == "pasteSpecial" {\n        paste_special_shortcuts(&mut d, ctx);\n    }',
        '    if d.name == "androidCompactSaveAs" {\n'
        '        android_save_as_modal(app, ctx, d);\n'
        '        return;\n'
        '    }\n'
        '    if d.name == "pasteSpecial" {\n        paste_special_shortcuts(&mut d, ctx);\n    }')
    s += '''
// GC_ANDROID_COMPACT_SAVE_AS_V1: filename + format dropdown.
// GC_ANDROID_CADCRAFT_SAVE_AS_STYLE_V2: true centered modal and Gc brand action.
fn android_save_as_modal(app: &mut SheetApp, ctx: &egui::Context, mut d: Dialog) {
    let home = app.ui_window();
    let glass=crate::gc_uses_glass(ctx);
    let t = if glass {crate::theme::Tokens::light()} else {crate::theme::Tokens::get(ctx)};
    let panel = if t.dark { egui::Color32::from_rgb(32, 32, 32) } else { egui::Color32::from_rgb(250, 250, 250) };
    let border = if t.dark { egui::Color32::from_rgb(72, 72, 72) } else { egui::Color32::from_rgb(205, 205, 205) };
    let frame = egui::Frame::popup(&ctx.style_of(if glass {egui::Theme::Light} else {ctx.theme()}))
        .fill(panel)
        .stroke(egui::Stroke::new(1.0, border))
        .corner_radius(egui::CornerRadius::same(12))
        .inner_margin(egui::Margin::same(20));
    let mut open = true;
    let modal = egui::Modal::new(egui::Id::unique("gc_cadcraft_save_as"))
        .frame(frame)
        .backdrop_color(egui::Color32::from_black_alpha(145))
        .show(ctx, |ui| {
            let width = (ctx.content_rect().width() - 64.0).clamp(180.0, 360.0);
            ui.set_width(width);
            android_compact_save_as(app, ui, &mut d, &mut open);
        });
    // Esc closes a dropdown first. Outside taps are intentionally ignored.
    if modal.is_top_modal && !modal.any_popup_open && crate::framework::escape_pressed(ctx) {
        open = false;
    }
    if app.ui_window() != home {
        let keep = if open { Some(d) } else { d.back.take().map(|b| *b) };
        if let Some(keep) = keep { app.return_dialog(home, keep); }
        return;
    }
    if let Some(child) = app.dialog.as_mut() {
        if open { child.back = Some(Box::new(d)); }
        else if child.back.is_none() { child.back = d.back.take(); }
    } else if open {
        app.dialog = Some(d);
    } else if let Some(back) = d.back.take() {
        app.dialog = Some(*back);
    }
}

fn android_compact_save_as(app: &mut SheetApp, ui: &mut egui::Ui, d: &mut Dialog, open: &mut bool) {
    let glass=crate::gc_uses_glass(ui.ctx());
    let t = if glass {crate::theme::Tokens::light()} else {crate::theme::Tokens::get(ui.ctx())};
    let pale = ui.ctx().style_of(if glass {egui::Theme::Light} else {ui.ctx().theme()}).visuals.clone();
    ui.style_mut().visuals = pale.clone();
    let width = ui.available_width();
    let field = if !glass {if t.dark {egui::Color32::from_gray(42)} else {egui::Color32::WHITE}} else if t.dark { egui::Color32::from_rgba_unmultiplied(24, 30, 38, 157) } else { egui::Color32::from_white_alpha(150) };
    let border = if t.dark { egui::Color32::from_rgb(75, 75, 75) } else { egui::Color32::from_rgb(197, 197, 197) };
    let gc_green = egui::Color32::from_rgb(0, 104, 24);
    let gc_lime = egui::Color32::from_rgb(171, 232, 128);
    {
        let style = ui.style_mut();
        style.spacing.interact_size.y = 36.0;
        style.spacing.button_padding = egui::vec2(10.0, 8.0);
        style.visuals.extreme_bg_color = field;
        for widget in [&mut style.visuals.widgets.inactive, &mut style.visuals.widgets.hovered, &mut style.visuals.widgets.active, &mut style.visuals.widgets.open] {
            widget.corner_radius = egui::CornerRadius::same(6);
            widget.bg_fill = field;
            widget.weak_bg_fill = field;
            widget.bg_stroke = egui::Stroke::new(1.0, border);
        }
        style.visuals.widgets.active.bg_stroke = egui::Stroke::new(1.0, gc_green);
    }
    ui.label(egui::RichText::new("Save As").size(23.0).color(t.text));
    ui.add_space(13.0);
    ui.label(egui::RichText::new("File name").size(14.0).color(t.text));
    let mut filename = d.values.get("filename").and_then(Json::as_str).unwrap_or("").to_owned();
    let edit = ui.add(egui::TextEdit::singleline(&mut filename)
        .desired_width(width)
        .min_size(egui::vec2(width, 36.0))
        .margin(egui::Margin::symmetric(10, 8))
        .background_color(field));
    take_first_focus(d, &edit);
    d.values.insert("filename".into(), json!(filename));
    ui.add_space(12.0);
    ui.label(egui::RichText::new("File format").size(14.0).color(t.text));
    let mut format = d.values.get("format").and_then(Json::as_str).unwrap_or("xlsx").to_owned();
    let label = crate::backstage::SAVE_TYPES.iter().find(|(ext, _)| *ext == format).map(|(_, label)| *label).unwrap_or("Excel Workbook (*.xlsx)");
    egui::ComboBox::from_id_salt("gc_compact_save_format")
        .width(width)
        .height(246.0)
        .popup_style(egui::style::StyleModifier::new(move |style| style.visuals = pale.clone()))
        .selected_text(label)
        .show_ui(ui, |ui| {
            // GC_FORMAT_ROWS_V6: leave the glass rim visible, frost the area under text.
            let width = ui.available_width();
            let radius = egui::CornerRadius::same(9);
            ui.style_mut().spacing.item_spacing.y = 3.0;
            ui.style_mut().spacing.button_padding = egui::vec2(10.0, 6.0);
            let base = ui.painter().add(egui::Shape::Noop);
            for (ext, label) in crate::backstage::SAVE_TYPES {
                let selected = format == ext;
                let ink = if glass {t.text} else if selected {gc_green} else {t.text};
                let outline = if glass {egui::Color32::from_black_alpha(86)} else if t.dark && !selected {gc_lime} else {gc_green};
                let fill = if selected && glass {egui::Color32::from_black_alpha(32)} else if selected {egui::Color32::from_rgb(203,239,215)} else {egui::Color32::TRANSPARENT};
                let response = ui.add(egui::Button::selectable(selected, egui::RichText::new(format!("{label}     ")).color(ink))
                    .min_size(egui::vec2(width,33.0))
                    .corner_radius(radius).stroke(egui::Stroke::NONE).fill(fill));
                let rect = response.rect;
                if response.hovered() || response.has_focus() || response.is_pointer_button_down_on() {
                    let alpha = if response.is_pointer_button_down_on() {38} else {16};
                    ui.painter().rect_filled(rect,radius,if glass {egui::Color32::from_black_alpha(alpha)} else {egui::Color32::from_rgba_unmultiplied(0,104,24,alpha)});
                    ui.painter().rect_stroke(rect,radius,egui::Stroke::new(
                        if response.has_focus() {1.6} else {1.0},outline),egui::StrokeKind::Inside);
                }
                if selected {
                    let c = egui::pos2(rect.right()-16.0,rect.center().y);
                    ui.painter().add(egui::Shape::line(vec![
                        c+egui::vec2(-5.0,0.0), c+egui::vec2(-1.5,3.5), c+egui::vec2(5.0,-4.0)
                    ],egui::Stroke::new(2.0,ink)));
                }
                if response.clicked() { format = ext.to_owned(); }
            }
            ui.painter().set(base,egui::Shape::rect_filled(ui.min_rect().expand(2.0),
                egui::CornerRadius::same(11),if glass {egui::Color32::from_white_alpha(52)} else {field}));
        });
    d.values.insert("format".into(), json!(format));
    let name = android_save_filename(&filename, &format);
    if let Some(preview) = name.as_deref() {
        ui.label(egui::RichText::new(preview).small());
    }
    if name.is_none() {
        ui.label(egui::RichText::new("Enter a valid file name.").small().color(t.danger));
    }
    if format != "xlsx" && format != "json" {
        ui.label(egui::RichText::new("Export copy; some workbook features may not be retained.").small().weak());
    }
    ui.add_space(14.0);
    let mut choose = false;
    ui.horizontal(|ui| {
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            let action = egui::Button::new(egui::RichText::new("Choose location").color(egui::Color32::WHITE).size(14.0))
                .fill(gc_green)
                .stroke(egui::Stroke::new(1.0, gc_green))
                .corner_radius(egui::CornerRadius::same(6))
                .min_size(egui::vec2(128.0, 36.0));
            let response = ui.add_enabled(name.is_some(), action);
            if response.hovered() || response.has_focus() {
                ui.painter().rect_stroke(response.rect, egui::CornerRadius::same(6), egui::Stroke::new(1.0, gc_lime), egui::StrokeKind::Inside);
            }
            choose = response.clicked();
            if ui.add(egui::Button::new(egui::RichText::new("Cancel").color(t.text).size(14.0))
                .fill(field).stroke(egui::Stroke::new(1.0, border))
                .corner_radius(egui::CornerRadius::same(6))
                .min_size(egui::vec2(80.0, 36.0))).clicked() { *open = false; }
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
