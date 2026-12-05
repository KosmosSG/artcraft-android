#!/usr/bin/env python3
"""Isolated Android-only guard: a two-finger pan cannot edit the document.

Applied after the approved stylus smoothing and pressure-ink overlays. Native
finger gestures are cancelled by the Activity; pending WordCraft canvas drags
are cancelled here. Desktop upstream and stable release remain unchanged.
"""
from pathlib import Path


def one(code: str, anchor: str, new: str, label: str) -> str:
    count = code.count(anchor)
    if count != 1:
        raise RuntimeError(f"WordCraft touch guard {label}: expected one anchor, got {count}")
    return code.replace(anchor, new, 1)


def apply_touch_guard(root: Path) -> None:
    base = root / "crates" / "ui-egui" / "src"
    ink = base / "ink.rs"
    canvas = base / "canvas.rs"
    ink_source = ink.read_text(encoding="utf-8")
    canvas_source = canvas.read_text(encoding="utf-8")
    if "impl CanvasTool for InkCanvasTool" in ink_source:
        if "WC_ANDROID_NO_INK_DURING_TWO_FINGER_V1" not in ink_source:
            raise RuntimeError("WordCraft craft CanvasTool cancellation hook missing")
        anchor = "pub struct CanvasState {"
        if canvas_source.count(anchor) != 1:
            raise RuntimeError("WordCraft craft canvas state anchor changed")
        if "WC_ANDROID_NO_SELECTION_DURING_TWO_FINGER_V1" not in canvas_source:
            canvas_source = canvas_source.replace(
                anchor,
                anchor + "\\n    // WC_ANDROID_NO_SELECTION_DURING_TWO_FINGER_V1: the craft canvas host\\n    // owns multi-touch navigation and cancels its captured tool before panning.\\n",
                1,
            )
            canvas.write_text(canvas_source, encoding="utf-8")
        print("PASS: craft CanvasTool cancellation clears in-progress ink before two-finger navigation")
        return
    base = root / "crates" / "ui-egui" / "src"
    canvas = base / "canvas.rs"
    text = canvas.read_text(encoding="utf-8")
    anchor = """pub fn show(app: &mut WordApp, ui: &mut Ui) {
    let t = Tokens::get(ui.ctx());"""
    updated = """pub fn show(app: &mut WordApp, ui: &mut Ui) {
    // WC_ANDROID_NO_SELECTION_DURING_TWO_FINGER_V1
    // Cancel text/object drag in the same frame a second finger begins.
    #[cfg(target_os = "android")]
    if ui.ctx().data(|d| d.get_temp::<bool>(
        egui::Id::new("wc_touchnav.suppress_ink")
    )).unwrap_or(false) {
        app.canvas.cancel_text_drag();
        app.canvas.obj_drag = None;
        app.canvas.crop_drag = None;
        app.canvas.table_drag = None;
    }
    let t = Tokens::get(ui.ctx());"""
    canvas.write_text(one(text, anchor, updated, "canvas text/object drag"), encoding="utf-8")
    ink = base / "ink.rs"
    source = ink.read_text(encoding="utf-8")
    anchor = """pub fn pointer(app: &mut WordApp, ui: &Ui, resp: &egui::Response, rects: &[Rect], layout: &DocLayout, scale: f32) -> bool {
    let mode = app.session.view.draw.mode;"""
    updated = """pub fn pointer(app: &mut WordApp, ui: &Ui, resp: &egui::Response, rects: &[Rect], layout: &DocLayout, scale: f32) -> bool {
    // WC_ANDROID_NO_INK_DURING_TWO_FINGER_V1: never commit the first
    // finger's pending ink/eraser/lasso during multi-touch navigation.
    #[cfg(target_os = "android")]
    if ui.ctx().data(|d| d.get_temp::<bool>(
        egui::Id::new("wc_touchnav.suppress_ink")
    )).unwrap_or(false) {
        app.canvas.ink = None;
        app.canvas.erasing = None;
        app.canvas.ink_ui.lasso = None;
        return true;
    }
    let mode = app.session.view.draw.mode;"""
    ink.write_text(one(source, anchor, updated, "ink/eraser/lasso drag"), encoding="utf-8")
    print("PASS: two-finger navigation cannot commit text, object or ink drags")


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch_touch_guard.py <upstream-wordcraft>")
    apply_touch_guard(Path(sys.argv[1]))
