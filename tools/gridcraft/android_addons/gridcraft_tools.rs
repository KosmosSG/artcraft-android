//! GRIDCRAFT_ANDROID_TOOLS_V1 — shell-only enhancements; upstream spreadsheet crates unchanged.
//! Java owns SAF folder grants and network IO; this module only drives the native UI via JNI.
//! Imported fonts reload through the official catalog on a worker, then rebind worksheet fonts.
use android_activity::AndroidApp;
use jni::{JavaVM, jni_sig, jni_str, objects::{JObject, JString, JValue}};
use std::sync::Arc;

pub struct GridCraftTools {
    font_scan: Option<std::sync::mpsc::Receiver<String>>,
    catalog_status: String,
    app: AndroidApp,
    vm: Arc<JavaVM>,
    pub font_status: String,
    pub update_status: String,
    installed_version: String,
    release_url: Option<String>,
    install_available: bool,
    checking: bool,
    check_started_at: Option<std::time::Instant>,
    startup_loaded: bool,
    startup_check: bool,
    font_request_pending: bool,
    font_request_started: Option<std::time::Instant>,
    feedback_message: Option<String>,
    feedback_until: Option<std::time::Instant>,
    stylus_wheel: crate::gridcraft_stylus_wheel::Wheel,
    wheel_android_ready: bool,
}
impl GridCraftTools {
    pub fn close_shortcut(&self, inner: &mut gridcraft_ui_egui::SheetApp, ctx: &eframe::egui::Context) {
        // GC_ANDROID_CTRL_Z_V1: dispatch one official spreadsheet Undo for
        // each hardware Ctrl+Z chord. Java consumes both key edges, preventing
        // a second native egui Undo or a literal "z" in a focused cell.
        let undo = self.vm.attach_current_thread(|env| -> jni::errors::Result<bool> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let result = env.call_method(&*activity, jni_str!("gcTakeUndoShortcut"),
                jni_sig!("()Z"), &[]);
            if result.is_err() { env.exception_clear(); }
            result?.z()
        }).unwrap_or(false);
        if undo && inner.session.active().is_some() {
            // Undo must see the most recent committed worksheet operation.
            // Ctrl+Z from a focused cell first commits its pending edit;
            // no-history is a harmless no-op, not a scary error toast.
            if !inner.commit_edit(0, 0, false, false) {
                ctx.request_repaint();
                return;
            }
            match inner.run("edit.undo", serde_json::json!({})) {
                Ok(_) => {}
                Err(e) if e.contains("nothing to undo") ||
                    e.contains("is not available right now") => {}
                Err(e) => log::warn!("GridCraft Ctrl+Z Undo: {e}"),
            }
            ctx.request_repaint();
            return;
        }
        // GC_ANDROID_CTRL_Q_V1: request native, guarded quit — do not use
        // Activity.finish(), which would bypass unsaved changes and relaunch.
        let quit = self.vm.attach_current_thread(|env| -> jni::errors::Result<bool> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let result = env.call_method(&*activity, jni_str!("gcTakeQuitShortcut"), jni_sig!("()Z"), &[]);
            if result.is_err() { env.exception_clear(); }
            result?.z()
        }).unwrap_or(false);
        if quit {
            inner.request_quit(ctx);
            ctx.request_repaint();
            return;
        }
        // GC_ANDROID_SAVE_AS_SHORTCUT_V1: forward Ctrl+Shift+S from Java
        // to GridCraft's official File > Save As action, which calls SAF's
        // asynchronous download/save picker on Android. Do not use file.save
        // directly: that would overwrite an existing document instead.
        let save_as = self.vm.attach_current_thread(|env| -> jni::errors::Result<bool> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let result = env.call_method(&*activity, jni_str!("gcTakeSaveAsShortcut"), jni_sig!("()Z"), &[]);
            if result.is_err() { env.exception_clear(); }
            result?.z()
        }).unwrap_or(false);
        if save_as {
            if inner.session.active().is_some() && inner.commit_edit(0, 0, false, false) {
                inner.open_dialog("saveAs", serde_json::json!({}));
            }
            ctx.request_repaint();
            return;
        }
        // Capture Ctrl+W from Java even when the Android IME owns cell focus.
        let triggered = self.vm.attach_current_thread(|env| -> jni::errors::Result<bool> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let result = env.call_method(&*activity, jni_str!("gcTakeCloseShortcut"), jni_sig!("()Z"), &[]);
            if result.is_err() { env.exception_clear(); }
            result?.z()
        }).unwrap_or(false);
        if !triggered { return; }
        // Commit the in-progress cell before deciding whether workbook is dirty.
        // On validation error, preserve the editor and show its message instead.
        if !inner.commit_edit(0, 0, false, false) { ctx.request_repaint(); return; }
        inner.run_or_alert("file.close", serde_json::json!({}));
        ctx.request_repaint();
    }
    pub fn editor_escape(&self, inner: &mut gridcraft_ui_egui::SheetApp, ctx: &eframe::egui::Context) {
        let active = inner.android_editor_escape_active();
        let result = self.vm.attach_current_thread(|env| -> jni::errors::Result<bool> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let result = env.call_method(&*activity, jni_str!("gcEditorEscape"), jni_sig!("(Z)Z"), &[JValue::Bool(active.into())]);
            if result.is_err() { env.exception_clear(); }
            result?.z()
        });
        let native_press = result.unwrap_or(false);
        if inner.android_handle_editor_escape(ctx, native_press) {
            let _ = self.vm.attach_current_thread(|env| -> jni::errors::Result<()> {
                let raw = self.app.activity_as_ptr() as jni::sys::jobject;
                let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
                let result = env.call_method(&*activity, jni_str!("imeHide"), jni_sig!("()V"), &[]);
                if result.is_err() { env.exception_clear(); }
                result.map(|_| ())
            });
        }
        else if native_press {
            ctx.input_mut(|input| {
                if !input.events.iter().any(|event| matches!(event,
                    eframe::egui::Event::Key { key: eframe::egui::Key::Escape, pressed: true, .. })) {
                    for pressed in [true, false] {
                        input.events.push(eframe::egui::Event::Key {
                            key: eframe::egui::Key::Escape, physical_key: None,
                            pressed, repeat: false, modifiers: eframe::egui::Modifiers::NONE,
                        });
                    }
                }
            });
            ctx.request_repaint();
        }
        ctx.request_repaint_after(std::time::Duration::from_millis(if active { 16 } else { 100 }));
    }
    pub fn unsaved_dialog(&self, active: bool, ctx: &eframe::egui::Context) {
        if !active { ctx.data_mut(|d| d.remove::<u8>(eframe::egui::Id::new("gridcraft.unsaved.dcs"))); }
        let vm = unsafe { JavaVM::from_raw(self.app.vm_as_ptr() as *mut _) };
        let result = vm.attach_current_thread(|env| -> jni::errors::Result<i32> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let result = env.call_method(&*activity, jni_str!("gcUnsavedDialog"), jni_sig!("(Z)I"), &[JValue::Bool(active.into())]);
            if result.is_err() { env.exception_clear(); }
            result?.i()
        });
        if let Ok(action @ 1..=3) = result {
            if active { ctx.data_mut(|d| d.insert_temp(eframe::egui::Id::new("gridcraft.unsaved.dcs"), action as u8)); }
        }
        if active { ctx.request_repaint_after(std::time::Duration::from_millis(16)); }
    }
    pub fn new(app: &AndroidApp) -> Self {
        // SAFETY: AndroidApp owns this live JavaVM for the lifetime of the native activity.
        let vm = unsafe { JavaVM::from_raw(app.vm_as_ptr() as *mut _) };
        Self {
            font_scan: None, catalog_status: "Open Detected font families to inspect the catalog.".into(),
            app: app.clone(), vm: Arc::new(vm),
            font_status: "Import TTF/OTF or choose ArtCraft-Fonts; families refresh automatically.".into(),
            update_status: "Manual update check available; no automatic APK installation.".into(),
            installed_version: String::new(),
            release_url: None, install_available: false, checking: false, check_started_at: None,
            startup_loaded: false, startup_check: false,
            font_request_pending: false, font_request_started: None,
            feedback_message: None, feedback_until: None,
            stylus_wheel: crate::gridcraft_stylus_wheel::Wheel::new(),
            wheel_android_ready: false,
        }
    }
    fn send(&self, action: Action) -> Result<(), String> {
        self.vm.attach_current_thread(|env| -> jni::errors::Result<()> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            // SAFETY: The activity global reference belongs to AndroidApp; this is a borrowed JNI view.
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let result = match action {
                Action::Import => env.call_method(&*activity, jni_str!("gcImportFont"), jni_sig!("()V"), &[]),
                Action::SelectFolder => env.call_method(&*activity, jni_str!("gcSelectSharedFolder"), jni_sig!("()V"), &[]),
                Action::RefreshFolder => env.call_method(&*activity, jni_str!("gcRefreshSharedFolder"), jni_sig!("()V"), &[]),
                Action::StartupCheck => env.call_method(&*activity, jni_str!("gcStartIfEnabled"), jni_sig!("()V"), &[]),
                Action::CheckUpdates => env.call_method(&*activity, jni_str!("gcCheckForUpdates"), jni_sig!("()V"), &[]),
                Action::DownloadInstall => env.call_method(&*activity, jni_str!("gcDownloadAndInstallUpdate"), jni_sig!("()V"), &[]),
            };
            if result.is_err() { env.exception_clear(); }
            result?;
            Ok(())
        }).map_err(|e| format!("Android integration unavailable: {e}"))
    }
    fn read_installed_version(&self) -> Result<String, String> {
        self.vm.attach_current_thread(|env| -> jni::errors::Result<String> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let value = env.call_method(&*activity, jni_str!("gcInstalledVersion"), jni_sig!("()Ljava/lang/String;"), &[])?.l()?;
            let value = JString::cast_local(env, value)?;
            Ok(value.try_to_string(env)?)
        }).map_err(|e| format!("Cannot read installed version: {e}"))
    }
    fn read_startup(&self) -> Result<bool, String> {
        self.vm.attach_current_thread(|env| -> jni::errors::Result<bool> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            env.call_method(&*activity, jni_str!("gcStartupChecksEnabled"), jni_sig!("()Z"), &[])?.z()
        }).map_err(|e| format!("Cannot read update preference: {e}"))
    }
    fn write_startup(&self, enabled: bool) -> Result<(), String> {
        self.vm.attach_current_thread(|env| -> jni::errors::Result<()> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            env.call_method(&*activity, jni_str!("gcSetStartupChecks"), jni_sig!("(Z)V"), &[JValue::Bool(enabled)])?;
            Ok(())
        }).map_err(|e| format!("Cannot save update preference: {e}"))
    }
    fn open_release(&self, url: &str) -> Result<(), String> {
        if !url.starts_with("https://github.com/KosmosSG/artcraft-android/releases/tag/gridcraft-v") {
            return Err("The release link is not an official GridCraft URL".into());
        }
        self.vm.attach_current_thread(|env| -> jni::errors::Result<()> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let name = JObject::from(env.new_string(url)?);
            env.call_method(&*activity, jni_str!("gcOpenUpdatePage"), jni_sig!("(Ljava/lang/String;)V"), &[JValue::Object(&name)])?;
            Ok(())
        }).map_err(|e| format!("Cannot open release page: {e}"))
    }
    fn read_result(&self) -> Result<Option<String>, String> {
        self.vm.attach_current_thread(|env| -> jni::errors::Result<Option<String>> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let value = env.call_method(&*activity, jni_str!("gcPollResult"), jni_sig!("()Ljava/lang/String;"), &[])?.l()?;
            if value.is_null() { return Ok(None); }
            let value = JString::cast_local(env, value)?;
            Ok(Some(value.try_to_string(env)?))
        }).map_err(|e| format!("Cannot poll GridCraft Android tools: {e}"))
    }
    fn notify(&mut self, message: String) {
        self.feedback_message = Some(message);
        self.feedback_until = Some(std::time::Instant::now() + std::time::Duration::from_secs(7));
    }
    fn refresh_catalog(&mut self) {
        // The Java worker serializes imports; replace the receiver so the newest
        // request owns feedback. Catalog scans are serialized independently.
        let (tx, rx) = std::sync::mpsc::channel();
        self.font_scan = Some(rx);
        self.catalog_status = "Scanning saved fonts with GridCraft's font engine…".into();
        let spawn = std::thread::Builder::new().name("gridcraft-font-refresh".into()).spawn(move || {
            static SCAN: std::sync::Mutex<()> = std::sync::Mutex::new(());
            let _guard = SCAN.lock().unwrap_or_else(|e| e.into_inner());
            use gridcraft_ui_egui::fonts;
            fonts::reload_catalog();
            let root = std::env::var_os("HOME").map(std::path::PathBuf::from)
                .unwrap_or_default().join("ArtCraft-Fonts");
            let active = [root.join("artcraft-imported"), root.join("artcraft-shared")];
            let faces: Vec<_> = fonts::catalog().iter()
                .filter(|f| active.iter().any(|dir| f.path.starts_with(dir))).cloned().collect();
            let mut families: Vec<_> = faces.iter().map(|f| f.family.clone()).collect();
            families.sort(); families.dedup();
            let mut paths: Vec<_> = faces.iter().map(|f| f.path.clone()).collect();
            paths.sort(); paths.dedup();
            let saved = active.iter().filter_map(|d| std::fs::read_dir(d).ok())
                .flatten().flatten().filter(|e| e.path().extension().and_then(|x| x.to_str())
                    .is_some_and(|x| x.eq_ignore_ascii_case("ttf") || x.eq_ignore_ascii_case("otf"))).count();
            let mut definitions = egui::FontDefinitions::default();
            let mut lines = vec![format!("Saved files: {saved}; catalog files: {}; detected families: {}", paths.len(), families.len())];
            for family in &families {
                let bound = fonts::bind_faces(&mut definitions, family, &fonts::faces_of(family));
                lines.push(format!("{} — {}", family, if bound.len() == 4 { "available in Home; font data bound" } else { "detected but font data unavailable" }));
            }
            if saved > paths.len() {
                lines.push(format!("{} saved file(s) were not recognized by the font catalog.", saved - paths.len()));
            }
            if families.is_empty() { lines.push("No imported font families detected.".into()); }
            lines.push(format!("Scanned: {}", root.display()));
            let _ = tx.send(lines.join("\n"));
        });
        if let Err(error) = spawn {
            self.font_scan = None;
            self.catalog_status = format!("Could not start font scan: {error}");
        }
    }
    pub fn poll(&mut self) {
        if let Some(receiver) = &self.font_scan {
            match receiver.try_recv() {
                Ok(status) => {
                    self.catalog_status = status;
                    self.font_status = "Font catalog refreshed. See Detected font families in GridCraft Tools.".into();
                    self.notify(self.font_status.clone());
                    self.font_scan = None;
                }
                Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                    self.catalog_status = "Font scan stopped unexpectedly. Retry Detected font families.".into();
                    self.font_scan = None;
                }
                Err(std::sync::mpsc::TryRecvError::Empty) => {}
            }
        }
        if !self.startup_loaded {
            self.installed_version = self.read_installed_version().unwrap_or_default();
            match self.read_startup() {
                Ok(value) => {
                    self.startup_check = value;
                    self.startup_loaded = true;
                    if value {
                        match self.send(Action::StartupCheck) {
                            Ok(()) => { self.checking = true; self.check_started_at = Some(std::time::Instant::now()); },
                            Err(err) => self.update_status = err,
                        }
                    }
                },
                Err(err) => { self.update_status = err; self.startup_loaded = true; },
            }
        }
        for _ in 0..4 {
            let event = match self.read_result() {
                Ok(Some(event)) => event,
                Ok(None) => break,
                Err(err) => { self.update_status = err; break; },
            };
            match serde_json::from_str::<serde_json::Value>(&event) {
                Ok(value) => {
                    let text = value.get("message").and_then(|v| v.as_str()).unwrap_or("No further detail").to_string();
                    match value.get("kind").and_then(|v| v.as_str()).unwrap_or_default() {
                        "font" | "folder" => {
                            self.font_request_pending = false;
                            self.font_request_started = None;
                            self.font_status = text.clone();
                            self.notify(text);
                            if value.get("state").and_then(|v| v.as_str()) == Some("ok") {
                                self.refresh_catalog();
                            }
                        },
                        "update" => {
                            self.install_available = value.get("can_install").and_then(|v| v.as_bool())
                                .unwrap_or(self.install_available);
                            self.checking = false;
                            self.check_started_at = None;
                            self.update_status = text.clone();
                            // Native Android feedback is independent of egui repaint timing.
                            if let Some(installed) = value.get("installed").and_then(|v| v.as_str()) {
                                self.installed_version = installed.to_owned();
                            }
                            self.release_url = value.get("url").and_then(|v| v.as_str())
                                .filter(|s| s.starts_with("https://github.com/KosmosSG/artcraft-android/releases/tag/gridcraft-v"))
                                .map(str::to_owned);
                        }
                        _ => log::warn!("Unexpected GridCraft Android event kind"),
                    }
                }
                Err(error) => self.update_status = format!("Invalid Android result: {error}"),
            }
        }
    }
    fn try_action(&mut self, action: Action) {
        let result = self.send(action);
        match result {
            Ok(()) => {
                if matches!(action, Action::CheckUpdates) {
                    self.release_url = None;
                    self.install_available = false;
                    self.update_status = "Checking published GridCraft Android releases…".into();
                    self.checking = true;
                    self.check_started_at = Some(std::time::Instant::now());
                    // Java shows the PhotoCraft-style checking toast immediately.
                } else if matches!(action, Action::DownloadInstall) {
                    self.update_status = "Downloading and verifying the official GridCraft APK…".into();
                    // Java shows download progress and verification feedback.
                } else {
                    self.font_status = "Waiting for Android Files…".into();
                    self.font_request_pending = true;
                    self.font_request_started = Some(std::time::Instant::now());
                    self.notify("Android font picker started…".into());
                }
            }
            Err(err) => {
                if matches!(action, Action::CheckUpdates | Action::DownloadInstall) {
                    self.checking = false;
                    self.check_started_at = None;
                    self.update_status = err.clone();
                    self.notify(err);
                }
                else {
                    self.font_request_pending = false;
                    self.font_status = err.clone();
                    self.notify(err);
                }
            }
        }
    }
    /// Android data/commands for the native GridCraft Tools top toolbar menu.
    /// The UI's own ribbon embeds that menu without adding a panel or window.
    /// This method is intentionally called before SheetApp::ui: it consumes
    /// menu commands from the prior frame and refreshes the shared menu status.

    /// Capture wheel-owned pointer events before SheetApp::raw_input_hook.
    /// Never suppress normal canvas input when the wheel is closed.
    pub fn filter_raw_input(&mut self, ctx: &eframe::egui::Context, raw: &mut eframe::egui::RawInput) {
        self.stylus_wheel.capture(ctx, raw);
    }
    fn gc_set_wheel_enabled(&self, enabled: bool) -> Result<(), String> {
        self.vm.attach_current_thread(|env| -> jni::errors::Result<()> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            env.call_method(&*activity, jni_str!("gcStylusWheelSetEnabled"),
                jni_sig!("(Z)V"), &[JValue::Bool(enabled)])?;
            Ok(())
        }).map_err(|e| format!("Wheel pen-button bridge: {e}"))
    }
    fn gc_poll_wheel_key(&self) -> Option<String> {
        self.vm.attach_current_thread(|env| -> jni::errors::Result<Option<String>> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let value = env.call_method(&*activity, jni_str!("gcStylusWheelPoll"),
                jni_sig!("()Ljava/lang/String;"), &[])?.l()?;
            if value.is_null() { return Ok(None); }
            let str = JString::cast_local(env, value)?;
            Ok(Some(str.try_to_string(env)?))
        }).ok().flatten()
    }
    /// Read only stylus MotionEvent hover samples; no global mouse capture.
    fn gc_poll_wheel_hover(&self) -> Option<String> {
        self.vm.attach_current_thread(|env| -> jni::errors::Result<Option<String>> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let value = env.call_method(&*activity, jni_str!("gcStylusWheelPollHover"),
                jni_sig!("()Ljava/lang/String;"), &[])?.l()?;
            if value.is_null() { return Ok(None); }
            let string = JString::cast_local(env, value)?;
            Ok(Some(string.try_to_string(env)?))
        }).ok().flatten()
    }

    fn gc_poll_wheel_contact(&self) -> Option<String> {
        self.vm.attach_current_thread(|env| -> jni::errors::Result<Option<String>> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let value = env.call_method(&*activity, jni_str!("gcStylusWheelPollContact"),
                jni_sig!("()Ljava/lang/String;"), &[])?.l()?;
            if value.is_null() { return Ok(None); }
            let string = JString::cast_local(env, value)?;
            Ok(Some(string.try_to_string(env)?))
        }).ok().flatten()
    }

    pub fn ui(&mut self, ui: &mut egui::Ui, _sheet: &mut gridcraft_ui_egui::SheetApp) {
        let ctx = ui.ctx();
        let panel_key=egui::Id::new("gc.panel.mode");
        if ctx.data(|d|d.get_temp::<u8>(panel_key)).is_none() {
            let mode=std::env::var_os("HOME").map(std::path::PathBuf::from)
                .and_then(|root|std::fs::read(root.join("gc-panel-style.v1")).ok())
                .and_then(|v|v.first().copied()).filter(|v|*v<=2).unwrap_or(0);
            ctx.data_mut(|d|d.insert_temp(panel_key,mode));
        }
        if ctx.data(|d| d.get_temp::<bool>(egui::Id::new("gc.glass.active")).unwrap_or(false)) {
            let vector=self.vm.attach_current_thread(|env| -> jni::errors::Result<i32> {
                let raw=self.app.activity_as_ptr() as jni::sys::jobject;
                // SAFETY: borrowed handle owned by AndroidApp for this activity.
                let activity=unsafe {env.as_cast_raw::<JObject>(&raw)?};
                let result=env.call_method(&*activity,jni_str!("gcGlassLight"),jni_sig!("()I"),&[]);
                if result.is_err() {env.exception_clear();}
                result?.i()
            });
            if let Ok(v)=vector {
                let light=[(v>>16) as f32/10000.,(v as i16) as f32/10000.];
                ctx.data_mut(|d| d.insert_temp(egui::Id::new("gc.glass.light"),light));
            }
            ctx.request_repaint_after(std::time::Duration::from_millis(66));
        }
        // GRIDCRAFT_PHOTO_WHEEL_V1 — switch pen routing only when the owner
        // explicitly enables the wheel, and keep keyboard/IME routes untouched.
        if !self.wheel_android_ready {
            match self.gc_set_wheel_enabled(self.stylus_wheel.enabled) {
                Ok(()) => self.wheel_android_ready = true,
                Err(e) => log::warn!("{e}"),
            }
        }
        if self.stylus_wheel.menu(ctx) {
            if let Err(e) = self.gc_set_wheel_enabled(self.stylus_wheel.enabled) {
                log::warn!("{e}");
                self.wheel_android_ready = false;
            }
        }
        for _ in 0..4 {
            if let Some(key) = self.gc_poll_wheel_key() {
                self.stylus_wheel.signal(&key, ctx);
            } else { break; }
        }
        if self.stylus_wheel.enabled {
            if let Some(sample) = self.gc_poll_wheel_hover() {
                self.stylus_wheel.stylus_hover(&sample, ctx);
            }
            if let Some(sample) = self.gc_poll_wheel_contact() {
                self.stylus_wheel.stylus_contact(&sample, ctx);
            }
            // Passive Java hover callbacks do not necessarily schedule a Rust frame.
            // Keep the mailbox responsive before any touch, only when enabled.
            ctx.request_repaint_after(self.stylus_wheel.bridge_poll_interval());
        }
        self.stylus_wheel.render(ctx, _sheet);
        ctx.data_mut(|d| d.insert_temp(
            egui::Id::new("gridcraft.android.wheel.enabled"), self.stylus_wheel.enabled));
        let command_id = egui::Id::new("gridcraft.android.menu.action");
        let command = ctx.data(|d| d.get_temp::<String>(command_id)).unwrap_or_default();
        if !command.is_empty() {
            ctx.data_mut(|d| d.insert_temp(command_id, String::new()));
            match command.as_str() {
                "import" => self.try_action(Action::Import),
                "folder" => self.try_action(Action::SelectFolder),
                "refresh" => self.try_action(Action::RefreshFolder),
                "diagnose_fonts" => self.refresh_catalog(),
                "updates" => self.try_action(Action::CheckUpdates),
                "download_install" => {
                    if self.install_available {
                        self.try_action(Action::DownloadInstall);
                    } else {
                        self.update_status = "No verified compatible GridCraft production update is available.".into();
                        self.notify(self.update_status.clone());
                    }
                },
                "open_release" => {
                    if let Some(url) = self.release_url.clone() {
                        if let Err(error) = self.open_release(&url) {
                            self.update_status = error;
                        }
                    }
                }
                "startup_on" | "startup_off" => {
                    let enabled = command == "startup_on";
                    match self.write_startup(enabled) {
                        Ok(()) => {
                            self.startup_check = enabled;
                            self.update_status = "Startup preference saved.".into();
                            self.notify(self.update_status.clone());
                        }
                        Err(error) => {
                            self.update_status = error.clone();
                            self.notify(error);
                        },
                    }
                }
                _ => self.update_status = "Unknown GridCraft Tools menu command.".into(),
            }
        }
        if self.checking {
            if self.check_started_at.is_some_and(|t| t.elapsed() >= std::time::Duration::from_secs(30)) {
                self.checking = false;
                self.check_started_at = None;
                self.release_url = None;
                self.update_status = "Update check timed out. Check your connection and retry.".into();
                self.notify(self.update_status.clone());
            } else {
                ctx.request_repaint_after(std::time::Duration::from_millis(250));
            }
        }
        if self.font_scan.is_some() { ctx.request_repaint_after(std::time::Duration::from_millis(200)); }
        if self.font_request_pending {
            if self.font_request_started.is_some_and(|t| t.elapsed() >= std::time::Duration::from_secs(60)) {
                self.font_request_pending = false;
                self.font_status = "Font import status timed out. Check the selected file and retry.".into();
                self.notify(self.font_status.clone());
            } else {
                // Java completes SAF imports on a worker thread after the picker closes.
                // Keep polling even while the menu is closed.
                ctx.request_repaint_after(std::time::Duration::from_millis(300));
            }
        }
        if let Some(message) = self.feedback_message.clone() {
            if self.feedback_until.is_some_and(|end| std::time::Instant::now() < end) {
                egui::Area::new(egui::Id::new("gridcraft.android.tools.feedback"))
                    .order(egui::Order::Foreground)
                    .anchor(egui::Align2::RIGHT_TOP, egui::vec2(-12.0, 52.0))
                    .show(ctx, |ui| {
                        egui::Frame::popup(ui.style()).show(ui, |ui| {
                            ui.set_max_width(360.0);
                            ui.label(message);
                        });
                    });
                ctx.request_repaint_after(std::time::Duration::from_millis(250));
            } else {
                self.feedback_message = None;
                self.feedback_until = None;
            }
        }
        // Transient, UI-only state: no workbook document data is changed.
        ctx.data_mut(|d| {
            d.insert_temp(egui::Id::new("gridcraft.android.menu.font_status"), self.font_status.clone());
            d.insert_temp(egui::Id::new("gridcraft.android.menu.catalog_status"), self.catalog_status.clone());
            d.insert_temp(egui::Id::new("gridcraft.android.menu.installed"), self.installed_version.clone());
            d.insert_temp(egui::Id::new("gridcraft.android.menu.update_status"), self.update_status.clone());
            d.insert_temp(egui::Id::new("gridcraft.android.menu.checking"), self.checking);
            d.insert_temp(egui::Id::new("gridcraft.android.menu.startup_check"), self.startup_check);
            d.insert_temp(egui::Id::new("gridcraft.android.menu.has_release"), self.release_url.is_some());
            d.insert_temp(egui::Id::new("gridcraft.android.menu.can_install"), self.install_available);
        });
    }
}
#[derive(Clone, Copy)]
enum Action { Import, SelectFolder, RefreshFolder, CheckUpdates, DownloadInstall, StartupCheck }
