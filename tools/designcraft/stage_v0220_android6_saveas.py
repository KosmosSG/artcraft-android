#!/usr/bin/env python3
"""DesignCraft-only Android.6 save format/SAF and hardware Escape overlay."""
from pathlib import Path
import sys

def once(p, old, new):
    s=p.read_text()
    if s.count(old)!=1:
        raise RuntimeError(f"{p}: expected one anchor {old[:100]!r}, got {s.count(old)}")
    p.write_text(s.replace(old,new,1))

def patch(android):
    assert android.name=="designcraft-android" and android.parent.parent.name=="designcraft"
    ui=android.parent.parent/"crates/ui-egui/src"
    once(ui/"services.rs", "pub struct Services {", """pub struct Services {
    #[cfg(target_os = "android")]
    pub dc_save: Option<Box<dyn FnMut(&str, Option<&str>, &[u8], std::sync::mpsc::Sender<Result<String, String>>)>>,""")
    once(ui/"lib.rs", "pub struct DesignApp {", """pub struct DesignApp {
    #[cfg(target_os = "android")]
    dc_pending_save: Option<(u64, u64, std::sync::mpsc::Receiver<Result<String, String>>, Box<dyn FnOnce(&mut DesignApp) -> Result<Value, String>>)>,""")
    once(ui/"app.rs", "        DesignApp {", """        DesignApp {
            #[cfg(target_os = "android")]
            dc_pending_save: None,""")
    once(ui/"app.rs", "    pub fn logic(&mut self, ctx: &egui::Context) {", """    pub fn logic(&mut self, ctx: &egui::Context) {
        #[cfg(target_os = "android")]
        self.dc_poll_save(ctx);""")
    once(ui/"app/file_dialogs.rs", "    pub(crate) fn file_dialogs_pending(&self) -> bool {", """    pub(crate) fn file_dialogs_pending(&self) -> bool {
        #[cfg(target_os = "android")]
        if self.dc_pending_save.is_some() { return true; }""")
    run=ui/"menus/run.rs"
    once(run, '        "app.save" | "app.saveDialog" if app.services.download.is_some()', '''        #[cfg(target_os = "android")]
        "app.saveDialog" if app.services.dc_save.is_some() && p.get("path").is_none() => {
            if app.dc_pending_save.is_some() {
                Err("A save is already in progress".into())
            } else if let Some(format) = p.get("androidFormat").and_then(Value::as_str) {
                if app.session.active().map(|d| d.uid) != p.get("androidUid").and_then(Value::as_u64) {
                    return Some(Err("The document to save is no longer active".into()));
                }
                let format = match format {
                    "idml" => designcraft_engine::SaveFormat::Idml,
                    "designcraft" => designcraft_engine::SaveFormat::Designcraft,
                    _ => return Some(Err("Unsupported save format".into())),
                };
                dc_save_format(app, format, None, Box::new(|_| Ok(Value::Null)))
            } else if let Some(doc) = app.session.active() {
                app.ui.dialog = Some(crate::dialogs::Dialog::new("dcSaveAs", json!({
                    "format": app.session.prefs.save_format.extension(), "uid": doc.uid
                })));
                Ok(Value::Null)
            } else {
                Err("No document".into())
            }
        },
        #[cfg(target_os = "android")]
        "app.save" if app.services.dc_save.is_some() => dc_save_current(app, Box::new(|_| Ok(Value::Null))),
        "app.save" | "app.saveDialog" if app.services.download.is_some()''')
    once(run, """    if app.services.download.is_some() {
        return download_document(app, Box::new(after));
    }""", """    #[cfg(target_os = "android")]
    if app.services.dc_save.is_some() { return dc_save_current(app, Box::new(after)); }
    if app.services.download.is_some() {
        return download_document(app, Box::new(after));
    }""")
    with run.open("a") as f:
        f.write('''
#[cfg(target_os = "android")]
fn dc_save_current(app: &mut DesignApp, after: After) -> Result<Value, String> {
    let path = app.session.active().and_then(|d| d.path.clone()).filter(|p| {
        std::path::Path::new(p).extension().and_then(|s| s.to_str()).is_some_and(
            |s| s.eq_ignore_ascii_case("designcraft") || s.eq_ignore_ascii_case("idml"))
    });
    let format = path.as_deref().map(designcraft_engine::SaveFormat::of_path)
        .unwrap_or(app.session.prefs.save_format);
    dc_save_format(app, format, path, after)
}

#[cfg(target_os = "android")]
fn dc_save_format(app: &mut DesignApp, format: designcraft_engine::SaveFormat, path: Option<String>, after: After) -> Result<Value, String> {
    if app.dc_pending_save.is_some() { return Err("A save is already in progress".into()); }
    guard_idml_loss(app, format == designcraft_engine::SaveFormat::Idml, move |app, answer| {
        let (format, path) = match answer {
            LossyAnswer::Cancel => return Ok(Value::Null),
            LossyAnswer::SaveAsDesigncraft => (designcraft_engine::SaveFormat::Designcraft, None),
            LossyAnswer::SaveAnyway => (format, path),
        };
        app.dc_start_save(format, path, after)
    })
}

#[cfg(target_os = "android")]
impl DesignApp {
    fn dc_start_save(&mut self, format: designcraft_engine::SaveFormat, path: Option<String>, after: After) -> Result<Value, String> {
        if self.dc_pending_save.is_some() { return Err("A save is already in progress".into()); }
        let doc = self.session.active().ok_or("No document")?;
        let (uid, revision) = (doc.uid, doc.revision);
        let name = format!("{}.{}", doc.doc.title, format.extension());
        let cmd = match format {
            designcraft_engine::SaveFormat::Idml => "file.exportIdml",
            designcraft_engine::SaveFormat::Designcraft => "file.serialize",
        };
        let serialized = self.run(cmd, json!({}))?;
        let bytes = designcraft_engine::cmd::base64_decode(serialized["base64"].as_str().ok_or("No save bytes")?);
        if bytes.is_empty() { return Err("No save bytes".into()); }
        let (tx, rx) = std::sync::mpsc::channel();
        let service = self.services.dc_save.as_mut().ok_or("Android save service unavailable")?;
        service(&name, path.as_deref(), &bytes, tx);
        self.dc_pending_save = Some((uid, revision, rx, after));
        Ok(Value::Null)
    }

    pub(crate) fn dc_poll_save(&mut self, ctx: &egui::Context) {
        let Some((_, _, rx, _)) = &self.dc_pending_save else { return };
        let result = match rx.try_recv() {
            Ok(result) => result,
            Err(std::sync::mpsc::TryRecvError::Empty) => {
                ctx.request_repaint_after(std::time::Duration::from_millis(50)); return;
            }
            Err(_) => Err("Android save response lost".into()),
        };
        let Some((uid, revision, _, after)) = self.dc_pending_save.take() else { return };
        match result {
            Err(error) => self.status(error),
            Ok(path) => {
                if !self.session.active().is_some_and(|d| d.uid == uid && d.revision == revision) {
                    self.status("Saved the earlier version; current work remains open.");
                    return;
                }
                if let Some(doc) = self.session.active_mut() {
                    doc.path = Some(path);
                    doc.saved_revision = revision;
                    doc.saved_doc = doc.doc.clone();
                }
                self.status("Document saved");
                if let Err(error) = after(self) { self.status(error); }
            }
        }
        ctx.request_repaint();
    }
}
''')
    d=ui/"dialogs.rs"
    once(d, '        "idmlLoss" => crate::i18n::tr(&app.ui.language, "Save as IDML"),', '''        "dcSaveAs" => "Save As".into(),
        "idmlLoss" => crate::i18n::tr(&app.ui.language, "Save as IDML"),''')
    once(d, '                    "idmlLoss" => {\n                        idml_loss_text', '''                    "dcSaveAs" => {
                        ui.label("File format");
                        combo(ui, &mut d, "format", &[("designcraft", "DesignCraft (.designcraft)"), ("idml", "InDesign interchange (.idml)")]);
                        ui.add_space(8.0);
                        ui.label(if d.s("format") == "idml" { "IDML may not retain all DesignCraft features." } else { "Preserves editable DesignCraft document content." });
                    }
                    "idmlLoss" => {
                        idml_loss_text''')
    once(d, '            "idmlLoss" => crate::i18n::tr(&app.ui.language, "Save Anyway").to_string(),', '''            "dcSaveAs" => "Choose location…".to_string(),
            "idmlLoss" => crate::i18n::tr(&app.ui.language, "Save Anyway").to_string(),''')
    once(d, 'fn confirm_part1(app: &mut DesignApp, d: Dialog) -> Result<Value, String> {\n    match d.id.as_str() {', '''fn confirm_part1(app: &mut DesignApp, d: Dialog) -> Result<Value, String> {
    match d.id.as_str() {
        "dcSaveAs" => app.run("app.saveDialog", json!({"androidFormat": d.s("format"), "androidUid": d.fields.get("uid").cloned()})),''')
    host=android/"src/lib.rs"
    once(host, '    saves: Mutex<HashMap<u64, Vec<u8>>>,', '''    saves: Mutex<HashMap<u64, Vec<u8>>>,
    dc_save_replies: Mutex<HashMap<u64, (String, std::sync::mpsc::Sender<Result<String, String>>)>>,''')
    once(host, '    let save_state = Arc::clone(&state);', '''    let save_state = Arc::clone(&state);
    let dc_state = Arc::clone(&state);
    let dc_bridge = bridge.clone_ref();''')
    once(host, '        download: Some(Box::new(move |name: &str, bytes: &[u8]| {', '''        dc_save: Some(Box::new(move |name, existing, bytes, reply| {
            if let Some(path) = existing {
                let result = saf_write_and_commit(&dc_bridge, path, bytes).map(|_| path.to_owned());
                let _ = reply.send(result);
                return;
            }
            let id = saf_next_id(&dc_state);
            dc_state.saves.lock().unwrap_or_else(|e| e.into_inner()).insert(id, bytes.to_vec());
            dc_state.dc_save_replies.lock().unwrap_or_else(|e| e.into_inner()).insert(id, (name.to_owned(), reply));
            if let Err(error) = dc_bridge.request_save(id, name) {
                dc_state.saves.lock().unwrap_or_else(|e| e.into_inner()).remove(&id);
                if let Some((_, reply)) = dc_state.dc_save_replies.lock().unwrap_or_else(|e| e.into_inner()).remove(&id) {
                    let _ = reply.send(Err(error));
                }
            }
        })),
        download: Some(Box::new(move |name: &str, bytes: &[u8]| {''')
    once(host, '        match (kind, status) {', '''        if kind == "save" {
            let pending = state.dc_save_replies.lock().unwrap_or_else(|e| e.into_inner()).remove(&id);
            if let Some((name, reply)) = pending {
                let bytes = state.saves.lock().unwrap_or_else(|e| e.into_inner()).remove(&id);
                let result = (|| -> Result<String, String> {
                    if status != "ok" { return Err(if status == "cancel" { "Save cancelled".into() } else {
                        value.get("message").and_then(serde_json::Value::as_str).unwrap_or("Android save failed").to_owned()
                    }); }
                    let path = value.get("path").and_then(serde_json::Value::as_str).ok_or("No save destination")?;
                    let expected = std::path::Path::new(&name).extension().and_then(|s| s.to_str()).ok_or("Missing format")?;
                    let actual = std::path::Path::new(path).extension().and_then(|s| s.to_str()).unwrap_or("");
                    if !actual.eq_ignore_ascii_case(expected) { return Err(format!("Choose a filename ending in .{expected}")); }
                    std::fs::write(path, bytes.ok_or("Missing save data")?).map_err(|e| e.to_string())?;
                    let committed = bridge.commit(path)?;
                    if committed != "OK" { return Err(format!("Android provider did not acknowledge save: {committed}")); }
                    Ok(path.to_owned())
                })();
                let _ = reply.send(result);
                continue;
            }
        }
        match (kind, status) {''')
    java=list((android/"java").rglob("DesignCraftActivity.java"))
    assert len(java)==1
    java=java[0]
    once(java, '    @Override public boolean dispatchKeyEvent(KeyEvent event) {', '''    // Hardware Escape belongs to the editor, not Android's Back dispatcher.
    private boolean dcHandleEscape(KeyEvent event) {
        if (event == null || event.getKeyCode() != KeyEvent.KEYCODE_ESCAPE) return false;
        if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0 && event.hasNoModifiers()) {
            dcEscapeAction.set(1);
            if (imeWanted) {
                imeWanted = false;
                if (imeView != null) {
                    android.view.inputmethod.InputMethodManager imm = getSystemService(android.view.inputmethod.InputMethodManager.class);
                    if (imm != null) imm.hideSoftInputFromWindow(imeView.getWindowToken(), 0);
                    imeView.clearFocus();
                    imeView.setFocusable(false);
                    imeView.setFocusableInTouchMode(false);
                    imeView.setVisibility(android.view.View.GONE);
                }
                dcFocusNativeSurface();
            }
        }
        return true;
    }
    @Override public boolean onKeyDown(int code, KeyEvent event) {
        return dcHandleEscape(event) || super.onKeyDown(code, event);
    }
    @Override public boolean onKeyUp(int code, KeyEvent event) {
        return dcHandleEscape(event) || super.onKeyUp(code, event);
    }
    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        if (dcHandleEscape(event)) return true;''')
    once(java, '                Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);', '''                if (requestIds.containsKey(REQ_SAVE)) {
                    enqueueError(id, "save", "A save picker is already open");
                    return;
                }
                Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);''')
    once(java, '        if (lower.endsWith(".png")) return "image/png";', '''        if (lower.endsWith(".designcraft")) return "application/x-designcraft";
        if (lower.endsWith(".idml")) return "application/vnd.adobe.indesign-idml-package";
        if (lower.endsWith(".png")) return "image/png";''')
    wrapper=android/"src/v016_android.rs"
    once(wrapper, '    let mut escape = bridge.dc_escape_action().is_ok_and(|value| value != 0);', '''    let mut escape = bridge.dc_escape_action().is_ok_and(|value| value != 0);
    // Deliver the Java-consumed key to egui's active dialog/palette/canvas.
    if escape && !raw.events.iter().any(|e| matches!(e, egui::Event::Key { key: egui::Key::Escape, pressed: true, .. })) {
        raw.events.push(egui::Event::Key { key: egui::Key::Escape, physical_key: Some(egui::Key::Escape),
            pressed: true, repeat: false, modifiers: egui::Modifiers::NONE });
        raw.events.push(egui::Event::Key { key: egui::Key::Escape, physical_key: Some(egui::Key::Escape),
            pressed: false, repeat: false, modifiers: egui::Modifiers::NONE });
    }''')
    once(wrapper, '    if escape && !dialog && app.ui.palette.is_none() {', '    if escape && app.ui.dialog.is_none() && app.ui.palette.is_none() {')
    print("PASS: DesignCraft format selector, provider acknowledgement and ESC overlay staged")

if __name__=="__main__":
    patch(Path(sys.argv[1]).resolve())
