"""Expose the upstream SVG icon renderer for the protected Android stylus wheel."""
from pathlib import Path
import sys, tomllib
src = Path(sys.argv[1])
assert tomllib.loads((src / "Cargo.toml").read_text())["workspace"]["package"]["version"] == "0.23.2"
path = src / "crates/ui-egui/src/lib.rs"
text = path.read_text()
helper = r'''
// PDFCRAFT_ANDROID_WHEEL_ICON_API: draw the approved tool icon names through
// the actual craft-ui SVG catalog, not replacement Unicode glyphs.
#[cfg(not(target_arch = "wasm32"))]
pub fn android_wheel_icon(ui: &egui::Ui, painter: &egui::Painter, rect: egui::Rect, name: &'static str, color: egui::Color32) {
    use craft::ui::primitives::{Draw, DrawEnv, IconSpec, PaintRecord};
    use craft::ui::style::{DataColor, Ink};
    let env = craft::ui::runtime::env::Env::of(ui);
    let record = std::cell::RefCell::new(PaintRecord::default());
    let draw = Draw::new(painter, &record, DrawEnv { tokens: &env.tokens, direction: env.direction, ink: Ink::OnPanel });
    let icon = IconSpec::svg(craft::behavior::IconId::new(name)).data_color(DataColor::new(color));
    draw.icon(rect, &icon);
}

// Restore the published gate semantics: keyboard focus on a non-text widget
// must not suppress a physical pen button. Keep actual modal/text/popup gates.
#[cfg(not(target_arch = "wasm32"))]
impl crate::PdfCraftApp {
    pub fn android_wheel_input_blocked(&self, ctx: &egui::Context) -> bool {
        self.active_ids().is_none() || crate::menus::gated(self)
            || crate::menus::text_editing(ctx) || egui::Popup::is_any_open(ctx)
    }
}
'''
if "PDFCRAFT_ANDROID_WHEEL_ICON_API" in text:
    assert helper in text, "partial wheel icon adapter"
else:
    assert "mod icons;" in text, "upstream icon module changed"
    path.write_text(text + helper)
