//! GridCraft Android wheel: the approved PhotoCraft Default radial layout,
//! with Gc deep-green/lime branding and guarded spreadsheet-only commands.
//! Wheel pointers are captured in raw_input_hook BEFORE the workbook sees them.
//! The preview is deliberately non-interactive and is rendered at exact size.
use eframe::egui::{self, Color32, Context, FontId, Id, Order, Pos2, RawInput, Sense, Shape, Stroke, StrokeKind, Ui, pos2, vec2};
use gridcraft_ui_egui::SheetApp;
use std::{path::PathBuf, time::{Duration, Instant}};

const R: f32 = 128.0;
const INNER: f32 = 46.0;
const SIZE: f32 = 312.0;
// Match PhotoCraft's actual 312pt Default size, not GridCraft's earlier 12% over-scale.
const FEEDBACK_HOLD: Duration = Duration::from_millis(1900);
const FEEDBACK_FADE: Duration = Duration::from_millis(500);
const WAIT: Duration = Duration::from_millis(400);
const LABELS: [&str; 16] = [
    "Select", "Format", "Function", "Fill Down",
    "Copy", "Paste", "Undo", "Redo",
    "Prev Sheet", "Next Sheet", "Zoom +", "Zoom -",
    "Save", "Clear", "Go To", "New Sheet",
];
const DEFAULT: [usize; 8] = [0, 1, 2, 3, 4, 5, 6, 7];
/// DeckCraft-inspired white-outline pictograms, not the previous mixed toolkit
/// icons. Every slot is drawn using one stroke weight and matching dimensions.
// GridCraft Android.5: stable return-arrow geometry, matched exactly for
// Undo/Redo by horizontal mirroring. No self-intersections, extra tail,
// cursor characters or mismatched icon sets.
fn deck_style_curved_arrow(p: &egui::Painter, rect: egui::Rect, redo: bool) {
    let scale = rect.width() / 24.0;
    let c = rect.center();
    let stroke = Stroke::new(2.15 * scale, Color32::WHITE);
    // Mirror the same geometry, so Undo clearly points left and Redo right.
    let mirror = if redo { -1.0 } else { 1.0 };
    let pt = |x: f32, y: f32| c + vec2(x * mirror, y) * scale;
    // A quarter-round return shaft ending in a straight horizontal head.
    let mut path = Vec::with_capacity(17);
    for i in 0..=16 {
        let t = i as f32 / 16.0;
        let u = 1.0-t;
        // Cubic: from right/bottom to left/top, with a rounded bend.
        let x = u*u*u*8.0 + 3.0*u*u*t*8.0 + 3.0*u*t*t*4.0 + t*t*t*(-8.0);
        let y = u*u*u*8.5 + 3.0*u*u*t*(-1.5) + 3.0*u*t*t*(-5.5) + t*t*t*(-5.5);
        path.push(pt(x,y));
    }
    p.add(Shape::line(path, stroke));
    p.add(Shape::line(vec![pt(-3.0,-10.0),pt(-8.0,-5.5),pt(-3.0,-1.0)],stroke));
}
/// No multicolour filled toolbar art or platform-dependent emoji icon glyphs.
fn draw_icon(p: &egui::Painter, rect: egui::Rect, action: usize) {
    let centre = rect.center();
    let scale = rect.width() / 24.0;
    let pt = |x: f32, y: f32| centre + vec2(x, y) * scale;
    let stroke = Stroke::new(2.0 * scale, Color32::WHITE);
    let line = |coords: &[(f32, f32)]| {
        p.add(Shape::line(
            coords.iter().map(|&(x,y)| pt(x,y)).collect::<Vec<_>>(), stroke));
    };
    let seg = |a: (f32,f32), b: (f32,f32)| {
        p.line_segment([pt(a.0,a.1),pt(b.0,b.1)],stroke);
    };
    let box_at = |x1:f32,y1:f32,x2:f32,y2:f32| {
        p.rect_stroke(egui::Rect::from_min_max(pt(x1,y1),pt(x2,y2)),
            2.0*scale,stroke,StrokeKind::Inside);
    };
    match action {
        0 => { // Select: arrow/cursor; same outline weight as other slots.
            line(&[(-7.0,-10.0),(-7.0,7.0),(-2.0,3.0),(2.0,11.0),
                (5.0,9.0),(1.0,1.0),(8.0,1.0),(-7.0,-10.0)]);
        }
        1 => { // Format cells: bordered 2x2 worksheet.
            box_at(-9.0,-9.0,9.0,9.0);
            seg((-9.0,-1.0),(9.0,-1.0));
            seg((0.0,-9.0),(0.0,9.0));
        }
        2 => { // Standard spreadsheet function mark: clean, readable "fx".
            p.text(centre, egui::Align2::CENTER_CENTER, "fx",
                FontId::proportional(19.0 * scale), Color32::WHITE);
        }
        3 => { // Fill Down: two outlined cells and down arrow.
            box_at(-9.0,-9.0,3.0,9.0);
            seg((-9.0,0.0),(3.0,0.0));
            seg((8.0,-7.0),(8.0,7.0));
            line(&[(4.0,3.0),(8.0,7.0),(12.0,3.0)]);
        }
        4 => { // Copy.
            box_at(-8.0,-9.0,4.0,4.0);
            box_at(-3.0,-4.0,9.0,9.0);
        }
        5 => { // Paste: clipboard.
            box_at(-8.0,-7.0,8.0,10.0);
            box_at(-4.0,-10.0,4.0,-5.0);
            seg((-4.0,0.0),(4.0,0.0));
            seg((-4.0,5.0),(3.0,5.0));
        }
        6 => deck_style_curved_arrow(p, rect, false), // Undo: left.
        7 => deck_style_curved_arrow(p, rect, true),  // Redo: right.
        8 => { // Previous sheet.
            box_at(-2.0,-9.0,9.0,9.0);
            line(&[(-3.0,-5.0),(-9.0,0.0),(-3.0,5.0)]);
        }
        9 => { // Next sheet.
            box_at(-9.0,-9.0,2.0,9.0);
            line(&[(3.0,-5.0),(9.0,0.0),(3.0,5.0)]);
        }
        10 | 11 => { // Zoom +/-.
            p.circle_stroke(pt(-2.0,-2.0),6.5*scale,stroke);
            seg((3.0,3.0),(10.0,10.0));
            seg((-5.5,-2.0),(1.5,-2.0));
            if action==10 { seg((-2.0,-5.5),(-2.0,1.5)); }
        }
        12 => { // Save.
            box_at(-9.0,-10.0,9.0,10.0);
            box_at(-5.0,2.0,5.0,10.0);
            seg((-4.0,-6.0),(3.0,-6.0));
        }
        13 => { // Clear contents: eraser outline.
            line(&[(-9.0,2.0),(-1.0,-8.0),(9.0,0.0),(2.0,9.0),
                (-4.0,9.0),(-9.0,2.0)]);
            seg((-3.0,-4.0),(5.0,3.0));
        }
        14 => { // Go To: crosshair.
            p.circle_stroke(centre,7.0*scale,stroke);
            p.circle_stroke(centre,2.0*scale,stroke);
            for (a,b) in [((-11.0,0.0),(-7.0,0.0)),((7.0,0.0),(11.0,0.0)),
                ((0.0,-11.0),(0.0,-7.0)),((0.0,7.0),(0.0,11.0))] { seg(a,b); }
        }
        _ => { // New sheet.
            box_at(-9.0,-9.0,5.0,9.0);
            seg((-9.0,-2.0),(5.0,-2.0));
            seg((-2.0,-9.0),(-2.0,9.0));
            seg((5.0,5.0),(12.0,5.0));
            seg((8.5,1.5),(8.5,8.5));
        }
    }
}
const DARK: Color32 = Color32::from_rgb(0, 104, 24);
const LIME: Color32 = Color32::from_rgb(171, 232, 128);
const BRIGHT: Color32 = Color32::from_rgb(110, 241, 79);

pub struct Wheel {
    pub enabled: bool,
    pub settings_open: bool,
    slots: [usize; 8],
    wheel_style: u8, // 0 follows panels, 1 standard, 2 regular, 3 clear
    size_percent: f32,
    opacity_percent: f32,
    settings_path: Option<PathBuf>,
    open: bool,
    center: Option<Pos2>,
    preview_center: Option<Pos2>,
    hover: Option<Pos2>,
    last_stylus_hover: Option<Instant>,
    stylus_hover_point: Option<Pos2>,
    contact_point: Option<Pos2>,
    contact_updated: Option<Instant>,
    hover_blocked: bool,
    suppress_release: bool,
    single_wait: Option<(Instant, Option<Pos2>)>,
    pending_action: Option<usize>,
    opened_at: Instant,
    message: &'static str,
    message_at: Instant,
}
impl Wheel {
    pub fn new() -> Self {
        // HOME is GridCraft's existing writable Android private directory,
        // also used for the imported-font cache.
        let settings_path = std::env::var_os("HOME")
            .map(PathBuf::from).map(|p| p.join("gridcraft-stylus-wheel-v1"));
        let mut result = Self {
            enabled: false, settings_open: false, slots: DEFAULT,
            wheel_style: 0, size_percent: 75.0, opacity_percent: 85.0, settings_path,
            open: false, center: None, preview_center: None, hover: None,
            last_stylus_hover: None, stylus_hover_point: None, contact_point: None,
            contact_updated: None,
            hover_blocked: false,
            suppress_release: false, single_wait: None, pending_action: None,
            opened_at: Instant::now(),
            message: "Hover to highlight • tap tip to select",
            message_at: Instant::now(),
        };
        if let Some(raw) = result.settings_path.as_ref()
            .and_then(|p| std::fs::read_to_string(p).ok())
        {
            let fields: Vec<_> = raw.trim().split('|').collect();
            if (fields.len()==5 && fields[0]=="v1") || (fields.len()==6 && fields[0]=="v2") {
                result.wheel_style=fields.get(5).and_then(|s|s.parse::<u8>().ok()).filter(|n| *n<=3).unwrap_or(0);
                result.enabled = fields[1] == "1";
                let chosen: Vec<usize> = fields[2].split(',')
                    .filter_map(|s| s.parse().ok()).collect();
                if chosen.len() == 8 && chosen.iter().all(|n| *n < LABELS.len())
                    && chosen.iter().enumerate().all(|(i,n)| !chosen[..i].contains(n)) {
                    result.slots.copy_from_slice(&chosen);
                }
                if let Ok(v) = fields[3].parse::<f32>() {
                    if v.is_finite() { result.size_percent = v.clamp(75.0, 125.0); }
                }
                if let Ok(v) = fields[4].parse::<f32>() {
                    if v.is_finite() { result.opacity_percent = v.clamp(60.0, 100.0); }
                }
            }
        }
        result
    }
    fn notify(&mut self, message: &'static str) {
        self.message = message;
        self.message_at = Instant::now();
    }
    fn persist(&self) {
        let Some(path) = &self.settings_path else { return; };
        let data = format!("v2|{}|{}|{:.0}|{:.0}|{}", u8::from(self.enabled),
            self.slots.iter().map(usize::to_string).collect::<Vec<_>>().join(","),
            self.size_percent, self.opacity_percent, self.wheel_style);
        if let Err(e) = std::fs::write(path, data) {
            log::warn!("GridCraft wheel settings: {e}");
        }
    }
    fn glass_mode(&self,ctx:&Context)->u8 {
        ctx.data_mut(|d| {
            let mode=if !d.get_temp::<bool>(Id::new("gc.glass.hardware")).unwrap_or(false) {0}
                else if self.wheel_style==0 {d.get_temp::<u8>(Id::new("gc.panel.mode")).unwrap_or(0)}
                else {self.wheel_style-1};
            d.insert_temp(Id::new("gc.wheel.effective"),mode);
            mode
        })
    }
    fn scale(&self) -> f32 { self.size_percent / 100.0 }
    fn hit_at(&self, at: Pos2, center: Pos2) -> Option<usize> {
        let delta = at - center;
        let distance = delta.length();
        if distance < INNER*self.scale() || distance > (R+8.0)*self.scale() {
            return None;
        }
        Some((((delta.y.atan2(delta.x).to_degrees()+112.5)
            .rem_euclid(360.0)/45.0).floor() as usize).min(7))
    }
    fn hit(&self, at: Pos2) -> Option<usize> {
        self.hit_at(at, self.center?)
    }
    fn input_center(&self) -> Option<Pos2> {
        if self.settings_open { self.preview_center }
        else if self.open { self.center }
        else { None }
    }
    fn pointer_inside(&self, at: Pos2) -> bool {
        self.input_center().is_some_and(|c|
            (at-c).length() <= (R+8.0)*self.scale())
    }
    fn position(&mut self, ctx: &Context, at: Option<Pos2>) {
        let content = ctx.content_rect();
        let size = SIZE * self.scale();
        let inset = size / 2.0 + 11.0;
        let at = at.unwrap_or(content.center());
        self.center = Some(pos2(
            at.x.clamp(content.min.x + inset, (content.max.x - inset).max(content.min.x + inset)),
            at.y.clamp(content.min.y + inset, (content.max.y - inset).max(content.min.y + inset)),
        ));
        self.open = true;
        self.opened_at = Instant::now();
        self.notify("Hover to highlight • tap tip to select");
        ctx.request_repaint();
    }
    pub fn show_at_pointer(&mut self, ctx: &Context) {
        if !self.enabled { return; }
        self.single_wait = None;
        self.position(ctx, self.hover.or_else(|| ctx.input(|i| i.pointer.hover_pos())));
    }
    pub fn signal(&mut self, code: &str, ctx: &Context) {
        if !self.enabled || self.settings_open { return; }
        if code == "S" {
            if self.open {
                self.open = false;
                self.single_wait = None;
                self.notify("Wheel cancelled");
            } else {
                self.single_wait = Some((Instant::now(), self.hover));
            }
        } else if code == "D" {
            // Double-press opens immediately; avoid destructive spreadsheet actions.
            self.single_wait = None;
            self.position(ctx, self.hover);
        }
        ctx.request_repaint_after(WAIT);
    }
    pub fn capture(&mut self, ctx: &Context, raw: &mut RawInput) {
        if !self.enabled { return; }
        // Guard only the actual wheel area (or canvas-side live preview).
        // GridCraft still receives input outside it, including the dialog.
        // Empty event batches need no scratch allocation; still process timers below.
        let mut keep = if raw.events.is_empty() { Vec::new() }
            else { Vec::with_capacity(raw.events.len()+1) };
        for event in raw.events.drain(..) {
            match event {
                egui::Event::PointerMoved(p) => {
                    if !self.last_stylus_hover.is_some_and(|t|
                        t.elapsed() < Duration::from_millis(300)) {
                        self.hover = Some(p);
                    }
                    if self.pointer_inside(p) {
                        if !self.hover_blocked {
                            keep.push(egui::Event::PointerGone);
                            self.hover_blocked = true;
                        }
                    } else {
                        self.hover_blocked = false;
                        keep.push(egui::Event::PointerMoved(p));
                    }
                }
                egui::Event::Touch {pos, ..} if self.pointer_inside(pos) => {
                    // Pen/touch on the floating preview must never select a cell.
                }
                egui::Event::PointerButton {pos, pressed: true, ..}
                    if self.pointer_inside(pos) => {
                    if !self.settings_open && self.open {
                        self.pending_action = self.hit(pos).map(|i| self.slots[i]);
                        self.open = false;
                        if self.pending_action.is_some() {
                            self.notify("Wheel selection accepted");
                        } else {
                            self.notify("Wheel cancelled");
                        }
                    }
                    self.suppress_release = true;
                    self.hover_blocked = false;
                    ctx.request_repaint();
                }
                egui::Event::PointerButton {pressed: false, ..}
                    if self.suppress_release => {
                    self.suppress_release = false;
                }
                egui::Event::Key {key: egui::Key::Escape, pressed: true, ..}
                    if self.open && !self.settings_open => {
                    self.open = false;
                    self.notify("Wheel cancelled");
                }
                other => keep.push(other),
            }
        }
        if !keep.is_empty() || raw.events.capacity() == 0 { raw.events = keep; }
        if let Some((when, at)) = self.single_wait {
            if when.elapsed() >= WAIT {
                self.single_wait = None;
                self.position(ctx, at.or(self.hover));
            } else { ctx.request_repaint_after(WAIT.saturating_sub(when.elapsed())); }
        }
        // Wheel-owned hover is erased *from workbook input*, not from the
        // stylus coordinate used to paint the highlight and cursor overlay.
        if !self.hover_blocked && self.hover.is_some_and(|p| self.pointer_inside(p)) {
            raw.events.push(egui::Event::PointerGone);
            self.hover_blocked = true;
        }
    }
    /// MotionEvent HOVER_ENTER/MOVE/EXIT from the real Android stylus.
    /// Java reports pixel coordinates; egui works in logical points.
    /// Updates only the floating wheel and NEVER injects a workbook click.
    pub fn stylus_hover(&mut self, report: &str, ctx: &Context) {
        if !self.enabled { return; }
        if report == "E" {
            self.hover = None;
            self.last_stylus_hover = None;
            self.stylus_hover_point = None;
            ctx.request_repaint();
            return;
        }
        let Some(data) = report.strip_prefix("M:") else { return; };
        let Some((x,y)) = data.split_once(',') else { return; };
        let Ok(x) = x.parse::<f32>() else { return; };
        let Ok(y) = y.parse::<f32>() else { return; };
        if !x.is_finite() || !y.is_finite() { return; }
        let ppp = ctx.pixels_per_point().max(0.5);
        let point = pos2(x / ppp, y / ppp);
        if !ctx.content_rect().expand(24.0).contains(point) { return; }
        self.hover = Some(point);
        self.stylus_hover_point = Some(point);
        self.last_stylus_hover = Some(Instant::now());
        // This also updates wheel highlighting without a tap: stylus
        // HOVER_ENTER / MOVE, unlike PointerButton, is never a selection.
        // GC_HOVER_PRECONTACT_V1: even with the wheel closed, show hover now.
        ctx.request_repaint();
    }

    /// Real contact is a fallback; it does not gate the hover cursor.
    /// ACTION_UP/CANCEL clears only the contact state.
    pub fn stylus_contact(&mut self, report: &str, ctx: &Context) {
        if !self.enabled { return; }
        if report == "U" {
            self.contact_point = None;
            self.contact_updated = None;
            ctx.request_repaint();
            return;
        }
        let Some(data) = report.strip_prefix("D:") else { return; };
        let Some((x,y)) = data.split_once(',') else { return; };
        let (Ok(x),Ok(y)) = (x.parse::<f32>(),y.parse::<f32>()) else { return; };
        if !x.is_finite() || !y.is_finite() { return; }
        let ppp = ctx.pixels_per_point().max(0.5);
        let point = pos2(x/ppp,y/ppp);
        if ctx.content_rect().contains(point) {
            self.contact_point = Some(point);
            self.contact_updated = Some(Instant::now());
            ctx.request_repaint();
        }
    }

    pub fn menu(&mut self, ctx: &Context) -> bool {
        let action_id = Id::new("gridcraft.android.wheel.menu");
        let action = ctx.data(|d| d.get_temp::<String>(action_id)).unwrap_or_default();
        if action.is_empty() { return false; }
        ctx.data_mut(|d| d.insert_temp(action_id, String::new()));
        match action.as_str() {
            "toggle" => {
                self.enabled = !self.enabled;
                self.open = false;
                self.single_wait = None;
                self.last_stylus_hover = None;
                self.stylus_hover_point = None;
                self.contact_point = None;
                self.contact_updated = None;
                self.persist();
                self.notify(if self.enabled { "Wheel ON • hover + single press" }
                    else { "Wheel OFF" });
                true
            }
            "settings" => {
                self.settings_open = true;
                self.open = false;
                self.notify("Customize the Default wheel");
                false
            }
            "show" => { self.show_at_pointer(ctx); false }
            _ => false,
        }
    }
    fn apply(&mut self, app: &mut SheetApp) {
        let Some(index) = self.pending_action.take() else { return };
        match index {
            6 | 7 => {
                // Same quiet history semantics as hardware Ctrl+Z/Ctrl+Y.
                // Commit the active cell before asking the engine to undo.
                if !app.commit_edit(0, 0, false, false) { return; }
                let command = if index == 6 { "edit.undo" } else { "edit.redo" };
                if let Err(e) = app.run(command, serde_json::json!({})) {
                    if !e.contains("nothing to undo") && !e.contains("nothing to redo")
                        && !e.contains("is not available right now") {
                        log::warn!("GridCraft stylus wheel {command}: {e}");
                    }
                }
            }
            1 => app.open_dialog("formatCells", serde_json::json!({})),
            2 => app.open_dialog("insertFunction", serde_json::json!({})),
            10 | 11 => {
                let z = app.session.active()
                    .and_then(|d| d.wb.active().map(|s| s.zoom)).unwrap_or(100);
                let delta = if index == 10 { 10 } else { -10 };
                app.run_or_alert("view.zoom",
                    serde_json::json!({"percent": (i32::from(z) + delta).clamp(10,400)}));
            }
            14 => app.open_dialog("goTo", serde_json::json!({})),
            _ => {
                let command = match index {
                    0 => "edit.selectAll", 3 => "edit.fillDown", 4 => "edit.copy",
                    5 => "edit.paste", 6 => "edit.undo", 7 => "edit.redo",
                    8 => "sheet.previous", 9 => "sheet.next", 12 => "file.save",
                    13 => "edit.clearContents", _ => "sheet.insert",
                };
                app.run_or_alert(command, serde_json::json!({}));
            }
        }
    }
    // GridCraft / PhotoCraft UI parity: same native window, same field order,
    // eight swap-select rows, appearance sliders, Restore Default, and actual
    // size preview BESIDE the dialog, never inside.
    fn customise(&mut self, ctx: &Context) {
        if !self.settings_open { return; }
        self.open = false;
        self.single_wait = None;
        let mut window_open = self.settings_open;
        let mut changed = false;
        let response = egui::Window::new("Stylus Wheel — Default")
            .id(Id::new("gc-wheel-settings"))
            .open(&mut window_open)
            .resizable(false).collapsible(false)
            .default_width(320.0)
            .show(ctx, |ui| {
                ui.label("Style: Default  •  8 segments");
                let options=["Follow panel style","Standard","Liquid Glass – Regular","Liquid Glass – Clear"];
                ui.horizontal(|ui| {
                    ui.label("Wheel style");
                    egui::ComboBox::from_id_salt("gc-wheel-material")
                        .selected_text(options[self.wheel_style as usize]).width(190.0)
                        .show_ui(ui,|ui| {
                            for (id,name) in options.iter().enumerate() {
                                if ui.selectable_value(&mut self.wheel_style,id as u8,*name).changed() {
                                    changed=true;
                                }
                            }
                        });
                });
                ui.label("Choose a shortcut for each position. Existing selections swap positions.");
                ui.separator();
                for slot in 0..8 {
                    ui.horizontal(|ui| {
                        ui.label(format!("Slot {}",slot+1));
                        let mut selected = self.slots[slot];
                        egui::ComboBox::from_id_salt(("gc-wheel-slot",slot))
                            .selected_text(LABELS[selected])
                            .width(180.0)
                            .show_ui(ui, |ui| {
                                for i in 0..LABELS.len() {
                                    ui.selectable_value(&mut selected,i,LABELS[i]);
                                }
                            });
                        if selected != self.slots[slot] {
                            if let Some(previous) = self.slots.iter().position(|n| *n==selected) {
                                self.slots[previous] = self.slots[slot];
                            }
                            self.slots[slot] = selected;
                            changed = true;
                        }
                    });
                }
                ui.separator();
                // PhotoCraft's native egui slider model, coloured like the
                // owner's Gc launcher. No custom green painted thumb here.
                ui.scope(|ui| {
                    let visuals=&mut ui.style_mut().visuals;
                    visuals.selection.bg_fill = DARK;
                    visuals.selection.stroke = Stroke::new(1.0,LIME);
                    visuals.widgets.active.bg_fill = DARK;
                    visuals.widgets.hovered.bg_fill = Color32::from_rgb(18,128,36);
                    changed |= ui.add(egui::Slider::new(&mut self.size_percent,75.0..=125.0)
                        .text("Wheel size").suffix("%")).changed();
                    changed |= ui.add(egui::Slider::new(&mut self.opacity_percent,60.0..=100.0)
                        .text("Opacity").suffix("%")).changed();
                });
                if ui.button("Restore Default").clicked() {
                    self.slots = DEFAULT;
                    self.wheel_style = 0;
                    self.size_percent = 75.0;
                    self.opacity_percent = 85.0;
                    changed = true;
                    self.notify("Default wheel restored");
                }
                ui.separator();
                ui.label("Actual-size preview appears beside this window.");
                ui.label("75–125% size and opacity match the real Stylus Wheel.");
                ui.label("Pen button: single opens wheel; hover to select a segment.");
            });
        self.settings_open = window_open;
        if !self.settings_open { self.preview_center = None; }
        if changed {
            self.persist();
            ctx.request_repaint();
        }
        if self.settings_open {
            if let Some(response) = response {
                let dialog = response.response.rect;
                let screen = ctx.content_rect();
                let size = SIZE * self.scale();
                let margin = 16.0;
                let x = if screen.right()-dialog.right() >= size + margin*2.0 {
                    (dialog.right()+screen.right())*0.5
                } else if dialog.left()-screen.left() >= size+margin*2.0 {
                    (dialog.left()+screen.left())*0.5
                } else { screen.center().x };
                let at = pos2(
                    x.clamp(screen.left()+size*0.5,
                        (screen.right()-size*0.5).max(screen.left()+size*0.5)),
                    dialog.center().y.clamp(screen.top()+size*0.5,
                        (screen.bottom()-size*0.5).max(screen.top()+size*0.5)),
                );
                self.preview_center=Some(at);
                let highlight=self.hover.and_then(|p|self.hit_at(p,at));
                egui::Area::new(Id::new("gc-wheel-actual-preview"))
                    .order(Order::Foreground).interactable(false)
                    .fixed_pos(at-vec2(size*0.5,size*0.5))
                    .show(ctx, |ui| {
                        let (rect,_) = ui.allocate_exact_size(vec2(size,size),Sense::hover());
                        self.paint(ui,rect,self.scale(),highlight);
                    });
            }
        }
    }
    pub fn render(&mut self, ctx: &Context, app: &mut SheetApp) {
        self.apply(app);
        self.customise(ctx);
        self.paint_notification(ctx);
        self.paint_stylus_pointer(ctx);
        if !self.enabled || !self.open || self.settings_open { return; }
        let Some(at) = self.center else { return; };
        let t = (self.opened_at.elapsed().as_secs_f32()/0.18).min(1.0);
        if t < 1.0 { ctx.request_repaint(); }
        let scale = self.scale() * (0.86+0.14*t);
        let size = SIZE * scale;
        let highlight = self.hover.and_then(|p| self.hit(p));
        egui::Area::new(Id::new("gc-wheel-visible"))
            .order(Order::Foreground).interactable(false)
            .fixed_pos(at-vec2(size/2.0,size/2.0))
            .show(ctx, |ui| {
                let (rect, _) = ui.allocate_exact_size(vec2(size,size), Sense::hover());
                self.paint(ui, rect, scale, highlight);
            });
        ctx.request_repaint_after(Duration::from_millis(100));
    }
    /// PhotoCraft's bottom-centre notification pill: 1.9s visible + 0.5s fade,
    /// same geometry and placement; use neutral dark greys and Gc branding.
    fn paint_notification(&self, ctx: &Context) {
        if !self.enabled && self.message != "Wheel OFF" { return; }
        let elapsed = self.message_at.elapsed();
        if elapsed >= FEEDBACK_HOLD + FEEDBACK_FADE { return; }
        let alpha = if elapsed <= FEEDBACK_HOLD { 1.0 }
            else { 1.0 - (elapsed-FEEDBACK_HOLD).as_secs_f32() /
                FEEDBACK_FADE.as_secs_f32() };
        let alpha = alpha.clamp(0.0,1.0);
        // The fully opaque hold is static; wake only at the fade boundary.
        let next = if elapsed < FEEDBACK_HOLD { FEEDBACK_HOLD - elapsed }
            else { Duration::from_millis(40).min(FEEDBACK_HOLD + FEEDBACK_FADE - elapsed) };
        ctx.request_repaint_after(next);
        let screen=ctx.content_rect();
        egui::Area::new(Id::new("gc-wheel-bottom-notification"))
            .order(Order::Foreground)
            .fixed_pos(pos2((screen.center().x-175.0).max(screen.min.x),
                screen.max.y-43.0))
            .interactable(false)
            .show(ctx, |ui| {
                let (rect,_) = ui.allocate_exact_size(vec2(350.0,31.0),Sense::hover());
                let painter=ui.painter_at(rect);
                painter.rect_filled(rect,13.0,
                    Color32::from_rgba_unmultiplied(46,47,49,(244.0*alpha) as u8));
                painter.rect_stroke(rect,13.0,
                    Stroke::new(1.0,Color32::from_rgba_unmultiplied(
                        99,103,101,(178.0*alpha) as u8)),StrokeKind::Inside);
                painter.text(rect.center(),egui::Align2::CENTER_CENTER,self.message,
                    FontId::proportional(11.0),
                    Color32::WHITE.gamma_multiply(alpha));
            });
    }

    /// A round stylus cursor must appear while the pen HOVERS, before touching.
    /// Touch contact is an optional fallback, not a prerequisite. The cursor
    /// remains non-interactive and never triggers a spreadsheet selection.
    /// The Java hover mailbox may not wake an idle native GameActivity.
    /// Poll only while the wheel feature is enabled, faster during active pen use.
    pub fn bridge_poll_interval(&self) -> Duration {
        if self.open || self.single_wait.is_some() || self.last_stylus_hover.is_some_and(|at| at.elapsed() < Duration::from_secs(2)) || self.contact_updated.is_some_and(|at| at.elapsed() < Duration::from_secs(2)) {
            Duration::from_millis(16)
        } else {
            Duration::from_millis(40)
        }
    }

    fn paint_stylus_pointer(&self, ctx: &Context) {
        if !self.enabled { return; }
        let hover_fresh = self.last_stylus_hover.is_some_and(|at|
            at.elapsed() < Duration::from_secs(2));
        let contact_fresh = self.contact_updated.is_some_and(|at|
            at.elapsed() < Duration::from_secs(2));
        let at = if hover_fresh { self.stylus_hover_point }
            else if contact_fresh { self.contact_point }
            else { None };
        let Some(at) = at else { return };
        if !ctx.content_rect().contains(at) { return; }
        egui::Area::new(Id::new("gc-hover-round-cursor"))
            .order(Order::Tooltip).interactable(false)
            .fixed_pos(at-vec2(10.0,10.0))
            .show(ctx, |ui| {
                let (rect,_) = ui.allocate_exact_size(
                    vec2(20.0,20.0),Sense::hover());
                let painter=ui.painter_at(rect);
                let c=rect.center();
                painter.circle_filled(c,4.5,Color32::from_rgba_unmultiplied(
                    171,232,128,180));
                painter.circle_stroke(c,6.5,Stroke::new(1.3,DARK));
            });
        ctx.request_repaint_after(Duration::from_millis(80));
    }

    fn gc_icon(ctx: &Context) -> egui::TextureHandle {
        let id = Id::new("gridcraft-wheel-approved-user-gc");
        if let Some(texture) = ctx.data(|d| d.get_temp::<egui::TextureHandle>(id)) {
            return texture;
        }
        // Same protected Gc launcher asset as the Android title bar, rendered
        // into a round transparent 128px RGBA by the isolated build overlay.
        const PIXELS: &[u8] = include_bytes!("gridcraft-wheel-gc.rgba");
        let image = egui::ColorImage::from_rgba_unmultiplied([128, 128], PIXELS);
        let texture = ctx.load_texture("gridcraft-wheel-gc-mark", image, egui::TextureOptions::LINEAR);
        ctx.data_mut(|d| d.insert_temp(id, texture.clone()));
        texture
    }
    fn paint(&self, ui: &mut Ui, rect: egui::Rect, scale: f32, highlighted: Option<usize>) {
        let c = rect.center();
        let painter = ui.painter_at(rect);
        // Twelve soft, tightly feathered layers: PhotoCraft's owner-approved shadow.
        for i in 0..12 {
            let spread = (12.0-i as f32*0.82)*scale;
            let alpha = (3.0 + i as f32*0.7) as u8;
            painter.circle_filled(c+vec2(0.8,2.0)*scale, R*scale+spread,
                Color32::from_rgba_unmultiplied(0,0,0,alpha));
        }
        painter.circle_filled(c,R*scale,Color32::from_rgba_unmultiplied(
            15,24,20,(244.0*self.opacity_percent/100.0) as u8));
        for i in 0..8 {
            let deg = -90.0 + i as f32 * 45.0;
            // PhotoCraft uses 43-degree wedges with fine 2-degree gutters.
            let a = (deg-21.5).to_radians();
            let b = (deg+21.5).to_radians();
            // One allocation for centre and all 17 arc samples.
            let mut vertices = Vec::with_capacity(18);
            vertices.push(c);
            for n in 0..=16 {
                let rad = a+(b-a)*n as f32/16.0;
                vertices.push(c+vec2(rad.cos(),rad.sin())*R*scale);
            }
            let active = highlighted == Some(i);
            // PhotoCraft reference: alternating graphite greys, NOT green
            // segments. Gc green is reserved for hover, centre and rim.
            let color = if active { Color32::from_rgb(20, 115, 40) }
                else if i % 2 == 0 { Color32::from_rgb(62, 63, 65) }
                else { Color32::from_rgb(46, 47, 49) };
            let color = color.gamma_multiply(self.opacity_percent/100.0);
            painter.add(Shape::convex_polygon(vertices,color,Stroke::new(
                if active { 1.8 } else { 0.65 },
                if active { BRIGHT } else { Color32::from_gray(75) },
            )));
            let point = c+vec2(deg.to_radians().cos(),deg.to_radians().sin())*87.0*scale;
            let icon_box = egui::Rect::from_center_size(point-vec2(0.0,10.0)*scale,
                vec2(24.0,24.0)*scale);
            draw_icon(&painter,icon_box,self.slots[i]);
            painter.text(point+vec2(0.0,13.0)*scale,egui::Align2::CENTER_CENTER,
                LABELS[self.slots[i]],FontId::proportional(11.0*scale),Color32::WHITE);
        }
        // Owner-approved thin Gc-green stroke for the circular wheel.
        painter.circle_stroke(c,R*scale,Stroke::new(0.8*scale,LIME));
        painter.circle_filled(c,(INNER+2.0)*scale,DARK);
        painter.circle_stroke(c,(INNER+2.0)*scale,Stroke::new(1.3,LIME));
        // Exact artwork-inspired round centre: deep-green solid, lime Gc letters.
        // No imported square icon or duplicate Android adaptive mask.
        let gc_mark = Self::gc_icon(ui.ctx());
        painter.image(gc_mark.id(), egui::Rect::from_center_size(
            c-vec2(0.0,8.0)*scale, vec2(50.0,50.0)*scale),
            egui::Rect::from_min_max(pos2(0.0,0.0),pos2(1.0,1.0)), Color32::WHITE);
        painter.text(c+vec2(0.0,23.0)*scale,egui::Align2::CENTER_CENTER,
            highlighted.map(|i| LABELS[self.slots[i]]).unwrap_or("Default"),
            FontId::proportional(10.0*scale),Color32::WHITE);
    }
}
