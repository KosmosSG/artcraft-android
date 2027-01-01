//! Builder-owned UI. The launcher retains ownership of the editor and renderer.
use egui::{Button, Context, Key, RichText, ScrollArea, Ui};
use std::{
    path::{Path, PathBuf},
    sync::mpsc,
};

#[derive(Default, Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum ActiveModal {
    #[default]
    None,
    FileBrowser,
    ExportSheet,
    LayerManager,
    Preferences,
}
impl ActiveModal {
    pub fn occludes_workspace(&self) -> bool {
        *self != Self::None
    }
}
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub enum Format {
    #[default]
    Png,
    Svg,
    Pdf,
    Webp,
}
impl Format {
    pub fn extension(self) -> &'static str {
        match self {
            Self::Png => "png",
            Self::Svg => "svg",
            Self::Pdf => "pdf",
            Self::Webp => "webp",
        }
    }
}
#[derive(Clone, Copy, Debug)]
pub struct ExportConfig {
    pub format: Format,
    pub scale_percent: u32,
    pub transparent: bool,
}
impl Default for ExportConfig {
    fn default() -> Self {
        Self {
            format: Format::Png,
            scale_percent: 100,
            transparent: true,
        }
    }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ModalAction {
    Dismiss,
    NavigateUp,
    SelectFile(usize),
    OpenLoadedFile,
    SelectLayer(u64),
    ToggleLayerVisibility(u64),
    ToggleLayerLock(u64),
    AddLayer,
    TriggerExport,
}
pub struct FileEntryView<'a> {
    pub name: &'a str,
    pub directory: bool,
}
pub struct LayerRowView<'a> {
    pub id: u64,
    pub name: &'a str,
    pub visible: bool,
    pub locked: bool,
    pub selected: bool,
}
struct Entry {
    path: PathBuf,
    directory: bool,
}
impl Entry {
    fn view(&self) -> FileEntryView<'_> {
        FileEntryView {
            name: self.path.file_name().and_then(|s| s.to_str()).unwrap_or(""),
            directory: self.directory,
        }
    }
}
type Listing = Result<Vec<Entry>, String>;
type LoadedFile = Result<(String, Vec<u8>), String>;

#[derive(Default)]
pub struct HybridShellState {
    pub active_modal: ActiveModal,
    pub safe_insets: [f32; 4],
    pub export_config: ExportConfig,
    pub file_filter: String,
    root: PathBuf,
    folder: PathBuf,
    entries: Vec<Entry>,
    filtered: Vec<usize>,
    listing: Option<mpsc::Receiver<Listing>>,
    loading_file: Option<mpsc::Receiver<LoadedFile>>,
    loaded_file: Option<(String, Vec<u8>)>,
    selected_layer: Option<u64>,
    pub error: Option<String>,
    pub host_active: bool,
}
pub struct Capabilities {
    pub formats: &'static [Format],
    pub layers: bool,
    pub raster_options: bool,
}
pub enum Frame {
    Workspace,
    Modal(Option<ModalAction>),
}
fn button(ui: &mut Ui, width: f32, label: &str) -> bool {
    ui.add_sized([width.max(48.), 56.], Button::new(label).truncate())
        .clicked()
}
impl HybridShellState {
    pub fn set_modal(&mut self, ctx: &Context, next: ActiveModal) {
        if self.active_modal != next {
            self.active_modal = next;
            self.error = None;
            if next != ActiveModal::FileBrowser {
                self.listing = None;
                self.loading_file = None;
                self.loaded_file = None;
            }
            if next == ActiveModal::None {
                self.selected_layer = None;
            }
            ctx.memory_mut(|m| m.stop_text_input());
            ctx.request_repaint();
        }
    }
    fn scan(&mut self, ctx: &Context) {
        self.entries.clear();
        self.filtered.clear();
        self.error = None;
        let dir = self.folder.clone();
        let (tx, rx) = mpsc::channel();
        self.listing = Some(rx);
        let wake = ctx.clone();
        std::thread::spawn(move || {
            let result = std::fs::read_dir(dir)
                .map(|iter| {
                    let mut rows: Vec<_> = iter
                        .flatten()
                        .filter_map(|item| {
                            let ty = item.file_type().ok()?;
                            let path = item.path();
                            path.to_str()?;
                            (ty.is_dir() || ty.is_file()).then_some(Entry {
                                path,
                                directory: ty.is_dir(),
                            })
                        })
                        .collect();
                    rows.sort_unstable_by(|a, b| {
                        b.directory.cmp(&a.directory).then(a.path.cmp(&b.path))
                    });
                    rows
                })
                .map_err(|e| e.to_string());
            if tx.send(result).is_ok() {
                wake.request_repaint();
            }
        });
    }
    pub fn begin_open_file(&mut self, ctx: &Context, path: PathBuf) {
        self.error = None;
        self.loaded_file = None;
        let (tx, rx) = mpsc::channel();
        self.loading_file = Some(rx);
        let wake = ctx.clone();
        std::thread::spawn(move || {
            let result = (|| -> LoadedFile {
                let name = path
                    .file_name()
                    .and_then(|n| n.to_str())
                    .ok_or_else(|| "Invalid file name".to_string())?
                    .to_owned();
                let bytes = std::fs::read(&path).map_err(|e| e.to_string())?;
                Ok((name, bytes))
            })();
            if tx.send(result).is_ok() {
                wake.request_repaint();
            }
        });
    }
    pub fn take_loaded_file(&mut self) -> Option<(String, Vec<u8>)> {
        self.loaded_file.take()
    }
    fn filter(&mut self) {
        self.filtered.clear();
        let needle = self.file_filter.trim().to_lowercase();
        self.filtered
            .extend(self.entries.iter().enumerate().filter_map(|(i, e)| {
                let name = e.view().name;
                (needle.is_empty() || name.to_lowercase().contains(&needle)).then_some(i)
            }));
    }
    pub fn navigate_up(&mut self, ctx: &Context) {
        if self.folder != self.root && self.folder.starts_with(&self.root) {
            self.folder.pop();
            self.scan(ctx);
        }
    }
    pub fn select_file(&mut self, ctx: &Context, index: usize) -> Option<&Path> {
        let e = self.entries.get(index)?;
        if e.directory {
            self.folder.clone_from(&e.path);
            self.scan(ctx);
            return None;
        }
        Some(&self.entries[index].path)
    }
    fn files(&mut self, ui: &mut Ui) -> Option<ModalAction> {
        use ModalAction::*;
        if let Some(rx) = &self.listing {
            match rx.try_recv() {
                Ok(Ok(rows)) => {
                    self.entries = rows;
                    self.filter();
                    self.listing = None;
                }
                Err(mpsc::TryRecvError::Empty) => {
                    ui.label("Reading files…");
                    return None;
                }
                _ => {
                    self.error = Some("Cannot read staged files".into());
                    self.listing = None;
                }
            }
        }
        if let Some(rx) = &self.loading_file {
            match rx.try_recv() {
                Ok(Ok(file)) => {
                    self.loaded_file = Some(file);
                    self.loading_file = None;
                    return Some(OpenLoadedFile);
                }
                Ok(Err(err)) => {
                    self.error = Some(err);
                    self.loading_file = None;
                }
                Err(mpsc::TryRecvError::Empty) => {
                    ui.label("Opening file…");
                    return None;
                }
                Err(mpsc::TryRecvError::Disconnected) => {
                    self.error = Some("File read interrupted".into());
                    self.loading_file = None;
                }
            }
        }
        let mut action = None;
        let can_go_up = self.folder != self.root && self.folder.starts_with(&self.root);
        ui.horizontal(|ui| {
            if ui
                .add_enabled_ui(can_go_up, |ui| button(ui, 56., "Up"))
                .inner
            {
                action = Some(NavigateUp);
            }
            if ui
                .add_sized(
                    [ui.available_width(), 56.],
                    egui::TextEdit::singleline(&mut self.file_filter)
                        .hint_text("Filter staged files"),
                )
                .changed()
            {
                self.filter();
            }
        });
        if self.filtered.is_empty() {
            ui.label("No matching staged files. Use File > Open for device storage.");
        }
        ScrollArea::vertical().id_salt("files").show_rows(
            ui,
            56.,
            self.filtered.len(),
            |ui, range| {
                for row in range {
                    let i = self.filtered[row];
                    let entry = self.entries[i].view();
                    ui.horizontal(|ui| {
                        if entry.directory {
                            ui.label("Folder");
                        }
                        if button(ui, ui.available_width(), entry.name) {
                            action = Some(SelectFile(i));
                        }
                    });
                }
            },
        );
        action
    }
    /// A Workspace result is the sole permission to call the original ui method.
    pub fn run_frame<'a>(
        &mut self,
        ui: &mut Ui,
        caps: Capabilities,
        root: impl FnOnce() -> Option<PathBuf>,
        count: usize,
        layer: impl Fn(usize) -> Option<LayerRowView<'a>>,
    ) -> Frame {
        use ActiveModal as M;
        use ModalAction::*;
        let ctx = ui.ctx().clone();
        let m = ctx.input(|i| i.safe_area_insets().0);
        self.safe_insets = [m.top, m.bottom, m.left, m.right];
        if !self.active_modal.occludes_workspace() {
            let requested = ctx.data_mut(|d| d.remove_temp::<u8>(egui::Id::unique("pc-hybrid-r2")));
            match requested {
                Some(1) => {
                    self.set_modal(&ctx, M::FileBrowser);
                    if let Some(dir) = root() {
                        self.root = dir.join("media");
                        self.folder.clone_from(&self.root);
                        self.scan(&ctx);
                    } else {
                        self.entries.clear();
                        self.filtered.clear();
                        self.error = Some("Staged storage unavailable".into());
                    }
                }
                Some(2) if caps.layers => self.set_modal(&ctx, M::LayerManager),
                _ => return Frame::Workspace,
            }
        }
        let back = ctx.input_mut(|i| {
            let mut pressed = false;
            i.events.retain(|e| {
                if let egui::Event::Key {
                    key: Key::Escape | Key::BrowserBack,
                    pressed: down,
                    ..
                } = e
                {
                    pressed |= *down;
                    false
                } else {
                    true
                }
            });
            pressed
        });
        #[cfg(target_os = "android")]
        let back = android::take_back() || back;
        if back {
            self.set_modal(&ctx, M::None);
            return Frame::Modal(Some(Dismiss));
        }
        // egui already removes the safe area from content_rect.
        let rect = ctx.content_rect().intersect(ui.max_rect());
        #[cfg(target_os = "android")]
        let rect = {
            let [top, bottom, left, right] = android::points(&ctx);
            let viewport = ctx.viewport_rect();
            let usable = egui::Rect::from_min_max(
                viewport.min + egui::vec2(left, top),
                viewport.max - egui::vec2(right, bottom),
            );
            self.safe_insets = [
                top.max(m.top),
                bottom.max(m.bottom),
                left.max(m.left),
                right.max(m.right),
            ];
            rect.intersect(usable)
        };
        ui.painter()
            .rect_filled(rect, 0., egui::Color32::from_rgb(26, 28, 32));
        let mut sheet = rect.shrink(8.);
        sheet.set_width(sheet.width().min(540.));
        sheet = sheet.translate(rect.center() - sheet.center());
        #[cfg(target_os = "android")]
        let glass = egui::layers::pc_glass_enabled();
        #[cfg(not(target_os = "android"))]
        let glass = false;
        #[cfg(target_os = "android")]
        if glass {
            ui.painter().add(egui::layers::pc_dialog(
                sheet,
                ui.visuals().dark_mode,
                ui.painter(),
            ));
        }
        if !glass {
            ui.painter()
                .rect_filled(sheet, 12., ui.visuals().panel_fill);
        }
        let mut body = ui.new_child(
            egui::UiBuilder::new()
                .id_salt(self.active_modal)
                .max_rect(sheet.shrink(8.)),
        );
        let ui = &mut body;
        ui.set_clip_rect(sheet);
        ui.spacing_mut().item_spacing.y = 0.;
        ui.spacing_mut().interact_size.y = 48.;
        let mut action = None;
        ui.horizontal(|ui| {
            if button(ui, 68., "Close") {
                action = Some(Dismiss);
            }
            ui.heading(match self.active_modal {
                M::FileBrowser => "Browse staged files",
                M::LayerManager => "Layers",
                M::ExportSheet => "Export",
                _ => "Preferences",
            });
        });
        if let Some(e) = &self.error {
            ui.colored_label(ui.visuals().error_fg_color, e);
        }
        match self.active_modal {
            M::Preferences => { /* Hosted by PhotoCraft. */ }
            M::FileBrowser => action = action.or_else(|| self.files(ui)),
            M::LayerManager => {
                if button(ui, ui.available_width(), "Add layer") {
                    action = Some(AddLayer);
                }
                ScrollArea::vertical()
                    .id_salt("layers")
                    .show_rows(ui, 56., count, |ui, range| {
                        for i in range {
                            if let Some(l) = layer(i) {
                                let is_selected =
                                    l.selected || self.selected_layer == Some(l.id);
                                ui.horizontal(|ui| {
                                    if button(ui, 62., if l.visible { "Hide" } else { "Show" }) {
                                        self.selected_layer = Some(l.id);
                                        action = Some(ToggleLayerVisibility(l.id));
                                    }
                                    if button(ui, 68., if l.locked { "Unlock" } else { "Lock" }) {
                                        self.selected_layer = Some(l.id);
                                        action = Some(ToggleLayerLock(l.id));
                                    }
                                    let label = if is_selected {
                                        RichText::new(l.name)
                                            .strong()
                                            .color(ui.visuals().selection.stroke.color)
                                    } else {
                                        RichText::new(l.name)
                                    };
                                    let mut btn = Button::new(label).truncate();
                                    if is_selected {
                                        btn = btn.fill(ui.visuals().selection.bg_fill);
                                    }
                                    if ui
                                        .add_sized([ui.available_width().max(48.), 56.], btn)
                                        .clicked()
                                    {
                                        self.selected_layer = Some(l.id);
                                        action = Some(SelectLayer(l.id));
                                    }
                                });
                            }
                        }
                    });
            }
            M::ExportSheet => {
                ScrollArea::vertical().show(ui, |ui| {
                    let c = &mut self.export_config;
                    ui.horizontal_wrapped(|ui| {
                        for &f in caps.formats {
                            if button(ui, 60., f.extension()) {
                                c.format = f;
                            }
                        }
                    });
                    ui.label(if caps.formats.is_empty() {
                        "Continue to app export settings"
                    } else {
                        c.format.extension()
                    });
                    if caps.raster_options && matches!(c.format, Format::Png | Format::Webp) {
                        ui.add(egui::Slider::new(&mut c.scale_percent, 1..=400).suffix("%"));
                        ui.checkbox(&mut c.transparent, "Transparent background");
                    }
                    if button(ui, ui.available_width(), "Export") {
                        action = Some(TriggerExport);
                    }
                });
            }
            M::None => unreachable!(),
        }
        if action == Some(Dismiss) {
            self.set_modal(&ctx, M::None);
        }
        Frame::Modal(action)
    }
}

#[cfg(target_os = "android")]
pub mod android {
    use super::*;
    use jni::{
        JavaVM, NativeMethod, jni_sig, jni_str,
        objects::{JObject, JValue},
    };
    use std::sync::{
        Mutex,
        atomic::{AtomicBool, Ordering},
    };
    // Each Android launcher has a single NativeActivity and root viewport.
    static HOST: Mutex<Option<Context>> = Mutex::new(None);
    static INSETS: Mutex<[i32; 4]> = Mutex::new([0; 4]);
    pub fn points(ctx: &Context) -> [f32; 4] {
        let scale = ctx.pixels_per_point().max(0.01);
        INSETS
            .lock()
            .map(|pixels| pixels.map(|v| v as f32 / scale))
            .unwrap_or_default()
    }
    static BACK: AtomicBool = AtomicBool::new(false);
    extern "system" fn wake(
        _: jni::EnvUnowned<'_>,
        _: JObject<'_>,
        back: jni::sys::jboolean,
        top: i32,
        bottom: i32,
        left: i32,
        right: i32,
    ) {
        if !back && let Ok(mut px) = INSETS.lock() {
            *px = [top, bottom, left, right];
        }
        if let Ok(slot) = HOST.lock()
            && let Some(ctx) = slot.as_ref()
        {
            if back {
                BACK.store(true, Ordering::Release);
            }
            ctx.request_repaint();
        }
    }
    pub fn take_back() -> bool {
        BACK.swap(false, Ordering::AcqRel)
    }
    /// Safety: both handles must belong to the live AndroidApp for this frame.
    pub unsafe fn sync(
        ctx: &Context,
        vm: *mut jni::sys::JavaVM,
        raw: jni::sys::jobject,
        active: bool,
    ) {
        let vm = unsafe { JavaVM::from_raw(vm) };
        let result = vm.attach_current_thread(|env| -> jni::errors::Result<()> {
            let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
            if active {
                let class = env.get_object_class(&*activity)?;
                // Matches the instance native method hybridWake(boolean, int, int, int, int) in the Activity.
                unsafe {
                    env.register_native_methods(
                        &class,
                        &[NativeMethod::from_raw_parts(
                            jni_str!("hybridWake"),
                            jni_str!("(ZIIII)V"),
                            wake as *mut std::ffi::c_void,
                        )],
                    )?;
                }
            }
            if let Ok(mut host) = HOST.lock() {
                *host = active.then(|| ctx.clone());
            }
            BACK.store(false, Ordering::Release);
            env.call_method(
                &*activity,
                jni_str!("setHybridModal"),
                jni_sig!("(Z)V"),
                &[JValue::Bool(active.into())],
            )?;
            Ok(())
        });
        if let Err(e) = result {
            eprintln!("Hybrid Android input: {e}");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn caps() -> Capabilities {
        Capabilities {
            formats: &[Format::Png],
            layers: true,
            raster_options: true,
        }
    }
    #[test]
    fn back_consumed_only_when_modal() {
        for key in [Key::Escape, Key::BrowserBack] {
            let ctx = Context::default();
            let mut shell = HybridShellState::default();
            shell.active_modal = ActiveModal::FileBrowser;
            let mut raw = egui::RawInput::default();
            raw.events.push(egui::Event::Key {
                key,
                physical_key: None,
                pressed: true,
                repeat: false,
                modifiers: Default::default(),
            });
            ctx.run_ui(raw, |ui| {
                assert!(matches!(
                    shell.run_frame(ui, caps(), || None, 0, |_| None),
                    Frame::Modal(Some(ModalAction::Dismiss))
                ));
                assert!(!ui.input(|i| i.key_pressed(key)));
            })
            .textures_delta
            .clear();
            assert_eq!(shell.active_modal, ActiveModal::None);
            ctx.run_ui(Default::default(), |ui| {
                assert!(matches!(
                    shell.run_frame(ui, caps(), || None, 0, |_| None),
                    Frame::Workspace
                ))
            })
            .textures_delta
            .clear();
        }
    }
    #[test]
    fn native_menu_opens_layers_and_blocks_workspace() {
        let ctx = Context::default();
        let mut shell = HybridShellState::default();
        ctx.data_mut(|d| d.insert_temp(egui::Id::unique("pc-hybrid-r2"), 2u8));
        ctx.run_ui(Default::default(), |ui| {
            assert!(matches!(
                shell.run_frame(ui, caps(), || None, 0, |_| None),
                Frame::Modal(None)
            ));
        })
        .textures_delta
        .clear();
        assert_eq!(shell.active_modal, ActiveModal::LayerManager);
        shell.set_modal(&ctx, ActiveModal::None);
        ctx.run_ui(Default::default(), |ui| {
            assert!(matches!(
                shell.run_frame(ui, caps(), || None, 0, |_| None),
                Frame::Workspace
            ));
        })
        .textures_delta
        .clear();
    }

    #[test]
    fn filter_is_case_insensitive_and_up_stops_at_root() {
        let ctx = Context::default();
        let mut s = HybridShellState::default();
        s.active_modal = ActiveModal::FileBrowser;
        s.root = PathBuf::from("/staged/media");
        s.folder = PathBuf::from("/staged/media");
        for name in ["A.SVG", "b.png", "C.svg"] {
            s.entries.push(Entry {
                path: name.into(),
                directory: false,
            });
        }
        s.file_filter.push_str(".svg");
        s.filter();
        assert_eq!(s.filtered, [0, 2]);
        let capacity = s.filtered.capacity();
        s.file_filter.clear();
        s.file_filter.push_str(".PNG");
        s.filter();
        assert_eq!(s.filtered, [1]);
        assert_eq!(s.filtered.capacity(), capacity);
        assert_eq!(
            s.select_file(&ctx, 1),
            Some(Path::new("b.png"))
        );
        s.navigate_up(&ctx);
        assert_eq!(s.active_modal, ActiveModal::FileBrowser);
        assert_eq!(s.folder, PathBuf::from("/staged/media"));
    }

    #[test]
    fn virtualizes_and_settles() {
        let ctx = Context::default();
        let mut s = HybridShellState::default();
        s.active_modal = ActiveModal::LayerManager;
        let calls = std::cell::Cell::new(0);
        for tick in 0..60 {
            calls.set(0);
            let mut input = egui::RawInput::default();
            input.time = Some(tick as f64 / 60.);
            input.screen_rect = Some(egui::Rect::from_min_size(
                egui::Pos2::ZERO,
                egui::vec2(450., 700.),
            ));
            input.safe_area_insets = Some(egui::SafeAreaInsets(egui::epaint::MarginF32 {
                top: 20.,
                bottom: 200.,
                left: 4.,
                right: 3.,
            }));
            ctx.run_ui(input, |ui| {
                assert!(matches!(
                    s.run_frame(
                        ui,
                        caps(),
                        || None,
                        100000,
                        |i| {
                            calls.set(calls.get() + 1);
                            Some(LayerRowView {
                                id: i as u64,
                                name: "Layer",
                                visible: true,
                                locked: false,
                                selected: i == 0,
                            })
                        }
                    ),
                    Frame::Modal(None)
                ));
            })
            .textures_delta
            .clear();
            assert!((1..30).contains(&calls.get()));
            assert_eq!(s.safe_insets, [20., 200., 4., 3.]);
        }
        assert!(!ctx.has_requested_repaint());
    }
}
