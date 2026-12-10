#!/usr/bin/env python3
"""Candidate-only appearance and point-wheel latency overlay after the pilot.
Glass is alpha-composited styling, NOT backdrop blur or optical refraction.
"""
from pathlib import Path
import argparse
import runpy

def once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError("Android.11 anchor drift: " + old[:100])
    return s.replace(old, new, 1)

GLASS = r'''
// GC_ANDROID_GLASS_STYLE_V1: lightweight alpha-composited dialog surfaces.
// No framebuffer readback, continuous animation, or pretend backdrop blur.
fn gc_glass_preference() -> &'static std::sync::Mutex<u8> {
    static MODE: std::sync::OnceLock<std::sync::Mutex<u8>> = std::sync::OnceLock::new();
    MODE.get_or_init(|| {
        let stored = gc_glass_path().and_then(|p| std::fs::read_to_string(p).ok())
            .and_then(|v| v.trim().parse::<u8>().ok()).filter(|v| *v <= 2);
        std::sync::Mutex::new(stored.unwrap_or(2))
    })
}
fn gc_glass_path() -> Option<std::path::PathBuf> {
    std::env::var_os("HOME").map(|p| std::path::PathBuf::from(p).join(".gridcraft-android-glass-mode"))
}
pub(crate) fn gc_glass_mode() -> u8 {
    *gc_glass_preference().lock().unwrap_or_else(|e| e.into_inner())
}
pub(crate) fn gc_set_glass_mode(mode: u8) -> bool {
    if mode > 2 { return false; }
    let Some(path) = gc_glass_path() else { return false; };
    let tmp = path.with_extension("tmp");
    if std::fs::write(&tmp, mode.to_string()).is_err() { return false; }
    if std::fs::rename(&tmp, &path).is_err() { let _ = std::fs::remove_file(tmp); return false; }
    *gc_glass_preference().lock().unwrap_or_else(|e| e.into_inner()) = mode;
    true
}
pub(crate) fn gc_glass_frame(ctx: &egui::Context, frame: egui::Frame) -> egui::Frame {
    let mode = gc_glass_mode();
    if mode == 0 { return frame; }
    let dark = ctx.theme() == egui::Theme::Dark;
    let (fill, rim) = match (dark, mode) {
        (true, 1) => (egui::Color32::from_rgba_unmultiplied(36, 40, 38, 246), egui::Color32::from_rgb(92, 109, 96)),
        (true, _) => (egui::Color32::from_rgba_unmultiplied(32, 48, 39, 232), egui::Color32::from_rgb(134, 171, 143)),
        (false, 1) => (egui::Color32::from_rgba_unmultiplied(250, 252, 250, 248), egui::Color32::from_rgb(190, 205, 193)),
        (false, _) => (egui::Color32::from_rgba_unmultiplied(242, 252, 244, 235), egui::Color32::from_rgb(148, 190, 157)),
    };
    frame.fill(fill).stroke(egui::Stroke::new(if mode == 2 { 1.5 } else { 1.0 }, rim))
        .corner_radius(egui::CornerRadius::same(if mode == 2 { 16 } else { 12 }))
}
'''

MENU = r'''                    // GC_ANDROID_GLASS_PREFERENCE_V1: durable per-app appearance.
                    ui.menu_button("Glass effect", |ui| {
                        let mode = crate::gc_glass_mode();
                        for (value, title) in [(0, "Standard"), (1, "Frosted style"), (2, "Liquid Glass style")] {
                            if ui.selectable_label(mode == value, title).clicked() {
                                if crate::gc_set_glass_mode(value) { ui.ctx().request_repaint(); }
                                else { ui.ctx().data_mut(|d| d.insert_temp(egui::Id::new("gc.glass.error"), true)); }
                            }
                        }
                        if ui.ctx().data(|d| d.get_temp::<bool>(egui::Id::new("gc.glass.error"))).unwrap_or(false) {
                            ui.small("Unable to save appearance preference.");
                        }
                        ui.small("Translucent style; optical blur is not enabled in this pilot.");
                    });
'''

WHEEL = r'''        // GC_ANDROID_POINT_WHEEL_LOW_LATENCY_V1: the Android bridge emits smooth
        // large scroll amounts as Point deltas, with Move but no Start phase.
        // Give unmodified point events a start phase so egui does not low-pass
        // them a second time. Preserve line/page wheel and Ctrl/Shift semantics.
        let mut gc_events = Vec::with_capacity(raw.events.len());
        let mut gc_started = false;
        for event in std::mem::take(&mut raw.events) {
            if let egui::Event::MouseWheel { unit: egui::MouseWheelUnit::Point,
                phase: egui::TouchPhase::Move, source, modifiers, .. } = &event {
                if !modifiers.any() && !gc_started {
                    gc_events.push(egui::Event::MouseWheel {
                        unit: egui::MouseWheelUnit::Point, delta: egui::Vec2::ZERO,
                        phase: egui::TouchPhase::Start, source: *source, modifiers: *modifiers,
                    });
                    gc_started = true;
                }
            }
            gc_events.push(event);
        }
        raw.events = gc_events;
'''

def stage(builder):
    root = builder / "source/gridcraft"
    runpy.run_path(str(Path(__file__).with_name("port_v0200_glass_gesture_pilot.py")))["stage"](root)
    ui = root / "crates/ui-egui/src"
    lib = ui / "lib.rs"
    lib.write_text(lib.read_text() + "\n" + GLASS)
    title = ui / "ribbon/title_bar.rs"
    title.write_text(once(title.read_text(), '                    // Touch drag selection defaults off; two-finger scrolling is untouched.', MENU + '                    // Touch drag selection defaults off; two-finger scrolling is untouched.'))
    dialog = ui / "dialogs/show.rs"
    s = dialog.read_text()
    s = once(s, '    let mut open = true;\n    let modal = egui::Modal::new', '    let frame = crate::gc_glass_frame(ctx, frame);\n    let mut open = true;\n    let modal = egui::Modal::new')
    s = once(s, '    let window = super::sort_dialog::window(window, &d.name, ctx, app.ui.language);', '''    let window = if crate::gc_glass_mode() == 0 { window } else {
        window.frame(crate::gc_glass_frame(ctx, egui::Frame::window(&ctx.style_of(ctx.theme()))))
    };
    let window = super::sort_dialog::window(window, &d.name, ctx, app.ui.language);''')
    dialog.write_text(s)
    inp = ui / "app/input.rs"
    inp.write_text(once(inp.read_text(), '        ctx.options_mut(|o| o.zoom_with_keyboard = false);', '        ctx.options_mut(|o| o.zoom_with_keyboard = false);\n' + WHEEL))
    # Candidate identity only; the original production package and certificate stay untouched.
    generator = builder / "lib/android_project.py"
    g = generator.read_text().replace("com.artcraft.gridcraft.saveas10.candidate", "com.artcraft.gridcraft.glass11.candidate").replace("0.20.0-android.10-test", "0.20.0-android.11-test").replace("16782345", "16782346")
    assert "com.artcraft.gridcraft.glass11.candidate" in g and "0.20.0-android.11-test" in g
    compile(g, str(generator), "exec")
    generator.write_text(g)
    print("Android.11 candidate appearance and point-wheel sources staged; device measurements pending")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("builder", type=Path)
    stage(parser.parse_args().builder)
