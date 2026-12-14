#!/usr/bin/env python3
"""Android-only stylus ink smoothing, historical points and hover overlay.

Applied ONLY to the pinned WordCraft source checkout inside disposable CI.
Desktop upstream and all published release tags remain untouched.
"""
from pathlib import Path


def one(source: str, before: str, after: str, name: str) -> str:
    n = source.count(before)
    if n != 1:
        raise RuntimeError(f"WordCraft stylus ink integration: {name}: found {n} anchors, need one")
    return source.replace(before, after, 1)



def _apply_craft_ui_stylus_ink(wordcraft_root: Path, curve_file: Path) -> None:
    """Port the Android stylus overlay to WordCraft's v0.20 craft CanvasTool API."""
    ink = wordcraft_root / "crates" / "ui-egui" / "src" / "ink.rs"
    source = ink.read_text(encoding="utf-8")
    curve = curve_file.read_text(encoding="utf-8")
    pressure_file = curve_file.with_name("stylus_pressure.rs.inc")
    pressure = pressure_file.read_text(encoding="utf-8")
    if "WC_ANDROID_CRAFT_UI_STYLUS_V1" in source:
        return
    if "impl CanvasTool for InkCanvasTool" not in source:
        raise RuntimeError("WordCraft v0.20 stylus port: expected craft CanvasTool API")
    if "WC_STYLUS_CURVE_SMOOTHING_V1" not in curve or "WC_ANDROID_PRESSURE_STROKES_V1" not in pressure:
        raise RuntimeError("WordCraft stylus helper module marker missing")

    source = one(
        source,
        "use craft::behavior::{CancelReason, Cursor, CursorIcon, IconId, Metrics, Sense};",
        "use craft::behavior::{CancelReason, Cursor, CursorIcon, IconId, Metrics, PointerKind, Sense};",
        "craft pointer-kind import",
    )
    source = one(
        source,
        "use crate::WordApp;\n",
        'use crate::WordApp;\n// WC_ANDROID_CRAFT_UI_STYLUS_V1\n#[cfg(target_os = "android")]\ninclude!("wordcraft-stylus-smoothing.rs.inc");\n'
        '#[cfg(target_os = "android")]\ninclude!("wordcraft-stylus-pressure.rs.inc");\n',
        "Android-only smoothing and pressure helpers",
    )
    source = one(
        source,
        """pub struct InkDrag {
    page: usize,
    tool: InkTool,
    pts: Vec<[f32; 2]>,
}""",
        """pub struct InkDrag {
    page: usize,
    tool: InkTool,
    pts: Vec<[f32; 2]>,
    #[cfg(target_os = "android")]
    pressure: Vec<f32>,
    #[cfg(target_os = "android")]
    pressure_on: bool,
}""",
        "pressure storage on the active stroke",
    )
    source = one(
        source,
        "DrawMode::Pen(tool) => self.app.canvas.ink = Some(InkDrag { page, tool, pts: vec![at] }),",
        """DrawMode::Pen(tool) => self.app.canvas.ink = Some(InkDrag {
                page, tool, pts: vec![at],
                #[cfg(target_os = "android")]
                pressure: vec![pointer.sample.pressure],
                #[cfg(target_os = "android")]
                pressure_on: pointer.kind == PointerKind::Pen && pointer.sample.pressure > 0.0,
            }),""",
        "capture the real pen contact sample",
    )
    source = one(
        source,
        """                if far && d.pts.len() < MAX_POINTS {
                    d.pts.push(at);
                }""",
        """                if far && d.pts.len() < MAX_POINTS {
                    d.pts.push(at);
                    #[cfg(target_os = "android")]
                    d.pressure.push(pointer.sample.pressure);
                }""",
        "keep pressure aligned with every accepted canvas point",
    )
    source = one(
        source,
        """        if let Some(d) = self.app.canvas.ink.take() {
            let _ = self.app.run("draw.stroke", json!({"page": d.page, "points": d.pts, "tool": d.tool.name()}));
        }""",
        """        if let Some(d) = self.app.canvas.ink.take() {
            #[cfg(target_os = "android")]
            let points = wc_smooth_stroke(&d.pts, MAX_POINTS);
            #[cfg(not(target_os = "android"))]
            let points = d.pts;
            #[cfg(target_os = "android")]
            let pressure = wc_smooth_pressures(&d.pressure, MAX_POINTS);
            #[cfg(target_os = "android")]
            let dynamic = d.pressure_on && pressure.len() == points.len()
                && pressure.iter().any(|p| *p > 0.0);
            #[cfg(not(target_os = "android"))]
            let dynamic = false;
            #[cfg(target_os = "android")]
            if dynamic {
                let base = self.app.session.view.draw.settings(d.tool).width;
                let parts = wc_pressure_segments(&points, &pressure, base, 12);
                if parts.is_empty() {
                    let _ = self.app.run("draw.stroke", json!({
                        "page": d.page, "points": points, "tool": d.tool.name()
                    }));
                } else {
                    let auto_shape = self.app.session.view.draw.ink_to_shape;
                    self.app.session.view.draw.ink_to_shape = false;
                    for (index, (path, width)) in parts.into_iter().enumerate() {
                        if index > 0 { self.app.session.join_next_undo(); }
                        if let Err(error) = self.app.run("draw.stroke", json!({
                            "page": d.page, "points": path, "tool": d.tool.name(), "width": width
                        })) {
                            log::warn!("WordCraft pressure segment rejected: {error}");
                            break;
                        }
                    }
                    self.app.session.view.draw.ink_to_shape = auto_shape;
                }
            } else {
                let _ = self.app.run("draw.stroke", json!({
                    "page": d.page, "points": points, "tool": d.tool.name()
                }));
            }
        }""",
        "commit smoothed pressure strokes as standard undoable freeforms",
    )
    source = one(
        source,
        """    fn paint(&self, draw: &Draw<'_>, _cx: &ToolContext<'_>) {
        let Some(d) = &self.app.canvas.ink else { return };""",
        """    fn paint(&self, draw: &Draw<'_>, cx: &ToolContext<'_>) {
        // WC_ANDROID_STYLUS_HOVER_CURSOR_V1: craft's pointer frame keeps a
        // non-contact pen sample separate from finger and mouse navigation.
        #[cfg(target_os = "android")]
        if let Some(pointer) = cx.pointer.filter(|p| p.kind == PointerKind::Pen)
            && self.app.canvas.ink.is_none()
            && self.body.pages.iter().any(|page| page.rect.contains(pointer.pos))
        {
            let radius = match self.app.session.view.draw.mode {
                DrawMode::Pen(tool) => (self.app.session.view.draw.settings(tool).width * 0.5).clamp(4.0, 18.0),
                DrawMode::Eraser => 10.0,
                _ => 0.0,
            };
            if radius > 0.0 {
                draw.stroke(&PaintShape::Circle(pointer.pos, radius),
                    DataStrokeWidth::Data(DataWidth::points(1.5)),
                    StrokeColor::Data(DataColor::new(Color32::from_rgb(37, 118, 222))));
            }
        }
        let Some(d) = &self.app.canvas.ink else { return };""",
        "draw a non-contact pen hover cursor in the canvas tool",
    )
    source = one(
        source,
        """        let pts: Vec<Pos2> = d.pts.iter().map(|p| screen_of(pg, *p)).collect();
        if let [only] = pts.as_slice() {
            draw.data_fill(&PaintShape::Circle(*only, width / 2.0), DataColor::new(color));
        } else {
            draw.stroke(&PaintShape::Path(pts), DataStrokeWidth::Data(DataWidth::points(width)), StrokeColor::Data(DataColor::new(color)));
        }""",
        """        #[cfg(target_os = "android")]
        let preview = wc_smooth_stroke(&d.pts, MAX_POINTS);
        #[cfg(not(target_os = "android"))]
        let preview = d.pts.clone();
        let pts: Vec<Pos2> = preview.iter().map(|p| screen_of(pg, *p)).collect();
        #[cfg(target_os = "android")]
        let sample_pressures = wc_smooth_pressures(&d.pressure, MAX_POINTS);
        #[cfg(target_os = "android")]
        if d.pressure_on && sample_pressures.len() == pts.len()
            && sample_pressures.iter().any(|p| *p > 0.0)
        {
            for (path, variable_width) in wc_pressure_segments(&preview, &sample_pressures,
                set.width, 12)
            {
                let screen: Vec<Pos2> = path.iter().map(|p| screen_of(pg, *p)).collect();
                let screen_width = (variable_width * pg.scale as f32).max(1.0);
                draw.stroke(&PaintShape::Path(screen), DataStrokeWidth::Data(DataWidth::points(screen_width)),
                    StrokeColor::Data(DataColor::new(color)));
            }
            return;
        }
        if let [only] = pts.as_slice() {
            draw.data_fill(&PaintShape::Circle(*only, width / 2.0), DataColor::new(color));
        } else {
            draw.stroke(&PaintShape::Path(pts), DataStrokeWidth::Data(DataWidth::points(width)), StrokeColor::Data(DataColor::new(color)));
        }""",
        "smooth preview and pressure-aware stroke rendering",
    )
    source = one(
        source,
        """    fn cancel(&mut self, _reason: CancelReason, _cx: &mut ToolContext<'_>) {
        self.clear_gesture();
    }""",
        """    fn cancel(&mut self, _reason: CancelReason, _cx: &mut ToolContext<'_>) {
        // WC_ANDROID_NO_INK_DURING_TWO_FINGER_V1: craft CanvasToolHost
        // cancels a captured tool gesture when multi-touch navigation takes over.
        self.clear_gesture();
    }""",
        "cancel active ink on framework multi-touch gesture takeover",
    )
    (ink.parent / "wordcraft-stylus-smoothing.rs.inc").write_text(curve, encoding="utf-8")
    (ink.parent / "wordcraft-stylus-pressure.rs.inc").write_text(pressure, encoding="utf-8")
    ink.write_text(source, encoding="utf-8")
    print("PASS: craft CanvasTool Android pen pressure, smooth stroke, hover cursor and gesture cancellation")


def apply_stylus_ink(wordcraft_root: Path, curve_file: Path) -> None:
    ink = wordcraft_root / "crates" / "ui-egui" / "src" / "ink.rs"
    source = ink.read_text(encoding="utf-8")
    if "impl CanvasTool for InkCanvasTool" in source:
        _apply_craft_ui_stylus_ink(wordcraft_root, curve_file)
        return
    assert "WC_STYLUS_CURVE_SMOOTHING_V1" in curve_file.read_text(encoding="utf-8")
    source = one(
        source,
        "use crate::WordApp;\n",
        'use crate::WordApp;\n#[cfg(target_os = "android")]\ninclude!("wordcraft-stylus-smoothing.rs.inc");\n',
        "source module include",
    )
    old_pen = """            if starts && let Some((page, x, y)) = at.and_then(|p| page_at(rects, layout, scale, p)) {
                app.canvas.ink = Some(InkDrag { page, tool, pts: vec![[x, y]] });
            } else if down
                && let Some(p) = at
                && let Some(d) = app.canvas.ink.as_mut()
                && let Some((x, y)) = on_page(rects, layout, scale, d.page, p)
            {
                let far = d.pts.last().is_none_or(|[lx, ly]| ((x - lx).powi(2) + (y - ly).powi(2)).sqrt() * scale >= MIN_STEP_PX);
                if far && d.pts.len() < MAX_POINTS {
                    d.pts.push([x, y]);
                }
            }
            if released && let Some(d) = app.canvas.ink.take() {
                let _ = app.run("draw.stroke", json!({"page": d.page, "points": d.pts, "tool": d.tool.name()}));
            }"""
    new_pen = """            #[cfg(target_os = "android")]
            let batch = ui.ctx().data_mut(|data| data.remove_temp::<Vec<[f32; 2]>>(
                egui::Id::new("wc_stylus.path_samples")
            )).unwrap_or_default();
            #[cfg(not(target_os = "android"))]
            let batch: Vec<[f32; 2]> = Vec::new();
            let had_batch = !batch.is_empty();
            if starts {
                // Seed from the actual earliest stylus sample if available,
                // rather than the last pointer position in the frame.
                let first = batch.first().and_then(|[x, y]|
                    page_at(rects, layout, scale, pos2(*x, *y))
                ).or_else(|| at.and_then(|p| page_at(rects, layout, scale, p)));
                if let Some((page, x, y)) = first {
                    app.canvas.ink = Some(InkDrag { page, tool, pts: vec![[x, y]] });
                }
            }
            if (down || released) && let Some(d) = app.canvas.ink.as_mut() {
                for [sx, sy] in batch {
                    if let Some((x, y)) = on_page(rects, layout, scale, d.page, pos2(sx, sy)) {
                        let far = d.pts.last().is_none_or(|[lx, ly]|
                            ((x - lx).powi(2) + (y - ly).powi(2)).sqrt() * scale >= MIN_STEP_PX
                        );
                        if far && d.pts.len() < MAX_POINTS { d.pts.push([x, y]); }
                    }
                }
            }
            // Retain original mouse/finger drawing behavior and single-sample
            // devices when native history is absent.
            if !had_batch && down
                && let Some(p) = at
                && let Some(d) = app.canvas.ink.as_mut()
                && let Some((x, y)) = on_page(rects, layout, scale, d.page, p)
            {
                let far = d.pts.last().is_none_or(|[lx, ly]| ((x - lx).powi(2) + (y - ly).powi(2)).sqrt() * scale >= MIN_STEP_PX);
                if far && d.pts.len() < MAX_POINTS { d.pts.push([x, y]); }
            }
            if released && let Some(d) = app.canvas.ink.take() {
                #[cfg(target_os = "android")]
                let points = wc_smooth_stroke(&d.pts, MAX_POINTS);
                #[cfg(not(target_os = "android"))]
                let points = d.pts;
                let _ = app.run("draw.stroke", json!({"page": d.page, "points": points, "tool": d.tool.name()}));
            }"""
    source = one(source, old_pen, new_pen, "bounded historical pen trajectory")
    source = one(
        source,
        "    let pts: Vec<Pos2> = d.pts.iter().map(|p| map(*p)).collect();",
        """    #[cfg(target_os = "android")]
    let preview = wc_smooth_stroke(&d.pts, MAX_POINTS);
    #[cfg(not(target_os = "android"))]
    let preview = d.pts.clone();
    let pts: Vec<Pos2> = preview.iter().map(|p| map(*p)).collect();""",
        "live preview and document trajectory match",
    )
    source = one(
        source,
        "    paint_lasso(app, painter, rects, layout, scale);\n",
        """    paint_lasso(app, painter, rects, layout, scale);
    // WC_ANDROID_STYLUS_HOVER_CURSOR_V1: render a noncontact cursor only
    // over a document page, never on the ribbon or popup menus. Hover creates
    // no ink, does not steal pointer focus, and survives a stationary pen.
    #[cfg(target_os = "android")]
    if let Some([hx, hy]) = painter.ctx().data(|data| data.get_temp::<[f32; 2]>(
        egui::Id::new("wc_stylus.hover_pos")
    )) {
        let at = pos2(hx, hy);
        if rects.iter().any(|rect| rect.contains(at)) {
            let radius = match app.session.view.draw.mode {
                DrawMode::Pen(tool) => (app.session.view.draw.settings(tool).width * scale / 2.0).clamp(4.0, 18.0),
                DrawMode::Eraser => 10.0,
                _ => 0.0,
            };
            if radius > 0.0 {
                painter.circle_stroke(at, radius, Stroke::new(1.5, Color32::from_rgb(37, 118, 222)));
            }
        }
    }
""",
        "canvas-only non-contact pen hover cursor",
    )
    source = one(
        source,
        "const MIN_STEP_PX: f32 = 1.5;",
        """#[cfg(target_os = "android")]
const MIN_STEP_PX: f32 = 0.8;
#[cfg(not(target_os = "android"))]
const MIN_STEP_PX: f32 = 1.5;""",
        "higher resolution Android pen sampling only",
    )
    (ink.parent / "wordcraft-stylus-smoothing.rs.inc").write_text(
        curve_file.read_text(encoding="utf-8"), encoding="utf-8"
    )
    ink.write_text(source, encoding="utf-8")
    print("PASS: isolated Android stylus high-rate samples, smooth preview/save, non-contact hover cursor")


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 3:
        raise SystemExit("usage: patch_stylus_ink.py <upstream-wordcraft> <stylus_curve.rs.inc>")
    apply_stylus_ink(Path(sys.argv[1]), Path(sys.argv[2]))
