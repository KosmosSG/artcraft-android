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
