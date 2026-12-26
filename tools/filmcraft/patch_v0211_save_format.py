#!/usr/bin/env python3
"""Android-only FilmCraft Save As format selector; reuse upstream command and SAF routes."""
from pathlib import Path
import sys

def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError("Save As source anchor drift: " + old[:100])
    return s.replace(old, new, 1)

def patch_ui(root):
    ui = root / "crates/ui-egui/src"
    p = ui / "lib.rs"
    s = p.read_text()
    s = once(s, "    RevertConfirm,\n", "    RevertConfirm,\n    #[cfg(target_os = \"android\")]\n    AndroidSaveFormat,\n")
    p.write_text(s)
    # Existing busy predicate is private to native_dialogs; allow the menu guard to reuse it.
    p = ui / "native_dialogs.rs"
    s = p.read_text()
    s = once(s, "    fn dialog_busy(&self) -> bool {", "    pub(crate) fn dialog_busy(&self) -> bool {")
    p.write_text(s)
    p = ui / "menus.rs"
    s = p.read_text()
    anchor = "    // File dialogs for commands that need a path.\n"
    s = once(s, anchor, '''    // Explicit Save As only. First Save and D/C/S continue to save an editable project.
    #[cfg(target_os = "android")]
    if menu && id == "file.saveAs" && params.get("path").is_none() {
        if app.dialog_busy() || app.dialog.is_some() {
            return Err("A dialog is already open".into());
        }
        filmcraft_engine::find_command(id).map_or(Ok(()), |c| (c.enabled)(&app.session))?;
        let initial = app.session.path.as_deref()
            .and_then(|path| std::path::Path::new(path).file_stem())
            .and_then(|stem| stem.to_str())
            .unwrap_or(&app.session.project.name)
            .chars().map(|c| if matches!(c, '/' | '\\\\' | ':' | '*' | '?' | '"' | '<' | '>' | '|') || c.is_control() { '_' } else { c }).collect::<String>();
        ctx.data_mut(|d| {
            d.insert_temp(egui::Id::new("fc.android.save_format"), 0usize);
            d.insert_temp(egui::Id::new("fc.android.save_name"), if initial.trim().is_empty() { "Untitled".to_string() } else { initial });
        });
        app.dialog = Some(crate::Dialog::AndroidSaveFormat);
        ctx.request_repaint();
        return Ok(json!({"dialog": "androidSaveFormat"}));
    }
''' + anchor)
    p.write_text(s)
    p = ui / "panels/dialogs.rs"
    s = p.read_text()
    anchor = "        Dialog::NewSequence | Dialog::Preferences | Dialog::Recovery | Dialog::RevertConfirm => {}"
    s = once(s, anchor, '''        #[cfg(target_os = "android")]
        Dialog::AndroidSaveFormat => {}
''' + anchor)
    p.write_text(s)
    p = ui / "panels/file_dialogs.rs"
    s = p.read_text()
    anchor = "        Dialog::Preferences => Some(crate::panels::settings::show(app, ctx)),"
    s = once(s, anchor, '''        #[cfg(target_os = "android")]
        Dialog::AndroidSaveFormat => Some(show_android_save_format(app, ctx)),
''' + anchor)
    s += r'''

// Resolve a single filename component, not a filesystem path. Preserve internal dots.
#[cfg(target_os = "android")]
fn android_save_stem(input: &str) -> Option<String> {
    let mut stem = input.trim();
    if stem.is_empty() || stem == "." || stem == ".." || stem.chars().any(|c|
        matches!(c, '/' | '\\' | ':' | '*' | '?' | '"' | '<' | '>' | '|') || c.is_control()) {
        return None;
    }
    // If the user types a known format suffix, the selected format takes precedence.
    let lower = stem.to_ascii_lowercase();
    for suffix in [".fcproj", ".otio", ".xml", ".fcpxml", ".edl", ".aaf", ".omf", ".ale",
        ".mp4", ".mov", ".mkv", ".webm", ".wav", ".mp3", ".aac", ".flac", ".avi", ".mxf", ".m4a", ".aiff"] {
        if lower.ends_with(suffix) {
            stem = stem[..stem.len() - suffix.len()].trim();
            break;
        }
    }
    if stem.is_empty() || stem == "." || stem == ".." || stem.ends_with('.') || stem.len() > 220 {
        None
    } else { Some(stem.to_owned()) }
}

// Every choice uses a real, existing encoder/export command. Never rename project bytes.
#[cfg(target_os = "android")]
fn show_android_save_format(app: &mut FilmcraftApp, ctx: &egui::Context) -> bool {
    const FORMATS: &[(&str, &str)] = &[
        ("FilmCraft Project (.fcproj)", "file.saveAs"),
        ("OpenTimelineIO (.otio)", "file.exportOtio"),
        ("Final Cut Pro XML (.xml)", "file.exportFcp7Xml"),
        ("Final Cut Pro (.fcpxml)", "file.exportFcpxml"),
        ("Edit Decision List (.edl)", "file.exportEdl"),
        ("Advanced Authoring Format (.aaf)", "file.exportAaf"),
        ("Open Media Framework (.omf)", "file.exportOmf"),
        ("Avid Log Exchange (.ale)", "file.exportAle"),
        ("Video / audio — Export settings", "file.exportMedia"),
    ];
    const EXTENSIONS: &[&str] = &["fcproj", "otio", "xml", "fcpxml", "edl", "aaf", "omf", "ale", ""];
    let key = egui::Id::new("fc.android.save_format");
    let name_key = egui::Id::new("fc.android.save_name");
    let mut name = ctx.data(|d| d.get_temp::<String>(name_key)).unwrap_or_else(|| "Untitled".into());
    let mut choice = ctx.data(|d| d.get_temp::<usize>(key)).unwrap_or(0).min(FORMATS.len()-1);
    let mut accepted = false;
    let mut cancelled = false;
    let t = app.tokens;
    let response = egui::Modal::new(egui::Id::unique("android-save-format-modal"))
        .frame(egui::glass::frame(ctx,modal_frame(&t),false,20)).show(ctx, |ui| {
        if egui::glass::panel_active(ctx) { egui::glass::light_visuals(ui); }
        ui.set_width(320.0);
        Frame::new().inner_margin(Margin::same(20)).show(ui, |ui| {
            ui.label(RichText::new("Save As").size(20.0).strong().color(t.text));
            ui.add_space(10.0);
            ui.label("File name");
            ui.add(egui::TextEdit::singleline(&mut name)
                .id(egui::Id::unique("fc-android-save-name-input"))
                .desired_width(280.0).hint_text("Enter file name"));
            ui.add_space(8.0);
            ui.label("File format");
            egui::ComboBox::from_id_salt("fc-save-format-dropdown")
                .selected_text(FORMATS[choice].0).width(280.0).show_ui(ui, |ui| {
                for (i, (label, command)) in FORMATS.iter().enumerate() {
                    let enabled = filmcraft_engine::find_command(command)
                        .is_none_or(|c| (c.enabled)(&app.session).is_ok());
                    ui.add_enabled_ui(enabled, |ui| {
                        ui.selectable_value(&mut choice, i, *label);
                    });
                }
            });
            ui.add_space(8.0);
            let stem = android_save_stem(&name);
            if let Some(stem) = &stem {
                let preview = if EXTENSIONS[choice].is_empty() {
                    format!("File name: {stem} (extension from export settings)")
                } else { format!("File name: {stem}.{}", EXTENSIONS[choice]) };
                ui.label(RichText::new(preview).size(12.0).color(t.text_dim));
            } else {
                ui.label(RichText::new("Enter a valid file name (no path separators or reserved characters).").size(12.0).color(t.text));
            }
            let hint = if choice == 0 {
                "Keeps the editable project, timeline, tracks and media references."
            } else if FORMATS[choice].1 == "file.exportMedia" {
                "Choose the video/audio format and render settings next. The project stays unchanged."
            } else {
                "Exports a separate interchange file. Not every FilmCraft edit or effect is supported by this format."
            };
            ui.label(RichText::new(hint).size(12.0).color(t.text_dim));
            ui.add_space(16.0);
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                let label = if choice == 0 { "Save" } else { "Continue" };
                let enabled = stem.is_some() && filmcraft_engine::find_command(FORMATS[choice].1)
                    .is_none_or(|c| (c.enabled)(&app.session).is_ok());
                ui.add_enabled_ui(enabled, |ui| {
                    if button(app, ui, "android.saveFormat.continue", label, true) { accepted = true; }
                });
                if button(app, ui, "android.saveFormat.cancel", "Cancel", false) { cancelled = true; }
            });
        });
    });
    ctx.data_mut(|d| { d.insert_temp(key, choice); d.insert_temp(name_key, name.clone()); });
    if cancelled || (!accepted && (response.should_close() || crate::framework::escape_pressed(ctx))) {
        return false;
    }
    if !accepted { return true; }
    let Some(stem) = android_save_stem(&name) else { return true; };
    app.dialog = None;
    let command = FORMATS[choice].1;
    let result = match command {
        "file.exportMedia" => {
            let result = crate::menus::invoke(app, ctx, command, json!({}));
            if result.is_ok() {
                app.ui.export.file_name = stem;
                app.ui.export.for_sequence = app.session.state.active_sequence.map(|seq| seq.0);
            }
            result
        }
        "file.exportAaf" | "file.exportOmf" => {
            crate::panels::interchange_export::open_named(app, ctx, command,
                Some(format!("{stem}.{}", EXTENSIONS[choice])))
        }
        _ => {
            let filename = format!("{stem}.{}", EXTENSIONS[choice]);
            app.file_dialog(command, &json!({"androidSuggestedName": filename}))
        }
    };
    if let Err(error) = result { app.ui.status = error; }
    false
}
'''
    p.write_text(s)

    # Pass the filename only as a picker suggestion; never bypass the selected destination.
    p = ui / "app/files.rs"
    s = p.read_text()
    anchor = '                let cmd = if id == "file.saveCopy" { "file.saveCopy" } else { "file.saveAs" };'
    s = once(s, anchor, '''                #[cfg(target_os = "android")]
                let suggested = params.get("androidSuggestedName").and_then(Value::as_str)
                    .map(str::to_owned).unwrap_or(suggested);
''' + anchor)
    anchor = '        let mut p = params.as_object().cloned().unwrap_or_default();\n        let id = id.to_string();\n        self.pick(FileDialog::save_as(filter, &[ext], &format!("{stem}.{ext}")), move |app, paths| {'
    s = once(s, anchor, '''        let mut p = params.as_object().cloned().unwrap_or_default();
        let suggested = format!("{stem}.{ext}");
        #[cfg(target_os = "android")]
        let suggested = p.remove("androidSuggestedName").and_then(|value| value.as_str().map(str::to_owned))
            .unwrap_or(suggested);
        let id = id.to_string();
        self.pick(FileDialog::save_as(filter, &[ext], &suggested), move |app, paths| {''')
    p.write_text(s)

    # AAF and OMF keep the original settings flow and carry the selected filename in the draft.
    p = ui / "panels/interchange_export.rs"
    s = p.read_text()
    s = once(s, '    omf: bool,\n    title: String,', '    omf: bool,\n    title: String,\n    suggested_name: Option<String>,')
    anchor = 'pub fn open(app: &mut FilmcraftApp, ctx: &egui::Context, id: &str) -> Result<Value, String> {\n    let omf = id == "file.exportOmf";'
    s = once(s, anchor, '''pub fn open(app: &mut FilmcraftApp, ctx: &egui::Context, id: &str) -> Result<Value, String> {
    open_named(app, ctx, id, None)
}

pub(crate) fn open_named(app: &mut FilmcraftApp, ctx: &egui::Context, id: &str, suggested_name: Option<String>) -> Result<Value, String> {
    filmcraft_engine::find_command(id).map_or(Ok(()), |c| (c.enabled)(&app.session))?;
    let omf = id == "file.exportOmf";''')
    s = once(s, '        omf,\n        title,', '        omf,\n        title,\n        suggested_name,')
    s = once(s, '        let suggested = format!("{stem}.{ext}");',
        '        let suggested = d.suggested_name.clone().unwrap_or_else(|| format!("{stem}.{ext}"));')
    p.write_text(s)

def patch_saf(builder):
    p = builder / "templates/android/SafActivity.java"
    s = p.read_text()
    anchor = '                File stage = newStageFile(name, uri);\n                rememberUri(stage, uri);\n                enqueueSave(id, stage.getAbsolutePath());'
    s = once(s, anchor, '''                // Preserve the selected format's suffix and SAF URI mapping together.
                // Otherwise the Rust extension helper could write a different, unmapped path.
                String suggested = suggestedNames.get(id);
                String suffix = fcSelectedSaveSuffix(suggested);
                if (suffix != null && !name.toLowerCase(java.util.Locale.ROOT).endsWith(suffix)) {
                    Uri renamed = DocumentsContract.renameDocument(getContentResolver(), uri, name + suffix);
                    if (renamed == null) throw new java.io.IOException("Please use the selected file format extension: " + suffix);
                    uri = renamed;
                    persistPermission(uri, data);
                    name = displayName(uri);
                    if (name == null || !name.toLowerCase(java.util.Locale.ROOT).endsWith(suffix))
                        throw new java.io.IOException("The document provider did not accept the selected extension: " + suffix);
                }
                File stage = newStageFile(name, uri);
                rememberUri(stage, uri);
                enqueueSave(id, stage.getAbsolutePath());''')
    anchor = "    private static String mimeFor(String fileName) {"
    s = once(s, anchor, '''    private static String fcSelectedSaveSuffix(String name) {
        if (name == null) return null;
        String lower = name.toLowerCase(java.util.Locale.ROOT);
        for (String suffix : new String[] {".fcproj", ".otio", ".xml", ".fcpxml", ".edl", ".aaf", ".omf", ".ale"}) {
            if (lower.endsWith(suffix)) return suffix;
        }
        return null;
    }

''' + anchor)
    # Generic MIME for uncommon interchange extensions avoids providers auto-appending .txt/.json.
    s = once(s, '        if (lower.endsWith(".json")) return "application/json";',
             '        if (lower.endsWith(".xml")) return "application/xml";\n        if (lower.endsWith(".json")) return "application/json";')
    # SAF failure must be visible even though the existing bridge converts cancellation/error to no path.
    anchor = '            } catch (Exception e) {\n                enqueueError(id, kind, e.toString());\n            } finally {\n                suggestedNames.remove(id);'
    s = once(s, anchor, '''            } catch (Exception e) {
                android.widget.Toast.makeText(this, "Could not save document: " + e.getMessage(), android.widget.Toast.LENGTH_LONG).show();
                enqueueError(id, kind, e.toString());
            } finally {
                suggestedNames.remove(id);''')
    p.write_text(s)

if __name__ == "__main__":
    builder = Path(sys.argv[1]).resolve()
    if builder.name != "filmcraft-builder":
        raise SystemExit("Only the isolated FilmCraft builder may be patched")
    patch_ui(builder / "source/filmcraft")
    patch_saf(builder)
    print("PASS: Android Save As format selector, existing export dispatch and native SAF extension mapping staged")
