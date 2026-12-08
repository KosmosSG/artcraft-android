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
        ctx.data_mut(|d| d.insert_temp(egui::Id::new("fc.android.save_format"), 0usize));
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
    let key = egui::Id::new("fc.android.save_format");
    let mut choice = ctx.data(|d| d.get_temp::<usize>(key)).unwrap_or(0).min(FORMATS.len()-1);
    let mut accepted = false;
    let mut cancelled = false;
    let t = app.tokens;
    let response = egui::Modal::new(egui::Id::unique("android-save-format-modal"))
        .frame(modal_frame(&t)).show(ctx, |ui| {
        ui.set_width(320.0);
        Frame::new().inner_margin(Margin::same(20)).show(ui, |ui| {
            ui.label(RichText::new("Save As").size(20.0).strong().color(t.text));
            ui.add_space(10.0);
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
                if button(app, ui, "android.saveFormat.continue", label, true) { accepted = true; }
                if button(app, ui, "android.saveFormat.cancel", "Cancel", false) { cancelled = true; }
            });
        });
    });
    ctx.data_mut(|d| d.insert_temp(key, choice));
    if cancelled || (!accepted && (response.should_close() || crate::framework::escape_pressed(ctx))) {
        return false;
    }
    if !accepted { return true; }
    app.dialog = None;
    let command = FORMATS[choice].1;
    let result = if choice == 0 {
        app.file_dialog("file.saveAs", &json!({}))
    } else {
        crate::menus::invoke(app, ctx, command, json!({}))
    };
    if let Err(error) = result { app.ui.status = error; }
    false
}
'''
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
