//! FilmCraft-only Android toolbar: no separate floating custom-font or update windows.
//! Uses FilmCraft's own font registry, not PhotoCraft's text engine.
use android_activity::AndroidApp;
use jni::{JavaVM, jni_sig, jni_str, objects::{JObject, JString, JValue}};
use std::collections::{HashSet, VecDeque};
use std::path::{Path, PathBuf};

const MAX_FONT_BYTES: u64 = 32 * 1024 * 1024;
const RELEASE_PREFIX: &str =
    "https://github.com/KosmosSG/artcraft-android/releases/tag/filmcraft-v";

pub struct FilmcraftFeatures {
    app: AndroidApp,
    app_dir: Option<PathBuf>,
    registered: HashSet<PathBuf>,
    pending_font: bool,
    pending_updates: bool,
    pending_download: bool,
    startup_updates: bool,
    font_status: String,
    pending_registration: VecDeque<PathBuf>,
    registration_good: usize,
    registration_bad: usize,
    registration_message: String,
    update_status: String,
    update_page: Option<String>,
}

impl FilmcraftFeatures {
    pub fn take_editor_escape(&self) -> bool {
        Self::with_env(&self.app, |env, activity| {
            env.call_method(activity, jni_str!("fcTakeEditorEscape"), jni_sig!("()Z"), &[])?.z()
        }).unwrap_or(false)
    }
    pub fn unsaved_dialog(&self, active: bool, ctx: &egui::Context) {
        if !active { ctx.data_mut(|d| d.remove::<u8>(egui::Id::new("filmcraft.unsaved.dcs"))); }
        let vm = unsafe { JavaVM::from_raw(self.app.vm_as_ptr() as *mut _) };
        let result = vm.attach_current_thread(|env| -> jni::errors::Result<i32> {
            let raw = self.app.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            let result = env.call_method(&*activity, jni_str!("fcUnsavedDialog"), jni_sig!("(Z)I"), &[JValue::Bool(active.into())]);
            if result.is_err() { env.exception_clear(); }
            result?.i()
        });
        if let Ok(action @ 1..=3) = result {
            if active { ctx.data_mut(|d| d.insert_temp(egui::Id::new("filmcraft.unsaved.dcs"), action as u8)); }
        }
        if active { ctx.request_repaint_after(std::time::Duration::from_millis(16)); }
    }


    // Callers own the Activity lifetime; borrow its native global JNI reference,
    // following the existing ArtCraft SAF/IME bridges.
    fn with_env<T>(
        app: &AndroidApp,
        fun: impl FnOnce(&mut jni::Env<'_>, &JObject<'_>) -> jni::errors::Result<T>,
    ) -> Result<T, String> {
        // SAFETY: AndroidApp owns the VM and global activity for its active lifetime.
        let vm = unsafe { JavaVM::from_raw(app.vm_as_ptr() as *mut _) };
        vm.attach_current_thread(|env| -> jni::errors::Result<T> {
            let raw = app.activity_as_ptr() as jni::sys::jobject;
            // SAFETY: as_cast_raw borrows AndroidApp's global activity reference.
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            match fun(env, &*activity) {
                Ok(value) => Ok(value),
                Err(error) => {
                    let _ = env.exception_clear();
                    Err(error)
                }
            }
        }).map_err(|e| e.to_string())
    }

    fn java_string(app: &AndroidApp, method: &'static str) -> Result<Option<String>, String> {
        Self::with_env(app, |env, activity| {
            let value = match method {
                "fcFeatureFilesDir" => env.call_method(
                    activity, jni_str!("fcFeatureFilesDir"),
                    jni_sig!("()Ljava/lang/String;"), &[],
                )?,
                "fcFeaturePoll" => env.call_method(
                    activity, jni_str!("fcFeaturePoll"),
                    jni_sig!("()Ljava/lang/String;"), &[],
                )?,
                _ => return Ok(None),
            }.l()?;
            if value.is_null() { return Ok(None); }
            let java = JString::cast_local(env, value)?;
            Ok(Some(java.try_to_string(env)?))
        })
    }

    fn java_bool(app: &AndroidApp) -> Result<bool, String> {
        Self::with_env(app, |env, activity| {
            Ok(env.call_method(
                activity, jni_str!("fcStartupUpdatesEnabled"),
                jni_sig!("()Z"), &[],
            )?.z()?)
        })
    }

    fn java_command(&self, command: &str, arg: Option<&str>, toggle: bool)
        -> Result<(), String> {
        Self::with_env(&self.app, |env, activity| {
            match command {
                "import" => { env.call_method(
                    activity, jni_str!("fcRequestFontImport"), jni_sig!("()V"), &[],
                )?; },
                "folder" => { env.call_method(
                    activity, jni_str!("fcRequestSharedFontFolder"), jni_sig!("()V"), &[],
                )?; },
                "refresh" => { env.call_method(
                    activity, jni_str!("fcRefreshSharedFonts"), jni_sig!("()V"), &[],
                )?; },
                "updates" => { env.call_method(
                    activity, jni_str!("fcCheckForUpdates"), jni_sig!("()V"), &[],
                )?; },
                "download" => { env.call_method(
                    activity, jni_str!("fcDownloadVerifiedUpdate"), jni_sig!("()V"), &[],
                )?; },
                "install" => { env.call_method(
                    activity, jni_str!("fcInstallVerifiedDownload"), jni_sig!("()V"), &[],
                )?; },
                "startup" => { env.call_method(
                    activity, jni_str!("fcSetStartupUpdatesEnabled"), jni_sig!("(Z)V"),
                    &[JValue::Bool(toggle)],
                )?; },
                "open_release" => {
                    let Some(url) = arg else { return Ok(()); };
                    let jurl = JObject::from(env.new_string(url)?);
                    env.call_method(
                        activity, jni_str!("fcOpenUpdatePage"),
                        jni_sig!("(Ljava/lang/String;)V"),
                        &[JValue::Object(&jurl)],
                    )?;
                },
                _ => return Ok(()),
            }
            Ok(())
        })
    }

    pub fn new(app: &AndroidApp) -> Self {
        let app_dir = Self::java_string(app, "fcFeatureFilesDir")
            .ok().flatten().map(PathBuf::from);
        let startup_updates = Self::java_bool(app).unwrap_or(false);
        let mut this = Self {
            app: app.clone(),
            app_dir,
            registered: HashSet::new(),
            pending_font: false,
            pending_updates: false,
            pending_download: false,
            startup_updates,
            font_status: String::new(),
            pending_registration: VecDeque::new(),
            registration_good: 0,
            registration_bad: 0,
            registration_message: String::new(),
            update_status: String::new(),
            update_page: None,
        };
        // Restore app-private fonts using FilmCraft's live font registry.
        if let Some(dir) = this.app_dir.clone() {
            let (good, bad) = this.load_folder(&dir.join("custom-fonts"));
            if good > 0 || bad > 0 {
                this.font_status = format!("Restored {good} fonts; skipped {bad}");
            }
        }
        // Re-read an SAF-granted shared folder, if selected in a previous session.
        // A missing selection is harmless; it does not request broad storage access.
        let _ = this.java_command("refresh", None, false);
        if this.startup_updates {
            match this.java_command("updates", None, false) {
                Ok(()) => {
                    this.pending_updates = true;
                    this.update_status = "Checking FilmCraft releases…".to_owned();
                }
                Err(e) => this.update_status = format!("Update check unavailable: {e}"),
            }
        }
        this
    }

    fn register_file(&mut self, path: &Path) -> Result<usize, String> {
        let ext_ok = path.extension().and_then(|x| x.to_str()).is_some_and(
            |x| x.eq_ignore_ascii_case("ttf") || x.eq_ignore_ascii_case("otf")
        );
        if !ext_ok { return Err("Unsupported font extension".into()); }
        let metadata = std::fs::metadata(path).map_err(|e| e.to_string())?;
        if !metadata.is_file() || metadata.len() == 0 || metadata.len() > MAX_FONT_BYTES {
            return Err("Font is empty or larger than 32 MiB".into());
        }
        let canonical = path.canonicalize().map_err(|e| e.to_string())?;
        let root = self.app_dir.as_ref().ok_or("App storage unavailable")?
            .canonicalize().map_err(|e| e.to_string())?;
        if !canonical.starts_with(&root) {
            return Err("Font is outside the app's private cache".into());
        }
        if self.registered.contains(&canonical) { return Ok(0); }
        let bytes = std::fs::read(&canonical).map_err(|e| e.to_string())?;
        // add_font_data() is FilmCraft's API; it also updates families() for
        // title/caption style selectors. Do not mutate the upstream font engine.
        let faces = filmcraft_text::fonts::add_font_data(bytes);
        if faces.is_empty() { return Err("Font parser found no supported faces".into()); }
        self.registered.insert(canonical);
        Ok(faces.len())
    }

    fn load_folder(&mut self, folder: &Path) -> (usize, usize) {
        let mut good = 0; let mut bad = 0;
        let Ok(files) = std::fs::read_dir(folder) else { return (0, 0) };
        for (index, file) in files.enumerate() {
            if index >= 5000 { break; }
            let Ok(file) = file else { bad += 1; continue; };
            let path = file.path();
            if !path.is_file() { continue; }
            match self.register_file(&path) {
                Ok(n) => good += n,
                Err(e) => { bad += 1; log::warn!("Font {}: {e}", path.display()); }
            }
        }
        (good, bad)
    }

    /// Avoid blocking an egui frame while registering thousands of font faces.
    fn register_pending_fonts(&mut self, ctx: &egui::Context) {
        if self.pending_registration.is_empty() { return; }
        for _ in 0..24 {
            let Some(path) = self.pending_registration.pop_front() else { break; };
            match self.register_file(&path) {
                Ok(n) => self.registration_good += n,
                Err(error) => {
                    self.registration_bad += 1;
                    log::warn!("Font register failed: {error}");
                }
            }
        }
        if self.pending_registration.is_empty() {
            self.pending_font = false;
            self.font_status = format!("{}. Registered {} faces; registration skipped {}",
                self.registration_message, self.registration_good, self.registration_bad);
            Self::native_menu_status(ctx, &self.font_status);
        } else {
            self.font_status = format!("Registering fonts: {} faces; {} files remaining",
                self.registration_good, self.pending_registration.len());
            ctx.request_repaint_after(std::time::Duration::from_millis(16));
        }
    }

    /// Bridge native FilmCraft menu commands to the existing Java/SAF operations.
    /// The menu runs in the upstream UI crate; this wrapper polls the same egui context.
    fn native_menu_action(&mut self, action: u8) -> String {
        match action {
            1 | 2 | 3 if self.pending_font => {
                self.font_status = "Finish the previous font operation first".into();
            },
            1 => {
                match self.java_command("import", None, false) {
                    Ok(()) => { self.pending_font = true; self.font_status = "Choose a TTF/OTF font…".into(); },
                    Err(e) => self.font_status = format!("Font import unavailable: {e}"),
                }
            },
            2 => {
                match self.java_command("folder", None, false) {
                    Ok(()) => { self.pending_font = true; self.font_status = "Choose shared font folder…".into(); },
                    Err(e) => self.font_status = format!("Shared font folder unavailable: {e}"),
                }
            },
            3 => {
                match self.java_command("refresh", None, false) {
                    Ok(()) => { self.pending_font = true; self.font_status = "Refreshing imported fonts…".into(); },
                    Err(e) => self.font_status = format!("Font refresh unavailable: {e}"),
                }
            },
            4 if self.pending_updates => {
                self.update_status = "Update check is already running".into();
            },
            4 => {
                self.update_page = None;
                match self.java_command("updates", None, false) {
                    Ok(()) => { self.pending_updates = true; self.update_status = "Checking FilmCraft Android releases…".into(); },
                    Err(e) => self.update_status = format!("Update check unavailable: {e}"),
                }
            },
            5 => {
                let enabled = !self.startup_updates;
                match self.java_command("startup", None, enabled) {
                    Ok(()) => {
                        self.startup_updates = enabled;
                        self.update_status = format!("Startup update checks {}", if enabled { "enabled" } else { "disabled" });
                    },
                    Err(e) => self.update_status = format!("Could not save startup update preference: {e}"),
                }
            },
            6 => {
                match self.update_page.clone() {
                    Some(url) if url.starts_with(RELEASE_PREFIX) =>
                        match self.java_command("open_release", Some(&url), false) {
                            Ok(()) => self.update_status = "Opening verified FilmCraft release page…".into(),
                            Err(e) => self.update_status = format!("Could not open release: {e}"),
                        },
                    _ => self.update_status = "No verified release selected; use Check for Updates first".into(),
                }
            },
            8 if self.pending_download => {
                self.update_status = "APK download is already running".into();
            },
            8 => {
                if self.update_page.is_none() {
                    self.update_status = "Check for Updates first; no verified APK selected".into();
                } else {
                    match self.java_command("download", None, false) {
                        Ok(()) => {
                            self.pending_download = true;
                            self.update_status = "Starting in-app verified APK download…".into();
                        },
                        Err(e) => self.update_status = format!("APK download unavailable: {e}"),
                    }
                }
            },
            9 => {
                self.font_status = format!(
                    "FilmCraft font catalog: {} cached font files; {} faces registered in current scan; {} pending",
                    self.registered.len(), self.registration_good, self.pending_registration.len()
                );
            },
            10 => {
                match self.java_command("install", None, false) {
                    Ok(()) => self.update_status = "Checking downloaded APK before Android installer…".into(),
                    Err(e) => self.update_status = format!("Installer unavailable: {e}"),
                }
            },
            7 => {
                let source = option_env!("GITHUB_SHA").unwrap_or("unknown");
                let source = &source[..source.len().min(12)];
                self.update_status = format!(
                    "FilmCraft Android 0.21.1-android.6-test | source {source}"
                );
            },
            _ => return String::new(),
        }
        if action <= 3 || action == 9 { self.font_status.clone() } else { self.update_status.clone() }
    }

    // FilmCraft Android: PhotoCraft-style result feedback is a bottom-centered
    // non-interactive pill. Native Android owns download progress and approval.
    fn native_menu_status(ctx: &egui::Context, status: &str) {
        let error = status.contains("unavailable")
            || status.contains("failed") || status.contains("error")
            || status.contains("blocked") || status.contains("mismatch");
        let until = ctx.input(|i| i.time) + if error { 7.0 } else { 4.5 };
        ctx.data_mut(|data| {
            data.insert_temp(egui::Id::new("filmcraft.android.feedback"),
                (status.to_owned(), until));
        });
        ctx.request_repaint();
    }

    fn show_feedback(&self, ctx: &egui::Context) {
        let key = egui::Id::new("filmcraft.android.feedback");
        let Some((message, until)) = ctx.data(|data|
            data.get_temp::<(String, f64)>(key)) else { return };
        let now = ctx.input(|i| i.time);
        if now >= until {
            ctx.data_mut(|data| data.remove::<(String, f64)>(key));
            return;
        }
        // Bottom center, above FilmCraft's native status/timeline chrome.
        // A compact neutral pill with the Fc logo matches PhotoCraft's snackbar
        // placement; pointer events still pass through to the editor.
        egui::Area::new(egui::Id::new("filmcraft.android.feedback.bottom_pill"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_BOTTOM, egui::vec2(0.0, -58.0))
            .interactable(false)
            .show(ctx, |ui| {
                let dark = ui.visuals().dark_mode;
                let fill = if dark {
                    egui::Color32::from_rgb(65, 65, 65)
                } else {
                    egui::Color32::from_rgb(225, 227, 231)
                };
                let icon_fill = egui::Color32::from_rgb(30, 102, 205);
                let foreground = if dark {
                    egui::Color32::from_rgb(238, 238, 238)
                } else {
                    egui::Color32::from_rgb(27, 31, 37)
                };
                egui::Frame::popup(ui.style())
                    .fill(fill)
                    .corner_radius(22.0)
                    .inner_margin(egui::Margin::symmetric(16, 9))
                    .show(ui, |ui| {
                        ui.set_max_width(640.0);
                        ui.horizontal_wrapped(|ui| {
                            egui::Frame::new()
                                .fill(icon_fill)
                                .corner_radius(4.0)
                                .inner_margin(egui::Margin::symmetric(5, 3))
                                .show(ui, |ui| {
                                    ui.label(egui::RichText::new("Fc")
                                        .strong().color(egui::Color32::WHITE));
                                });
                            ui.add_space(4.0);
                            ui.label(egui::RichText::new(message.as_str()).color(foreground));
                        });
                    });
            });
        ctx.request_repaint_after(std::time::Duration::from_millis(100));
    }

    pub fn poll(&mut self, ctx: &egui::Context) {
        // Current persisted startup-update preference for the Android Fc icon menu.
        ctx.data_mut(|d| d.insert_temp(egui::Id::new("filmcraft.android.startup.enabled"), self.startup_updates));
        // Consume once; menu invocation may occur after our poll in the UI frame.
        let id = egui::Id::new("filmcraft.android.menu.action");
        let action = ctx.data_mut(|data| {
            let value = data.get_temp::<u8>(id).unwrap_or(0);
            if value != 0 { data.insert_temp(id, 0u8); }
            value
        });
        if action != 0 {
            let status = self.native_menu_action(action);
            if !status.is_empty() {
                // The native progress dialog is the only live download UI.
                // Retain bottom-pill errors when a download could not start.
                if !(action == 8 && self.pending_download) {
                    Self::native_menu_status(ctx, &status);
                }
            }
        }
        for _ in 0..12 {
            let raw = match Self::java_string(&self.app, "fcFeaturePoll") {
                Ok(Some(value)) => value,
                Ok(None) => break,
                Err(error) => {
                    self.pending_updates = false;
                    self.pending_font = false;
                    self.font_status = format!("Android feature bridge unavailable: {error}");
                    break;
                }
            };
            let parsed = serde_json::from_str::<serde_json::Value>(&raw);
            let Ok(v) = parsed else {
                self.font_status = "Android returned malformed feature data".to_owned();
                continue;
            };
            let kind = v["kind"].as_str().unwrap_or("");
            let state = v["status"].as_str().unwrap_or("error");
            let message = v["message"].as_str().unwrap_or("Unknown error");
            match kind {
                "font_import" | "font_folder" => {
                    if state == "ok" {
                        self.pending_registration.clear();
                        self.registration_good = 0;
                        self.registration_bad = 0;
                        self.registration_message = message.to_owned();
                        if let Some(paths) = v["paths"].as_array() {
                            self.pending_registration.extend(
                                paths.iter().take(5000).filter_map(|x| x.as_str()).map(PathBuf::from)
                            );
                        }
                        self.pending_font = !self.pending_registration.is_empty();
                        self.font_status = if self.pending_font {
                            format!("{message}. Registering {} cached fonts in batches…",
                                    self.pending_registration.len())
                        } else {
                            format!("{message}. No new font paths to register")
                        };
                    } else {
                        self.pending_font = false;
                        self.pending_registration.clear();
                        if state != "cancel" { self.font_status = message.to_owned(); }
                    }
                },
                "updates" => {
                    self.pending_updates = false;
                    self.update_page = None;
                    let installed = v["installed"].as_str().unwrap_or("unknown");
                    let latest = v["latest"].as_str().unwrap_or("unknown");
                    self.update_status = match state {
                        "available" => format!("FilmCraft {latest} available; installed {installed}"),
                        "current" => format!("Up to date: FilmCraft {installed}"),
                        "none" => "No verified FilmCraft Android public release yet".into(),
                        "test" => message.to_owned(),
                        _ => message.to_owned(),
                    };
                    if state == "available" || state == "test" {
                        self.update_page = v["url"].as_str()
                            .filter(|url| url.starts_with(RELEASE_PREFIX)
                                && !url.contains('?') && !url.contains('#'))
                            .map(ToOwned::to_owned);
                    }
                },
                "download" => {
                    self.pending_download = state == "progress";
                    self.update_status = message.to_owned();
                },
                _ => log::warn!("Unexpected FilmCraft feature event"),
            }
            if kind == "updates" || (kind == "download" && state != "progress") {
                Self::native_menu_status(ctx, &self.update_status);
            } else if kind == "download" {
                // No progress toasts or duplicated native status line; the
                // Android horizontal bar updates live until completion.
            } else if kind == "font_import" || kind == "font_folder" {
                Self::native_menu_status(ctx, &self.font_status);
            }
            ctx.request_repaint();
        }
        self.register_pending_fonts(ctx);
        if self.pending_font || self.pending_updates || self.pending_download {
            ctx.request_repaint_after(std::time::Duration::from_millis(250));
        }
    }

    /// A small non-floating Android bar; FilmCraft keeps its native timeline and menus.
    pub fn toolbar(&mut self, ui: &mut egui::Ui) {
        egui::Panel::top("filmcraft_android_feature_bar")
            .resizable(false)
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label("FilmCraft Android");
                    ui.add_enabled_ui(!self.pending_font, |ui| {
                        if ui.button("Import TTF/OTF").clicked() {
                            match self.java_command("import", None, false) {
                                Ok(()) => { self.pending_font = true; self.font_status = "Choose a font…".into(); },
                                Err(e) => self.font_status = format!("Import unavailable: {e}"),
                            }
                        }
                        if ui.button("Shared font folder").clicked() {
                            match self.java_command("folder", None, false) {
                                Ok(()) => { self.pending_font = true; self.font_status = "Choose your shared ArtCraft-Fonts folder…".into(); },
                                Err(e) => self.font_status = format!("Folder picker unavailable: {e}"),
                            }
                        }
                        if ui.button("Refresh fonts").clicked() {
                            match self.java_command("refresh", None, false) {
                                Ok(()) => { self.pending_font = true; self.font_status = "Refreshing shared fonts…".into(); },
                                Err(e) => self.font_status = format!("Refresh unavailable: {e}"),
                            }
                        }
                    });
                    if ui.add_enabled(!self.pending_updates, egui::Button::new("Check updates")).clicked() {
                        self.update_page = None;
                        match self.java_command("updates", None, false) {
                            Ok(()) => { self.pending_updates = true; self.update_status = "Checking FilmCraft releases…".into(); },
                            Err(e) => self.update_status = format!("Check unavailable: {e}"),
                        }
                    }
                    let mut startup = self.startup_updates;
                    if ui.checkbox(&mut startup, "Check at startup").changed() {
                        match self.java_command("startup", None, startup) {
                            Ok(()) => self.startup_updates = startup,
                            Err(e) => self.update_status = format!("Could not save preference: {e}"),
                        }
                    }
                    if let Some(url) = self.update_page.clone() {
                        if ui.button("Open release").clicked() {
                            if let Err(e) = self.java_command("open_release", Some(&url), false) {
                                self.update_status = format!("Could not open release: {e}");
                            }
                        }
                    }
                });
            });
        self.show_feedback(ui.ctx());
    }
}
