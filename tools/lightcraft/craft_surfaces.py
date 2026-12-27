"""Connect the pinned Craft overlay host to the same renderer as native egui popups."""
from pathlib import Path
import subprocess
import tomllib
import sys

PIN = "ef61dfcc77558e2c2caea9664c19b35c31a54456"
PACKAGES = {"craft": "craft", "craft-automation": "automation", "craft-control": "control", "craft-update": "update"}

def stage_manifest(text):
    # Move the updater and dialog packages from this commit together to retain type identity.
    for name, folder in PACKAGES.items():
        original = f'{name} = {{ git = "https://github.com/storytold/craft-libs", rev = "{PIN}"'
        if name == "craft-update":
            original = original.replace(', rev =', ', version = "=0.1.0", rev =')
        if text.count(original) != 1:
            raise ValueError(f"LightCraft dependency drift: {name}")
        text = text.replace(original, f'{name} = {{ path = "../lc-craft/crates/{folder}"')
    tomllib.loads(text)
    return text

def stage_surface(text):
    anchor = "        let mut shapes = Surface::shapes(&surface_style(tokens, kind), None, rect, Corners::All, direction, self.painter.pixels_per_point());"
    if text.count(anchor) != 1:
        raise ValueError("Craft overlay surface drift")
    return text.replace(anchor, """        let mut style = surface_style(tokens, kind);
        let glass = matches!(kind, SurfaceKind::Popup | SurfaceKind::Dialog | SurfaceKind::Floating | SurfaceKind::ToolPalette)
            && rect.is_positive() && rect.is_finite()
            && self.painter.ctx().data(|d| d.get_temp::<bool>(egui::Id::new("gc.glass.gpu.capable")).unwrap_or(false));
        let dark = self.painter.ctx().global_style().visuals.dark_mode;
        let radius = if matches!(kind, SurfaceKind::Popup) {12u8} else {22u8};
        if glass {
            // Preserve Craft's text palette, focus state, hit regions, and menu routing.
            style.radius = CornerRadius::same(radius);
            style.fill = Color32::from_white_alpha(8);
            style.edge = SurfaceEdge::Border(egui::Stroke::NONE);
            style.shadow = None;
        }
        let mut shapes = Surface::shapes(&style, None, rect, Corners::All, direction, self.painter.pixels_per_point());
        if glass {
            shapes.insert(0, Shape::Callback(egui::epaint::PaintCallback {
                rect,
                callback: std::sync::Arc::new(("gc.optical.glass.v3", radius as f32, dark, true)),
            }));
        }""")

if __name__ == "__main__":
    root = Path(sys.argv[1])/"source"
    sdk = root/"lc-craft"
    if subprocess.check_output(["git", "-C", str(sdk), "rev-parse", "HEAD"], text=True).strip() != PIN:
        raise ValueError("Unexpected Craft checkout")
    manifest = root/"lightcraft/Cargo.toml"
    surface = sdk/"crates/ui-contract/src/primitives/surface.rs"
    for name, folder in PACKAGES.items():
        assert tomllib.loads((sdk/"crates"/folder/"Cargo.toml").read_text())["package"]["name"] == name
    manifest.write_text(stage_manifest(manifest.read_text()))
    surface.write_text(stage_surface(surface.read_text()))
    print("PASS: staged Craft menus, floating panels and dialogs")
