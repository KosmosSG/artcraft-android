"""Apply the pilot only to the disposable reconstructed VectorCraft workspace."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[2]
workspace = Path("builder/source/vectorcraft")
host = Path("builder/adapters/vectorcraft/src")
entry = host / "lib.rs"

def once(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise RuntimeError(f"Unexpected VectorCraft source for {anchor!r}")
    return source.replace(anchor, replacement)

src = entry.read_text()
for start, extra in [
    ("struct VectorCraftAndroidApp {", "\n    pilot: hybrid_pilot::Pilot,"),
    ("Box::new(VectorCraftAndroidApp {", "\n                pilot: Default::default(),"),
    ("fn raw_input_hook(&mut self, ctx: &egui::Context, raw: &mut egui::RawInput) {",
     "\n        if self.hybrid_input(ctx, raw) { return; }"),
    ("embed::before_ui(ui.ctx(), _frame);", "\n        self.hybrid_dispatch(ui);"),
    ("self.stylus_wheel.render(ui);", "\n        self.pilot.present(ui.ctx());")
]:
    src = once(src, start, start + extra)
src += "\nmod hybrid_shell;\nmod hybrid_pilot;\n"
# Own the contact in the adapter, independent of egui's per-pass cache.
src = once(src, "    pilot: hybrid_pilot::Pilot,", """    pilot: hybrid_pilot::Pilot,
    scroll_contact: touch_scroll::ScrollContact,""")
src = once(src, "    pilot: Default::default(),", """    pilot: Default::default(),
                scroll_contact: Default::default(),""")
src = once(src, "if self.hybrid_input(ctx, raw) { return; }",
           "if self.hybrid_input(ctx, raw) { self.scroll_contact = Default::default(); return; }")
src = once(src, "vc_menu_touch(ctx, raw);", "vc_menu_touch(ctx, raw, &mut self.scroll_contact);")
start = src.index("fn vc_menu_touch(")
end = src.index("\n}", start) + 2
src = src[:start] + """
mod touch_scroll;
fn vc_menu_touch(ctx: &egui::Context, raw: &mut egui::RawInput, contact: &mut touch_scroll::ScrollContact) {
    use craft::ui::runtime::overlay;
    use egui::Event;
    let key = egui::Id::unique("vc-android-home-rect").with(ctx.viewport_id());
    let home = ctx.data(|d| d.get_temp::<Option<egui::Rect>>(key).flatten());
    let popups = overlay::open_popups(ctx);
    let home = home.filter(|_| popups.is_empty() && !egui::Popup::is_any_open(ctx)
        && !craft::menu::bar::is_open(ctx) && !overlay::any_open(ctx, overlay::OpenFilter::AnyModal)
        && ctx.memory(|m| m.top_modal_layer().is_none()) && !ctx.text_edit_focused());
    if let Some(rect) = home {
        if ctx.input(|i| i.pointer.hover_pos().is_none())
            && !raw.events.iter().any(|e| matches!(e, Event::PointerMoved(_) | Event::PointerButton {..} | Event::Touch {..}))
            && raw.events.iter().any(|e| matches!(e, Event::MouseWheel { modifiers, .. } if !modifiers.any())) {
            raw.events.insert(0, Event::PointerMoved(rect.center()));
        }
    }
    contact.route(raw, |pos| home.is_some_and(|r| r.contains(pos))
        || popups.iter().any(|(_, _, rect)| rect.contains(pos)));
}
""" + src[end:]
shutil.copy(Path(__file__).with_name("touch_scroll.rs"), host)

# Winit reports the finger midpoint delta directly. Match one-finger Home
# scrolling and retain R2 popup direction, canvas gains and trackpad routing.
gain = Path("builder/tools/native_pan_origin_v0252.rs")
pan = once(gain.read_text(), "    if origin.is_none() {", """    if origin == Some(VcPanOrigin::Glass) && !modified && (popup || !canvas) {
        return (1.0, 1.0);
    }
    if origin.is_none() {""")
pan = once(pan, "        for origin in [glass, pad] {", """        assert_eq!(vc_pan_gain(glass, true, true, false), (1.0, 1.0));
        assert_eq!(vc_pan_gain(glass, true, false, false), (1.0, 1.0));
        for dy in [-32.0_f32, 32.0] {
            let (x, y) = vc_pan_gain(glass, false, false, false);
            assert_eq!(x, 1.0);
            assert_eq!(dy * y, dy, "Home must follow both fingers like a single drag");
        }
        assert_eq!(vc_pan_gain(glass, false, false, true), (1.0, 1.0));
        for origin in [pad] {""")
gain.write_text(pan)

# Consume predictive Back on either edge and legacy Back on older devices.
activity = host.parent / "java/com/artcraft/vectorcraft/VectorCraftActivity.java"
java = once(activity.read_text(), "moveTaskToBack(true);",
            'Log.i(TAG, "VECTORCRAFT_BACK_CONSUMED");')
java = java.replace("vcMoveTaskToBackground", "vcConsumeBack")
java = once(java, "VECTORCRAFT_EDGE_BACK_CONFIRMED", "VECTORCRAFT_EDGE_BACK_CONSUMED")
java = once(java, "OnBackInvokedDispatcher.PRIORITY_DEFAULT, vcBackCallback",
            "OnBackInvokedDispatcher.PRIORITY_OVERLAY, vcBackCallback")
assert "moveTaskToBack(" not in java and "vcConsumeBack();" in java
activity.write_text(java)

entry.write_text(src)
shutil.copy(root / "src/hybrid_shell.rs", host)
shutil.copy(Path(__file__).with_name("hybrid_pilot.rs"), host)
assets = workspace / "assets"
assets.mkdir(exist_ok=True)
shutil.copy("candidate/tools/artcraft_glass/glass-license.txt", assets)
canvas = workspace / "crates/ui-egui/src/canvas/tool_adapter.rs"
with canvas.open("a") as out:
    out.write("""
#[cfg(target_os = "android")]
impl VectorcraftApp {
    /// End the actual tool session, including momentary Hand and Rotate View.
    /// No fake pointer-up is sent to the drawing tool.
    pub fn cancel_hybrid_input(&mut self, ui: &egui::Ui) {
        if let Some(win) = crate::doc_windows::current(self) {
            let id = super::canvas_id(win);
            if ToolHost::in_gesture(ui.ctx(), id) {
                let view = self.view_info();
                let mut momentary = self.canvas.momentary.take();
                let mut tool = SessionTool::new(self, view, ui, id);
                let mut host = ToolHost::new();
                if let Some(nav) = momentary.as_mut() {
                    host = host.momentary(nav);
                }
                let _ = host.cancel(ui.ctx(), id, &mut tool, CancelReason::Dismissed);
            }
        }
        self.canvas.momentary = None;
        self.canvas.grab = None;
        self.canvas.last_drag = None;
    }
}
""")
print("Staged PR 216 input, modal, document and tool cancellation routes")
