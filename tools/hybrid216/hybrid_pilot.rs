//! The shell has its own egui input state. Only a neutral input packet reaches
//! the live editor during a shell gesture. Both passes share the Android GPU.
#[cfg(target_os = "android")]
use super::VectorCraftAndroidApp;
use crate::hybrid_shell::{HybridShellState, ShellAction};
#[cfg(target_os = "android")]
use crate::hybrid_shell::{ActiveModal, LayerEntry, ExportFormat};
use egui::{Context, Id, RawInput, TextureId};
#[cfg(target_os = "android")]
use serde_json::json;
use std::collections::HashMap;

#[derive(Default)]
pub struct Pilot {
    shell: HybridShellState,
    chrome: Context,
    #[cfg(target_os = "android")]
    recent: Vec<String>,
    textures: HashMap<TextureId, TextureId>,
    paint: Vec<(egui::Rect, egui::Shape)>,
    platform: Option<egui::PlatformOutput>,
    captured: bool,
    cancel: bool,
    pending: Option<ShellAction>,
}

impl Pilot {
    fn id() -> Id { Id::unique("vc.workspace.216") }

    pub fn prepare(&mut self, host: &Context, raw: &RawInput, mode: u8) -> bool {
        let ctx = &self.chrome;
        ctx.set_zoom_factor(host.zoom_factor());
        ctx.set_global_style(host.global_style());
        if let Some(insets) = raw.safe_area_insets {
            self.shell.set_bottom_inset_dp(insets.0.bottom);
        }
        self.shell.set_material(mode);
        let mut result = crate::hybrid_shell::ShellOutput::default();
        let mut frame = ctx.run_ui(raw.clone(), |ui| {
            result = self.shell.show(ui.ctx(), Self::id());
        });
        let bar = ctx.memory(|m| m.area_rect(Self::id().with("top-bar")));
        let pressed = raw.events.iter().any(|e| match e {
            egui::Event::PointerButton {pos, pressed:true, ..} |
            egui::Event::Touch {pos, phase:egui::TouchPhase::Start, ..} =>
                bar.is_some_and(|r| r.contains(*pos)),
            _ => false,
        });
        let block = result.modal_blocks_canvas || pressed || self.captured;
        if block && !self.captured { self.cancel = true; }
        self.captured = self.shell.modal_blocks_canvas() ||
            (block && ctx.input(|i| i.pointer.any_down() || i.any_touches()));
        if let Some(action) = result.action { self.pending = Some(action); }
        if result.needs_repaint { host.request_repaint(); }
        if let Some(delay) = frame.viewport_output.get(&egui::ViewportId::ROOT)
            .map(|v| v.repaint_delay).filter(|delay| *delay != std::time::Duration::MAX) {
            host.request_repaint_after(delay);
        }
        self.platform = block.then(|| std::mem::take(&mut frame.platform_output));
        // Never overwrite the editor's font atlas (both contexts start at Managed(0)).
        let manager = host.tex_manager();
        for (key, updates) in frame.textures_delta.set.drain() {
            for delta in updates {
                if let Some(&mapped) = self.textures.get(&key) {
                    manager.write().set(mapped, delta);
                } else {
                    let mapped = manager.write().alloc("Hybrid shell".into(), delta.image, delta.options);
                    self.textures.insert(key, mapped);
                }
            }
        }
        self.paint.clear();
        for clipped in ctx.tessellate(std::mem::take(&mut frame.shapes), frame.pixels_per_point) {
            let shape = match clipped.primitive {
                egui::epaint::Primitive::Mesh(mut mesh) => {
                    let Some(&texture) = self.textures.get(&mesh.texture_id) else { continue };
                    mesh.texture_id = texture;
                    egui::Shape::mesh(mesh)
                }
                egui::epaint::Primitive::Callback(cb) => egui::Shape::Callback(cb),
            };
            self.paint.push((clipped.clip_rect, shape));
        }
        for key in frame.textures_delta.free.drain() {
            if let Some(mapped) = self.textures.remove(&key) { manager.write().free(mapped); }
        }
        block
    }

    pub fn present(&mut self, ctx: &Context) {
        let painter = ctx.layer_painter(egui::LayerId::unique(egui::Order::Foreground, Self::id()));
        for (clip, shape) in &self.paint {
            painter.with_clip_rect(*clip).add(shape.clone());
        }
        if let Some(output) = self.platform.take() { ctx.output_mut(|o| o.append(output)); }
    }
}

#[cfg(target_os = "android")]
impl VectorCraftAndroidApp {
    pub(crate) fn hybrid_input(&mut self, ctx: &Context, raw: &mut RawInput) -> bool {
        if !self.pilot.captured && (self.inner.android_dialog_open() || self.stylus_wheel.is_visible()
            || self.inner.ui.palette_open) {
            self.pilot.paint.clear();
            return false;
        }
        if self.pilot.recent != self.inner.ui.recent_files {
            self.pilot.recent.clone_from(&self.inner.ui.recent_files);
            let files = self.pilot.recent.iter().filter_map(|path| self.staged_media_file(path)).collect();
            self.pilot.shell.set_files(files);
        }
        if self.pilot.shell.active_modal() == ActiveModal::LayerManager {
            let mut layers = Vec::new();
            let mut selected = None;
            if let Some(doc) = self.inner.session.active() {
                selected = doc.active_layer.map(|id| id.0);
                layers.extend(doc.doc.layers.iter().map(|l| LayerEntry {
                    id: l.id.0, name: l.name.as_deref().unwrap_or("Layer").to_owned(),
                    locked: l.locked, visible: l.visible,
                }));
            }
            self.pilot.shell.set_layers(layers, selected);
        }
        if self.pilot.captured {
            self.ime.poll(&self.pilot.chrome, raw);
            super::apply_android_modifiers(&mut self.modifiers, raw);
        }
        egui::glass::ensure(ctx);
        self.pilot.chrome.data_mut(|d| d.insert_temp(Id::unique("hybrid.lens"),
            egui::glass::surface as fn(egui::Rect, bool, bool) -> egui::Shape));
        let mode = if egui::glass::panel_active(ctx) { egui::glass::panel_mode(ctx) } else { 0 };
        if !self.pilot.prepare(ctx, raw, mode) { return false; }
        raw.events.clear();
        raw.dropped_files.clear();
        raw.hovered_files.clear();
        let _ = winit::platform::android::vc_pen_motion_take();
        let _ = android_activity::vc_stylus_native_take();
        for _ in 0..12 {
            if !matches!(self.bridge.vc_stylus_poll(), Ok(Some(_))) { break; }
        }
        let _ = self.bridge.poll_hidden_ime_close();
        if self.pilot.cancel {
            raw.screen_rect.get_or_insert_with(|| ctx.viewport_rect());
            ctx.stop_dragging();
            ctx.memory_mut(|m| m.stop_text_input());
            ctx.input_mut(|i| *i = Default::default());
        }
        true
    }

    pub(crate) fn hybrid_dispatch(&mut self, ui: &egui::Ui) {
        if std::mem::take(&mut self.pilot.cancel) {
            self.inner.cancel_hybrid_input(ui);
        }
        let Some(action) = self.pilot.pending.take() else { return };
        if let Err(e) = self.hybrid_apply(action) {
            self.inner.ui.status = format!("Workspace: {e}");
        }
        ui.ctx().request_repaint();
    }

    fn hybrid_apply(&mut self, action: ShellAction) -> Result<(), String> {
        use vectorcraft_ui_egui::io;
        match action {
            ShellAction::OpenFile(path) => {
                let name = path.to_str().ok_or("Invalid staged filename")?;
                if self.staged_media_file(name).as_ref() != Some(&path) ||
                    !self.inner.ui.recent_files.iter().any(|p| p == name) {
                    return Err("File is no longer staged".into());
                }
                io::open_path(&mut self.inner, name)?;
            }
            ShellAction::SelectLayer(id) => { self.inner.run("layer.setCurrent", json!({"id":id}))?; }
            ShellAction::SetLayerVisibility{id,visible} => {
                self.inner.run("layer.setProps", json!({"id":id,"visible":visible}))?;
            }
            ShellAction::SetLayerLocked{id,locked} => {
                self.inner.run("layer.setProps", json!({"id":id,"locked":locked}))?;
            }
            ShellAction::Export(c) => {
                let opts = json!({"scale": f64::from(c.scale_percent.clamp(50,400))/100.0});
                if c.format == ExportFormat::Pdf {
                    io::export_pdf(&mut self.inner, opts)?;
                } else {
                    let ext = c.format.label().to_ascii_lowercase();
                    io::export(&mut self.inner, Some(&ext), None, &opts)?;
                }
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn isolate_toolbar_press_and_modal_release() {
        let host = Context::default();
        let mut p = Pilot::default();
        let mut raw = RawInput { screen_rect: Some(egui::Rect::from_min_size(egui::Pos2::ZERO, egui::vec2(900.,600.))), ..Default::default() };
        for mode in [0,1,2] {
            assert!(!p.prepare(&host, &raw, mode));
        }
        let rect = p.chrome.memory(|m| m.area_rect(Pilot::id().with("top-bar"))).unwrap();
        let pos = rect.left_center() + egui::vec2(43., 0.);
        for pressed in [true,false] {
            raw.events = vec![egui::Event::PointerMoved(pos), egui::Event::PointerButton{
                pos, pressed, button:egui::PointerButton::Primary, modifiers:egui::Modifiers::NONE}];
            assert!(p.prepare(&host,&raw,2));
        }
        assert_eq!(p.shell.active_modal(), crate::hybrid_shell::ActiveModal::FileBrowser);
        p.shell.close_modal();
        raw.events.clear();
        assert!(p.prepare(&host,&raw,2));
        assert!(!p.prepare(&host,&raw,2));
    }
}
