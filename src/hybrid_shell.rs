//! Reusable, builder-owned Android workspace chrome. The app owns its document,
//! GPU canvas, file I/O and layer model; this module only owns UI state.
//!
//! In each egui frame, call `HybridShellState::show` BEFORE processing the
//! canvas input. Continue rendering the existing canvas, but skip ALL canvas
//! input (including raw touch, zoom, scroll and keyboard shortcuts) whenever
//! the returned `modal_blocks_canvas` is true. Cancel any in-progress canvas
//! gesture on that transition. Apply the returned action to the app's model.
//! The scrim also intercepts egui widget interaction; raw input readers must
//! honor the gate because egui's layer ordering cannot hide raw input events.

use egui::{
    pos2, vec2, Area, Button, Color32, Context, Frame, Id, Key, LayerId, Layout, Modifiers, Order,
    Pos2, Rect, Response, ScrollArea, Sense, TextEdit, Ui, UiBuilder, Vec2,
};
use std::{ops::Range, path::PathBuf};

pub const MIN_TOUCH_DP: f32 = 48.0;
pub const TOUCH_GAP_DP: f32 = 8.0;
/// Row heights exclude the required 8 dp gap, as in egui's show_rows API.
pub const FILE_ROW_DP: f32 = 56.0;
pub const LAYER_ROW_DP: f32 = 48.0;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash)]
pub enum ActiveModal {
    #[default]
    None,
    FileBrowser,
    LayerManager,
    ExportSheet,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum ExportFormat {
    #[default]
    Png,
    Svg,
    Pdf,
    Webp,
}

impl ExportFormat {
    const ALL: [Self; 4] = [Self::Png, Self::Svg, Self::Pdf, Self::Webp];

    pub const fn label(self) -> &'static str {
        match self {
            Self::Png => "PNG",
            Self::Svg => "SVG",
            Self::Pdf => "PDF",
            Self::Webp => "WEBP",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ExportConfig {
    pub format: ExportFormat,
    pub scale_percent: u16,
}

impl Default for ExportConfig {
    fn default() -> Self {
        Self {
            format: ExportFormat::Png,
            scale_percent: 100,
        }
    }
}

/// Stable, app-assigned ID; not the index in the visible list.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LayerEntry {
    pub id: u64,
    pub name: String,
    pub visible: bool,
    pub locked: bool,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ShellAction {
    OpenFile(PathBuf),
    SelectLayer(u64),
    SetLayerVisibility { id: u64, visible: bool },
    SetLayerLocked { id: u64, locked: bool },
    Export(ExportConfig),
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct ShellOutput {
    pub action: Option<ShellAction>,
    pub needs_repaint: bool,
    /// True on opening AND closing frames (including the dismissing gesture).
    pub modal_blocks_canvas: bool,
}

/// Filter by filename or path, case-insensitively. The indices refer to the
/// original file list; no paths are cloned when scrolling the visible rows.
pub fn filtered_file_indices(files: &[PathBuf], filter: &str) -> Vec<usize> {
    let filter = filter.trim().to_lowercase();
    files
        .iter()
        .enumerate()
        .filter_map(|(i, path)| {
            (filter.is_empty() || path.to_string_lossy().to_lowercase().contains(&filter))
                .then_some(i)
        })
        .collect()
}

/// Calculate the row window for a viewport (including egui's one extra row).
/// Useful for host diagnostics; rendering delegates virtualization to show_rows.
pub fn virtualized_row_range(
    total_rows: usize,
    scroll_offset_dp: f32,
    viewport_height_dp: f32,
    row_height_dp: f32,
) -> Range<usize> {
    if total_rows == 0
        || !row_height_dp.is_finite()
        || row_height_dp <= 0.0
        || !viewport_height_dp.is_finite()
        || viewport_height_dp <= 0.0
        || !scroll_offset_dp.is_finite()
    {
        return 0..0;
    }
    let stride = row_height_dp + TOUCH_GAP_DP;
    let offset = scroll_offset_dp.max(0.0);
    let mut start = (offset / stride).floor() as usize;
    let mut end = (((offset + viewport_height_dp) / stride).ceil() as usize).saturating_add(1);
    if end > total_rows {
        start = total_rows.saturating_sub(end.saturating_sub(start));
        end = total_rows;
    }
    start..end
}

#[derive(Debug, Default)]
pub struct HybridShellState {
    material: u8,
    active_modal: ActiveModal,
    files: Vec<PathBuf>,
    file_filter: String,
    filtered_files: Vec<usize>,
    reset_file_scroll: bool,
    layers: Vec<LayerEntry>,
    selected_layer: Option<u64>,
    export: ExportConfig,
    bottom_inset_dp: f32,
    dirty: bool,
    // Hold the gate through the dismiss frame and any still-active gesture.
    closing_gesture: bool,
    blocked_frame: Option<u64>,
    repaint_frame: Option<u64>,
    last_rendered_modal: ActiveModal,
}

impl HybridShellState {
    /// The host resolves GPU support and the current Standard/Regular/Clear preference.
    pub fn set_material(&mut self, mode: u8) {
        if self.material != mode {
            self.material = mode;
            self.dirty = true;
        }
    }

    pub fn active_modal(&self) -> ActiveModal {
        self.active_modal
    }

    /// Current pre-frame gate; after show(), use ShellOutput's gate instead.
    pub fn modal_blocks_canvas(&self) -> bool {
        self.active_modal != ActiveModal::None || self.closing_gesture
    }

    /// Returns whether a transition actually occurred. For a host-driven event
    /// outside an egui frame, the host should wake egui when this returns true.
    pub fn open_modal(&mut self, modal: ActiveModal) -> bool {
        if modal == self.active_modal {
            return false;
        }
        if modal == ActiveModal::None {
            return self.close_modal();
        }
        self.active_modal = modal;
        self.closing_gesture = false;
        self.dirty = true;
        true
    }

    pub fn close_modal(&mut self) -> bool {
        if self.active_modal == ActiveModal::None {
            return false;
        }
        self.active_modal = ActiveModal::None;
        self.closing_gesture = true;
        self.dirty = true;
        true
    }

    /// Feed staged/authorized paths from the host. No filesystem scanning or
    /// I/O occurs in the UI frame; call only when the host's listing changes.
    pub fn set_files(&mut self, files: Vec<PathBuf>) -> bool {
        if self.files == files {
            return false;
        }
        self.files = files;
        self.refresh_file_filter();
        true
    }

    pub fn set_file_filter(&mut self, filter: String) -> bool {
        if self.file_filter == filter {
            return false;
        }
        self.file_filter = filter;
        self.refresh_file_filter();
        true
    }

    fn refresh_file_filter(&mut self) {
        self.filtered_files = filtered_file_indices(&self.files, &self.file_filter);
        self.reset_file_scroll = true;
        self.dirty = true;
    }

    pub fn filtered_file_count(&self) -> usize {
        self.filtered_files.len()
    }

    /// Replace the host's layer snapshot and selected ID. Layer controls emit
    /// explicit, idempotent actions; the host remains the source of truth.
    pub fn set_layers(&mut self, layers: Vec<LayerEntry>, selected: Option<u64>) -> bool {
        let selected = selected.filter(|id| layers.iter().any(|layer| layer.id == *id));
        if self.layers == layers && self.selected_layer == selected {
            return false;
        }
        self.layers = layers;
        self.selected_layer = selected;
        self.dirty = true;
        true
    }

    /// Android bottom safe-area inset in egui logical points (dp), not pixels.
    /// The sheet also honors egui's content_rect inset without double-counting.
    pub fn set_bottom_inset_dp(&mut self, inset: f32) -> bool {
        let inset = if inset.is_finite() {
            inset.max(0.0)
        } else {
            0.0
        };
        if self.bottom_inset_dp == inset {
            return false;
        }
        self.bottom_inset_dp = inset;
        self.dirty = true;
        true
    }

    /// Draw chrome only; this does not allocate or replace the app's canvas.
    /// Use one state per editor and a stable, unique ID for that editor.
    pub fn show(&mut self, ctx: &Context, id: Id) -> ShellOutput {
        ctx.data_mut(|d| d.insert_temp(Id::unique("hybrid.material"), self.material));
        let frame = ctx.cumulative_frame_nr();
        let was_blocked = self.modal_blocks_canvas() || self.blocked_frame == Some(frame);
        let content = ctx.content_rect();
        let viewport = ctx.viewport_rect();
        let mut action = None;
        let mut modal = self.active_modal;

        if self.active_modal == ActiveModal::None && !self.closing_gesture {
            if let Some(next) = top_bar(ctx, id, content) {
                self.open_modal(next);
            }
        } else {
            // Keep the workspace chrome visible under the scrim, but inert.
            top_bar_disabled(ctx, id, content);
        }

        if self.active_modal != ActiveModal::None {
            modal = self.active_modal;
            if modal != self.last_rendered_modal {
                ctx.stop_dragging();
                ctx.memory_mut(|mem| mem.stop_text_input());
            }
            if ctx.input_mut(|input| input.consume_key(Modifiers::NONE, Key::Escape)) {
                self.close_modal();
            } else {
                let rect = modal_rect(modal, content, viewport, self.bottom_inset_dp);
                let scrim_id = id.with("scrim");
                draw_scrim(ctx, scrim_id, viewport, rect);

                // Use egui's modal focus barrier as well as the pointer scrim;
                // this also prevents ordinary underlying widgets from taking focus.
                ctx.memory_mut(|mem| {
                    mem.set_modal_layer(LayerId::unique(Order::Foreground, id.with(modal)));
                });

                let close = surface(ctx, id.with(modal), rect, |ui| match modal {
                    ActiveModal::FileBrowser => self.file_browser(ui, &mut action),
                    ActiveModal::LayerManager => self.layer_manager(ui, &mut action),
                    ActiveModal::ExportSheet => {
                        let safe_bottom = bottom_padding(content, viewport, self.bottom_inset_dp);
                        self.export_sheet(ui, safe_bottom, &mut action)
                    }
                    ActiveModal::None => false,
                });
                if close {
                    self.close_modal();
                }
            }
        }

        let modal_blocks_canvas =
            was_blocked || modal != ActiveModal::None || self.modal_blocks_canvas();
        if modal_blocks_canvas {
            self.blocked_frame = Some(frame);
        }
        self.last_rendered_modal = self.active_modal;
        if self.closing_gesture {
            ctx.stop_dragging();
            ctx.memory_mut(|mem| mem.stop_text_input());
            // Keep blocking while the pointer/touch is held (e.g. Escape pressed
            // mid-pinch). The release frame stays blocked via was_blocked.
            let gesture_active = ctx.input(|i| i.pointer.any_down() || i.any_touches());
            if !gesture_active {
                self.closing_gesture = false;
                self.dirty = true;
            }
        }
        let has_input = ctx.input(|i| !i.events.is_empty());
        let needs_repaint = std::mem::take(&mut self.dirty)
            || action.is_some()
            || (modal_blocks_canvas && has_input);
        if needs_repaint && self.repaint_frame != Some(frame) {
            self.repaint_frame = Some(frame);
            ctx.request_repaint();
        }
        let needs_repaint = self.repaint_frame == Some(frame);
        ShellOutput {
            action,
            needs_repaint,
            modal_blocks_canvas,
        }
    }

    fn file_browser(&mut self, ui: &mut Ui, action: &mut Option<ShellAction>) -> bool {
        if header(ui, "Files") {
            return true;
        }
        let width = ui.available_width().max(MIN_TOUCH_DP);
        let response = ui.add_sized(
            vec2(width, MIN_TOUCH_DP),
            TextEdit::singleline(&mut self.file_filter)
                .hint_text("Search files")
                .min_size(vec2(MIN_TOUCH_DP, MIN_TOUCH_DP))
                .desired_width(width),
        );
        if response.changed() {
            self.refresh_file_filter();
        }

        if self.filtered_files.is_empty() {
            ui.label(if self.files.is_empty() {
                "No files available"
            } else {
                "No matching files"
            });
            return false;
        }

        let mut scroll = touch_scroll(ui.available_height());
        if std::mem::take(&mut self.reset_file_scroll) {
            scroll = scroll.vertical_scroll_offset(0.0);
        }
        let mut picked = None;
        scroll.id_salt("file-list").show_rows(
            ui,
            FILE_ROW_DP,
            self.filtered_files.len(),
            |ui, rows| {
                for row in rows {
                    let path = &self.files[self.filtered_files[row]];
                    let label = path
                        .file_name()
                        .unwrap_or(path.as_os_str())
                        .to_string_lossy();
                    let width = ui.available_width();
                    if touch_button(ui, label.as_ref(), width, FILE_ROW_DP, false)
                        .on_hover_text(path.to_string_lossy())
                        .clicked()
                    {
                        picked = Some(path.clone());
                    }
                }
            },
        );
        if let Some(path) = picked {
            *action = Some(ShellAction::OpenFile(path));
            true
        } else {
            false
        }
    }

    fn layer_manager(&mut self, ui: &mut Ui, action: &mut Option<ShellAction>) -> bool {
        if header(ui, "Layers") {
            return true;
        }
        if self.layers.is_empty() {
            ui.label("No layers");
            return false;
        }
        let height = ui.available_height();
        touch_scroll(height).id_salt("layer-list").show_rows(
            ui,
            LAYER_ROW_DP,
            self.layers.len(),
            |ui, rows| {
                for row in rows {
                    let layer = &mut self.layers[row];
                    ui.push_id(layer.id, |ui| {
                        ui.horizontal(|ui| {
                            let toggle_width = 64.0;
                            let select_width = (ui.available_width()
                                - 2.0 * (toggle_width + TOUCH_GAP_DP))
                                .max(MIN_TOUCH_DP);
                            if touch_button(
                                ui,
                                &layer.name,
                                select_width,
                                LAYER_ROW_DP,
                                self.selected_layer == Some(layer.id),
                            )
                            .clicked()
                                && action.is_none()
                            {
                                self.selected_layer = Some(layer.id);
                                *action = Some(ShellAction::SelectLayer(layer.id));
                            }
                            if touch_button(
                                ui,
                                if layer.visible { "Hide" } else { "Show" },
                                toggle_width,
                                LAYER_ROW_DP,
                                layer.visible,
                            )
                            .clicked()
                                && action.is_none()
                            {
                                layer.visible = !layer.visible;
                                *action = Some(ShellAction::SetLayerVisibility {
                                    id: layer.id,
                                    visible: layer.visible,
                                });
                            }
                            if touch_button(
                                ui,
                                if layer.locked { "Unlock" } else { "Lock" },
                                toggle_width,
                                LAYER_ROW_DP,
                                layer.locked,
                            )
                            .clicked()
                                && action.is_none()
                            {
                                layer.locked = !layer.locked;
                                *action = Some(ShellAction::SetLayerLocked {
                                    id: layer.id,
                                    locked: layer.locked,
                                });
                            }
                        });
                    });
                }
            },
        );
        false
    }

    fn export_sheet(
        &mut self,
        ui: &mut Ui,
        bottom_padding: f32,
        action: &mut Option<ShellAction>,
    ) -> bool {
        // Reserve the navigation-bar inset outside the scrollable sheet content.
        let available = (ui.available_height() - bottom_padding).max(0.0);
        let mut close = false;
        touch_scroll(available)
            .id_salt("export-options")
            .show(ui, |ui| {
                if header(ui, "Export") {
                    close = true;
                    return;
                }
                ui.label("Format");
                ui.horizontal_wrapped(|ui| {
                    for format in ExportFormat::ALL {
                        if touch_button(
                            ui,
                            format.label(),
                            72.0,
                            MIN_TOUCH_DP,
                            self.export.format == format,
                        )
                        .clicked()
                            && self.export.format != format
                        {
                            self.export.format = format;
                            self.dirty = true;
                        }
                    }
                });
                ui.label("Scale");
                ui.horizontal_wrapped(|ui| {
                    for scale in [50, 100, 200, 400] {
                        if touch_button(
                            ui,
                            format!("{scale}%"),
                            72.0,
                            MIN_TOUCH_DP,
                            self.export.scale_percent == scale,
                        )
                        .clicked()
                            && self.export.scale_percent != scale
                        {
                            self.export.scale_percent = scale;
                            self.dirty = true;
                        }
                    }
                });
                let width = ui.available_width();
                let primary = ui.visuals().selection.bg_fill;
                if ui
                    .add_sized(
                        vec2(width.max(MIN_TOUCH_DP), MIN_TOUCH_DP),
                        Button::new("Export")
                            .fill(primary)
                            .min_size(vec2(MIN_TOUCH_DP, MIN_TOUCH_DP)),
                    )
                    .clicked()
                {
                    *action = Some(ShellAction::Export(self.export));
                    close = true;
                }
            });
        ui.add_space(bottom_padding);
        close
    }
}

fn touch_spacing(ui: &mut Ui) {
    ui.spacing_mut().item_spacing = vec2(TOUCH_GAP_DP, TOUCH_GAP_DP);
    ui.spacing_mut().interact_size = vec2(MIN_TOUCH_DP, MIN_TOUCH_DP);
}

fn touch_button(
    ui: &mut Ui,
    text: impl Into<egui::WidgetText>,
    width: f32,
    height: f32,
    selected: bool,
) -> Response {
    let size = vec2(width.max(MIN_TOUCH_DP), height.max(MIN_TOUCH_DP));
    ui.add_sized(
        size,
        Button::new(text)
            .truncate()
            .min_size(size)
            .selected(selected),
    )
}

fn header(ui: &mut Ui, title: &str) -> bool {
    ui.allocate_ui_with_layout(
        vec2(ui.available_width(), MIN_TOUCH_DP),
        Layout::right_to_left(egui::Align::Center),
        |ui| {
            let close = touch_button(ui, "Close", 64.0, MIN_TOUCH_DP, false).clicked();
            ui.heading(title);
            close
        },
    )
    .inner
}

fn touch_scroll(max_height: f32) -> ScrollArea {
    ScrollArea::vertical()
        .max_height(max_height.max(0.0))
        .auto_shrink([false, false])
        .content_margin(0)
        // Register drag handling even before the first Android touch event:
        // an externally opened sheet must accept the very first finger drag.
        .scroll_source(
            egui::scroll_area::ScrollSource::DRAG | egui::scroll_area::ScrollSource::MOUSE_WHEEL,
        )
        // The native scrollbar thumb may be smaller than a 48 dp target.
        // Keep wheel/trackpad and content-drag scrolling instead.
        .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::AlwaysHidden)
}

fn top_bar(ctx: &Context, id: Id, content: Rect) -> Option<ActiveModal> {
    render_top_bar(ctx, id, content, true)
}

fn top_bar_disabled(ctx: &Context, id: Id, content: Rect) {
    render_top_bar(ctx, id, content, false);
}

fn render_top_bar(ctx: &Context, id: Id, content: Rect, enabled: bool) -> Option<ActiveModal> {
    Area::new(id.with("top-bar"))
        .order(Order::Middle)
        .fixed_pos(content.min + vec2(((content.width() - 272.0) * 0.5).max(TOUCH_GAP_DP), 64.0))
        .movable(false)
        .fade_in(false)
        .enabled(enabled)
        .show(ctx, |ui| {
            let slot = ui.painter().add(egui::Shape::Noop);
            let frame = Frame::NONE
                .inner_margin(8)
                .fill(Color32::TRANSPARENT)
                .corner_radius(12);
            let bar = frame
                .show(ui, |ui| {
                    touch_spacing(ui);
                    ui.set_max_width(
                        (content.width() - 4.0 * TOUCH_GAP_DP).clamp(MIN_TOUCH_DP, 280.0),
                    );
                    let mut modal = None;
                    ui.horizontal_wrapped(|ui| {
                        for (label, next) in [
                            ("Files", ActiveModal::FileBrowser),
                            ("Layers", ActiveModal::LayerManager),
                            ("Export", ActiveModal::ExportSheet),
                        ] {
                            if touch_button(ui, label, 80.0, MIN_TOUCH_DP, false).clicked() {
                                modal = Some(next);
                            }
                        }
                    });
                    modal
                });
            ui.painter().set(slot, panel_shape(ui, bar.response.rect));
            bar.inner
        })
        .inner
}

fn panel_shape(ui: &Ui, rect: Rect) -> egui::Shape {
    let mode = ui.ctx().data(|d| d.get_temp::<u8>(Id::unique("hybrid.material")).unwrap_or(0));
    let color = ui.visuals().panel_fill;
    let solid = |fill| egui::Shape::rect_filled(rect, 12, fill);
    if mode == 0 {
        return solid(color);
    }
    let tint = solid(color.gamma_multiply(if mode == 2 { 0.32 } else { 0.65 }));
    type Lens = fn(Rect, bool, bool) -> egui::Shape;
    if let Some(surface) = ui.ctx().data(|d| d.get_temp::<Lens>(Id::unique("hybrid.lens"))) {
        return egui::Shape::Vec(vec![surface(rect, false, ui.visuals().dark_mode), tint]);
    }
    tint
}

fn bottom_padding(content: Rect, viewport: Rect, host_inset_dp: f32) -> f32 {
    host_inset_dp
        .max((viewport.bottom() - content.bottom()).max(0.0))
        .min(viewport.height().max(0.0))
}

fn modal_rect(modal: ActiveModal, content: Rect, viewport: Rect, inset_dp: f32) -> Rect {
    match modal {
        ActiveModal::FileBrowser => {
            Rect::from_center_size(content.center(), content.size().min(vec2(640.0, 600.0)))
        }
        ActiveModal::LayerManager => Rect::from_min_max(
            pos2((content.right() - 360.0).max(content.left()), content.top()),
            content.right_bottom(),
        ),
        ActiveModal::ExportSheet => {
            let height = (420.0 + bottom_padding(content, viewport, inset_dp))
                .min(viewport.bottom() - content.top());
            Rect::from_min_max(
                pos2(content.left(), viewport.bottom() - height),
                pos2(content.right(), viewport.bottom()),
            )
        }
        ActiveModal::None => Rect::from_min_size(Pos2::ZERO, Vec2::ZERO),
    }
}

fn draw_scrim(ctx: &Context, id: Id, viewport: Rect, surface_rect: Rect) {
    let layer = LayerId::unique(Order::Middle, id);
    Area::new(id)
        .order(Order::Middle)
        .fixed_pos(viewport.min)
        .default_size(viewport.size())
        .constrain(false)
        .movable(false)
        .sense(Sense::click_and_drag())
        .fade_in(false)
        .show(ctx, |ui| {
            ui.set_min_size(viewport.size());
            ui.set_max_size(viewport.size());
            ui.set_clip_rect(viewport);
            ui.painter()
                .rect_filled(viewport, 0, Color32::from_black_alpha(120));
            ui.interact(viewport, id.with("block"), Sense::click_and_drag());
        });
    ctx.move_to_top(layer);
    // Wheel/trackpad deltas over the scrim are consumed here; deltas over
    // the sheet are retained for its own ScrollArea.
    ctx.input_mut(|input| {
        if !input
            .pointer
            .hover_pos()
            .is_some_and(|p| surface_rect.contains(p))
        {
            input.smooth_scroll_delta = Vec2::ZERO;
        }
    });
}

fn surface<R>(ctx: &Context, id: Id, rect: Rect, contents: impl FnOnce(&mut Ui) -> R) -> R {
    Area::new(id)
        .order(Order::Foreground)
        .fixed_pos(rect.min)
        .default_size(rect.size())
        .constrain(false)
        .movable(false)
        .sense(Sense::click())
        .fade_in(false)
        .show(ctx, |ui| {
            ui.set_min_size(rect.size());
            ui.set_max_size(rect.size());
            ui.set_clip_rect(rect);
            ui.painter().add(panel_shape(ui, rect));
            ui.scope_builder(UiBuilder::new().max_rect(rect.shrink(TOUCH_GAP_DP)), |ui| {
                touch_spacing(ui);
                contents(ui)
            })
            .inner
        })
        .inner
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn touch_targets_and_gaps() {
        const { assert!(MIN_TOUCH_DP >= 48.0) };
        const { assert!(TOUCH_GAP_DP >= 8.0) };
        assert_eq!(FILE_ROW_DP, 56.0);
        assert_eq!(LAYER_ROW_DP, 48.0);
    }

    #[test]
    fn modal_transitions_and_frame_gate() {
        let mut state = HybridShellState::default();
        assert_eq!(state.active_modal(), ActiveModal::None);
        assert!(!state.modal_blocks_canvas());
        for modal in [
            ActiveModal::FileBrowser,
            ActiveModal::LayerManager,
            ActiveModal::ExportSheet,
        ] {
            assert!(state.open_modal(modal));
            assert_eq!(state.active_modal(), modal);
            assert!(state.modal_blocks_canvas());
            assert!(!state.open_modal(modal));
        }
        assert!(state.close_modal());
        assert_eq!(state.active_modal(), ActiveModal::None);
        assert!(state.modal_blocks_canvas());
        assert!(!state.close_modal());
        let ctx = Context::default();
        let mut output = ShellOutput::default();
        let id = Id::unique("test-shell");
        ctx.run_ui(egui::RawInput::default(), |ui| {
            output = state.show(ui.ctx(), id);
        })
        .drop_without_applying_deltas();
        assert!(output.modal_blocks_canvas);
        assert!(output.needs_repaint);
        ctx.run_ui(egui::RawInput::default(), |ui| {
            output = state.show(ui.ctx(), id);
        })
        .drop_without_applying_deltas();
        assert!(!output.modal_blocks_canvas);
        assert!(!output.needs_repaint);
    }

    #[test]
    fn dismiss_gate_waits_for_last_finger() {
        let ctx = Context::default();
        let mut state = HybridShellState::default();
        let id = Id::unique("touch-gate-test");
        state.open_modal(ActiveModal::FileBrowser);
        let touch = |phase| egui::Event::Touch {
            device_id: egui::TouchDeviceId(1),
            id: egui::TouchId(1),
            phase,
            pos: pos2(30.0, 30.0),
            force: None,
        };
        let mut output = ShellOutput::default();
        ctx.run_ui(
            egui::RawInput {
                events: vec![touch(egui::TouchPhase::Start)],
                ..Default::default()
            },
            |ui| {
                output = state.show(ui.ctx(), id);
            },
        )
        .drop_without_applying_deltas();
        assert!(output.modal_blocks_canvas);
        state.close_modal();
        ctx.run_ui(egui::RawInput::default(), |ui| {
            output = state.show(ui.ctx(), id);
        })
        .drop_without_applying_deltas();
        assert!(output.modal_blocks_canvas);
        assert!(state.modal_blocks_canvas());
        ctx.run_ui(
            egui::RawInput {
                events: vec![touch(egui::TouchPhase::End)],
                ..Default::default()
            },
            |ui| {
                output = state.show(ui.ctx(), id);
            },
        )
        .drop_without_applying_deltas();
        assert!(output.modal_blocks_canvas);
        ctx.run_ui(egui::RawInput::default(), |ui| {
            output = state.show(ui.ctx(), id);
        })
        .drop_without_applying_deltas();
        assert!(!output.modal_blocks_canvas);
    }

    #[test]
    fn filtering_is_case_insensitive_and_cached() {
        let mut state = HybridShellState::default();
        assert!(state.set_files(vec![
            "media/Poster.PNG".into(),
            "media/logo.svg".into(),
            "media/Other.png".into(),
        ]));
        assert_eq!(state.filtered_file_count(), 3);
        assert!(state.set_file_filter(" PNG ".into()));
        assert_eq!(state.filtered_files, vec![0, 2]);
        assert!(!state.set_file_filter(" PNG ".into()));
        state.set_file_filter("missing".into());
        assert_eq!(state.filtered_file_count(), 0);
        state.set_file_filter(String::new());
        assert_eq!(state.filtered_file_count(), 3);
    }

    #[test]
    fn virtualization_windows_are_bounded() {
        assert_eq!(virtualized_row_range(0, 0.0, 300.0, FILE_ROW_DP), 0..0);
        assert_eq!(virtualized_row_range(10_000, 0.0, 128.0, FILE_ROW_DP), 0..3);
        assert_eq!(
            virtualized_row_range(10_000, 640.0, 128.0, FILE_ROW_DP),
            10..13
        );
        assert_eq!(
            virtualized_row_range(10_000, 112.0, 112.0, LAYER_ROW_DP),
            2..5
        );
        assert_eq!(virtualized_row_range(2, 0.0, 128.0, FILE_ROW_DP), 0..2);
        assert_eq!(virtualized_row_range(10, 640.0, 128.0, FILE_ROW_DP), 7..10);
        assert_eq!(virtualized_row_range(10, 0.0, 0.0, FILE_ROW_DP), 0..0);
    }

    #[test]
    fn actual_touch_control_geometry() {
        let ctx = Context::default();
        ctx.run_ui(egui::RawInput::default(), |ui| {
            touch_spacing(ui);
            ui.horizontal(|ui| {
                let a = touch_button(ui, "A", 48.0, 48.0, false);
                let b = touch_button(ui, "B", 48.0, 48.0, false);
                for rect in [a.rect, b.rect] {
                    assert!(rect.width() >= MIN_TOUCH_DP);
                    assert!(rect.height() >= MIN_TOUCH_DP);
                }
                assert!(b.rect.left() - a.rect.right() >= TOUCH_GAP_DP);
            });
            let a = touch_button(ui, "File A", 200.0, FILE_ROW_DP, false);
            let b = touch_button(ui, "File B", 200.0, FILE_ROW_DP, false);
            assert_eq!(a.rect.height(), FILE_ROW_DP);
            assert_eq!(b.rect.height(), FILE_ROW_DP);
            assert!(b.rect.top() - a.rect.bottom() >= TOUCH_GAP_DP);
            let mut query = String::new();
            let search = ui.add_sized(
                vec2(200.0, MIN_TOUCH_DP),
                TextEdit::singleline(&mut query)
                    .min_size(vec2(MIN_TOUCH_DP, MIN_TOUCH_DP))
                    .desired_width(200.0),
            );
            assert!(search.rect.width() >= MIN_TOUCH_DP);
            assert!(search.rect.height() >= MIN_TOUCH_DP);
        })
        .drop_without_applying_deltas();
    }

    #[test]
    fn rendered_modals_block_canvas_and_escape() {
        let ctx = Context::default();
        let id = Id::unique("rendered-modal-test");
        let mut state = HybridShellState::default();
        state.set_files(
            (0..10_000)
                .map(|i| PathBuf::from(format!("media/file-{i}.png")))
                .collect(),
        );
        state.set_layers(
            (0..10_000)
                .map(|id| LayerEntry {
                    id,
                    name: format!("Layer {id}"),
                    visible: true,
                    locked: false,
                })
                .collect(),
            Some(0),
        );
        state.set_bottom_inset_dp(24.0);
        let screen_rect = Some(Rect::from_min_size(Pos2::ZERO, vec2(800.0, 600.0)));
        let mut output = ShellOutput::default();
        for modal in [
            ActiveModal::FileBrowser,
            ActiveModal::LayerManager,
            ActiveModal::ExportSheet,
        ] {
            assert!(state.open_modal(modal));
            // First pass establishes the Area geometry, second is the idle frame.
            for _ in 0..2 {
                ctx.run_ui(
                    egui::RawInput {
                        screen_rect,
                        ..Default::default()
                    },
                    |ui| {
                        output = state.show(ui.ctx(), id);
                    },
                )
                .drop_without_applying_deltas();
                assert!(output.modal_blocks_canvas);
            }
            assert!(!output.needs_repaint);
            // A raw pinch still exists in egui input, but the host gate is set.
            let events = vec![
                egui::Event::PointerMoved(pos2(5.0, 5.0)),
                egui::Event::MouseWheel {
                    unit: egui::MouseWheelUnit::Point,
                    delta: vec2(0.0, 80.0),
                    phase: egui::TouchPhase::Move,
                    source: egui::MouseWheelSource::Unknown,
                    modifiers: Modifiers::NONE,
                },
                egui::Event::Zoom(1.2),
            ];
            ctx.run_ui(
                egui::RawInput {
                    screen_rect,
                    events,
                    ..Default::default()
                },
                |ui| {
                    output = state.show(ui.ctx(), id);
                    assert!(output.modal_blocks_canvas);
                    // At (5,5), the wheel is over the scrim, not the surface.
                    assert_eq!(ui.input(|i| i.smooth_scroll_delta), Vec2::ZERO);
                },
            )
            .drop_without_applying_deltas();

            let events = vec![egui::Event::Key {
                key: Key::Escape,
                physical_key: Some(Key::Escape),
                pressed: true,
                repeat: false,
                modifiers: Modifiers::NONE,
            }];
            ctx.run_ui(
                egui::RawInput {
                    screen_rect,
                    events,
                    ..Default::default()
                },
                |ui| {
                    output = state.show(ui.ctx(), id);
                },
            )
            .drop_without_applying_deltas();
            assert_eq!(state.active_modal(), ActiveModal::None);
            assert!(output.modal_blocks_canvas);
        }
    }

    // Drive actual egui buttons with synthetic pointer events, using the
    // painted label positions instead of duplicating the layout math in tests.
    #[test]
    fn actual_shell_actions() {
        fn labels(shape: &egui::epaint::Shape, out: &mut Vec<(String, Pos2)>) {
            match shape {
                egui::epaint::Shape::Text(t) => out.push((
                    t.galley.job.text.clone(),
                    t.pos + t.galley.rect.center().to_vec2(),
                )),
                egui::epaint::Shape::Vec(shapes) => {
                    for shape in shapes {
                        labels(shape, out);
                    }
                }
                _ => {}
            }
        }
        fn frame(
            ctx: &Context,
            state: &mut HybridShellState,
            events: Vec<egui::Event>,
        ) -> (ShellOutput, Vec<(String, Pos2)>) {
            let mut output = ShellOutput::default();
            let rendered = ctx.run_ui(
                egui::RawInput {
                    screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(800.0, 600.0))),
                    events,
                    ..Default::default()
                },
                |ui| {
                    output = state.show(ui.ctx(), Id::unique("action-test"));
                },
            );
            let mut text = Vec::new();
            for shape in &rendered.shapes {
                labels(&shape.shape, &mut text);
            }
            rendered.drop_without_applying_deltas();
            (output, text)
        }
        fn click(ctx: &Context, state: &mut HybridShellState, label: &str) -> ShellOutput {
            frame(ctx, state, vec![]);
            let (_, text) = frame(ctx, state, vec![]);
            let pos = text
                .iter()
                .rev()
                .find(|(text, _)| text == label)
                .unwrap_or_else(|| panic!("Missing {label}; labels: {text:?}"))
                .1;
            let pointer = |pressed| egui::Event::PointerButton {
                pos,
                button: egui::PointerButton::Primary,
                pressed,
                modifiers: Modifiers::NONE,
            };
            frame(
                ctx,
                state,
                vec![egui::Event::PointerMoved(pos), pointer(true)],
            );
            frame(ctx, state, vec![pointer(false)]).0
        }
        let ctx = Context::default();
        let mut state = HybridShellState::default();
        state.set_files(vec!["media/Poster.png".into()]);
        state.set_layers(
            vec![LayerEntry {
                id: 9,
                name: "Foreground".into(),
                visible: true,
                locked: false,
            }],
            None,
        );
        click(&ctx, &mut state, "Files");
        assert_eq!(state.active_modal(), ActiveModal::FileBrowser);
        assert_eq!(
            click(&ctx, &mut state, "Poster.png").action,
            Some(ShellAction::OpenFile("media/Poster.png".into()))
        );
        // Android sends touch events alongside primary-pointer events. Drag
        // a file row rather than tapping it; it should scroll without opening.
        state.set_files(
            (0..1_000)
                .map(|i| PathBuf::from(format!("file-{i}.png")))
                .collect(),
        );
        click(&ctx, &mut state, "Files");
        frame(&ctx, &mut state, vec![]);
        let (_, text) = frame(&ctx, &mut state, vec![]);
        assert!(
            text.iter()
                .filter(|(label, _)| label.starts_with("file-"))
                .count()
                < 20
        );
        let from = text
            .iter()
            .find(|(label, _)| label == "file-4.png")
            .unwrap()
            .1;
        let to = from - vec2(0.0, 180.0);
        let touch = |phase, pos| egui::Event::Touch {
            device_id: egui::TouchDeviceId(1),
            id: egui::TouchId(1),
            phase,
            pos,
            force: None,
        };
        let pointer = |pressed, pos| egui::Event::PointerButton {
            pos,
            button: egui::PointerButton::Primary,
            pressed,
            modifiers: Modifiers::NONE,
        };
        // End the preceding mouse simulation before starting a fresh touch.
        frame(&ctx, &mut state, vec![egui::Event::PointerGone]);
        for events in [
            vec![
                egui::Event::PointerMoved(from),
                pointer(true, from),
                touch(egui::TouchPhase::Start, from),
            ],
            vec![
                egui::Event::PointerMoved(to),
                touch(egui::TouchPhase::Move, to),
            ],
            vec![
                pointer(false, to),
                touch(egui::TouchPhase::End, to),
                egui::Event::PointerGone,
            ],
        ] {
            let (out, _) = frame(&ctx, &mut state, events);
            assert!(out.modal_blocks_canvas);
            assert!(out.action.is_none());
        }
        let (_, text) = frame(&ctx, &mut state, vec![]);
        assert!(!text.iter().any(|(label, _)| label == "file-0.png"));
        click(&ctx, &mut state, "Close");
        click(&ctx, &mut state, "Layers");
        assert_eq!(state.active_modal(), ActiveModal::LayerManager);
        assert_eq!(
            click(&ctx, &mut state, "Foreground").action,
            Some(ShellAction::SelectLayer(9))
        );
        assert_eq!(
            click(&ctx, &mut state, "Hide").action,
            Some(ShellAction::SetLayerVisibility {
                id: 9,
                visible: false
            })
        );
        assert_eq!(
            click(&ctx, &mut state, "Lock").action,
            Some(ShellAction::SetLayerLocked {
                id: 9,
                locked: true
            })
        );
        click(&ctx, &mut state, "Close");
        click(&ctx, &mut state, "Export");
        assert_eq!(state.active_modal(), ActiveModal::ExportSheet);
        click(&ctx, &mut state, "WEBP");
        click(&ctx, &mut state, "200%");
        assert_eq!(
            click(&ctx, &mut state, "Export").action,
            Some(ShellAction::Export(ExportConfig {
                format: ExportFormat::Webp,
                scale_percent: 200
            }))
        );
    }

    #[test]
    fn bottom_inset_is_not_double_counted() {
        let viewport = Rect::from_min_size(Pos2::ZERO, vec2(800.0, 600.0));
        let content = Rect::from_min_max(Pos2::ZERO, pos2(800.0, 576.0));
        assert_eq!(bottom_padding(content, viewport, 24.0), 24.0);
        assert_eq!(bottom_padding(content, viewport, 32.0), 32.0);
        assert_eq!(
            modal_rect(ActiveModal::ExportSheet, content, viewport, 24.0).bottom(),
            600.0
        );
    }
}
