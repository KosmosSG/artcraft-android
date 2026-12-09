#!/usr/bin/env python3
"""Add a filename-first Save As flow, retaining the existing provider contract."""
from pathlib import Path
import sys

def once(path, old, new):
    s = path.read_text()
    assert s.count(old) == 1, (str(path), old[:160], s.count(old))
    path.write_text(s.replace(old, new, 1))

def main(android):
    assert android.name == "designcraft-android"
    root = android.parents[1]
    assert root.name == "designcraft"
    ui = root / "crates/ui-egui/src"
    run = ui / "menus/run.rs"
    policy = Path(__file__).with_name("dc_save_filename.rs")
    (run.parent / "dc_save_filename.rs").write_bytes(policy.read_bytes())
    with run.open("a") as f:
        f.write('\n#[path = "dc_save_filename.rs"]\npub(crate) mod dc_save_filename;\n')
    once(run, '                dc_save_format(app, format, None, Box::new(|_| Ok(Value::Null)))', '''                let name = dc_save_filename::stem(p.get("androidFilename").and_then(Value::as_str).unwrap_or(""))?;
                dc_save_format(app, format, None, Some(name), Box::new(|_| Ok(Value::Null)))''')
    # run_ui returns Option<Result<...>>, so avoid ? propagating a Result from that scope.
    once(run, '                let name = dc_save_filename::stem(p.get("androidFilename").and_then(Value::as_str).unwrap_or(""))?;', '''                let name = match dc_save_filename::stem(p.get("androidFilename").and_then(Value::as_str).unwrap_or("")) {
                    Ok(name) => name,
                    Err(error) => return Some(Err(error)),
                };''')
    once(run, '                    "format": app.session.prefs.save_format.extension(), "uid": doc.uid', '''                    "format": app.session.prefs.save_format.extension(), "uid": doc.uid,
                    "filename": dc_save_filename::suggested(doc.path.as_deref()
                        .and_then(|p| std::path::Path::new(p).file_stem())
                        .and_then(|p| p.to_str()).unwrap_or(doc.doc.title.as_str()))''')
    once(run, '    dc_save_format(app, format, path, after)', '    dc_save_format(app, format, path, None, after)')
    once(run, 'fn dc_save_format(app: &mut DesignApp, format: designcraft_engine::SaveFormat, path: Option<String>, after: After)', 'fn dc_save_format(app: &mut DesignApp, format: designcraft_engine::SaveFormat, path: Option<String>, filename: Option<String>, after: After)')
    once(run, '        app.dc_start_save(format, path, after)', '        app.dc_start_save(format, path, filename, after)')
    once(run, '    fn dc_start_save(&mut self, format: designcraft_engine::SaveFormat, path: Option<String>, after: After)', '    fn dc_start_save(&mut self, format: designcraft_engine::SaveFormat, path: Option<String>, filename: Option<String>, after: After)')
    once(run, '        let name = format!("{}.{}", doc.doc.title, format.extension());', '''        let stem = filename.unwrap_or_else(|| dc_save_filename::suggested(&doc.doc.title));
        let name = dc_save_filename::full_name(&stem, format.extension())?;''')
    d = ui / "dialogs.rs"
    once(d, '            "dcSaveAs" => 360.0,', '            "dcSaveAs" => 400.0,')
    once(d, '                            let options = [("designcraft", "DesignCraft Document (.designcraft)"),', '''                            ui.add(egui::Label::new(egui::RichText::new(
                                "Save your document, then choose where to store it.")
                                .color(crate::theme::Tokens::get(ui.ctx()).text_dim)).wrap());
                            ui.add_space(8.0);
                            let name_label = ui.label(egui::RichText::new("File name").size(14.0));
                            let mut filename = d.s("filename");
                            let response = ui.add(egui::TextEdit::singleline(&mut filename)
                                .id_salt("dc_save_filename")
                                .desired_width((ui.available_width() - 4.0).max(1.0))
                                .hint_text("Enter file name")).labelled_by(name_label.id);
                            if response.changed() { d.fields.insert("filename".into(), json!(filename)); }
                            ui.add_space(8.0);
                            let options = [("designcraft", "DesignCraft Document (.designcraft)"),''')
    once(d, '                            let idml = d.s("format") == "idml";', '''                            match crate::menus::run::dc_save_filename::full_name(&d.s("filename"), &d.s("format")) {
                                Ok(name) => {
                                    ui.add(egui::Label::new(egui::RichText::new(format!("Save as: {name}"))
                                        .color(crate::theme::Tokens::get(ui.ctx()).text_dim)).wrap());
                                }
                                Err(error) => {
                                    ui.add(egui::Label::new(egui::RichText::new(error)
                                        .color(ui.visuals().error_fg_color)).wrap());
                                }
                            }
                            let idml = d.s("format") == "idml";''')
    once(d, '        let cancel_label = match d.id.as_str() {', '''        let save_name_valid = d.id != "dcSaveAs" ||
            crate::menus::run::dc_save_filename::full_name(&d.s("filename"), &d.s("format")).is_ok();
        let cancel_label = match d.id.as_str() {''')
    once(d, '''                if ui
                    .add(
                        egui::Button::new(crate::rtl::widget(ui, egui::RichText::new(ok_label).color(egui::Color32::WHITE)))
                            .fill(crate::theme::Tokens::get(ui.ctx()).accent_strong),
                    )
                    .clicked()
                    || (!popup_open && !multiline && ui.input(|i| i.key_pressed(egui::Key::Enter)))''', '''                if ui
                    .add_enabled(save_name_valid,
                        egui::Button::new(crate::rtl::widget(ui, egui::RichText::new(ok_label).color(egui::Color32::WHITE)))
                            .fill(crate::theme::Tokens::get(ui.ctx()).accent_strong),
                    )
                    .clicked()
                    || (save_name_valid && !popup_open && !multiline && ui.input(|i| i.key_pressed(egui::Key::Enter)))''')
    once(d, '"androidFormat": d.s("format"), "androidUid": d.fields.get("uid").cloned()', '"androidFormat": d.s("format"), "androidFilename": d.s("filename"), "androidUid": d.fields.get("uid").cloned()')
    print("PASS: filename-first Save As, validation, extension preview and backend name propagation staged")
if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
