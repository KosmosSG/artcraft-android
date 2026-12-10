#!/usr/bin/env python3
"""Experimental Android.11 source overlay, applied AFTER the Android.10 installer.

This is a touchscreen pan prototype, not a measured latency fix or a glass
renderer. Only run against the pinned, fully staged disposable source.
"""
from pathlib import Path
import argparse

def once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError("Pilot anchor changed: " + old[:100])
    return s.replace(old, new, 1)

def stage(root):
    show_path = root / "crates/ui-egui/src/grid/show.rs"
    dialog_path = root / "crates/ui-egui/src/dialogs/show.rs"
    show = show_path.read_text()
    dialog = dialog_path.read_text()
    assert "GC_TWO_FINGER_ONLY_PAN_V1" in show
    assert "GRIDCRAFT_ANDROID_TRACKPAD_DRAG_NO_SCROLL_V1" in show
    assert "GC_ANDROID_CADCRAFT_SAVE_AS_STYLE_V2" in dialog
    assert "GC_ANDROID_EARLY_MULTITOUCH_V1" not in show
    start = show.index("    // GRIDCRAFT_ANDROID_TOUCH_SELECT_V1:")
    end = show.index("    update_zoom_glide(app, ui, place, sh.zoom, now);", start)
    old = show[start:end]
    assert "app.grid.touch_pan = multi_touch;" in old
    assert "resp.drag_delta()" in old
    show = show[:start] + show[end:]
    anchor = "    // Scrolling.\n"
    show = once(show, anchor, """    // GC_ANDROID_EARLY_MULTITOUCH_V1: claim an actual two-finger gesture
    // at its first eligible frame rather than waiting for a pointer drag.
    // Keep ownership until all touches are lifted; don't turn a release
    // or a remaining finger into a cell click/drag.
    let gc_multi = ui.input(|i| i.multi_touch());
    let gc_canvas_input = app.dialog.is_none()
        && app.editor.is_none()
        && !crate::text_box::contains_pointer(app, ui.ctx());
    if let Some(m) = gc_multi {
        if gc_canvas_input && m.num_touches == 2 && rect.contains(m.start_pos)
            && resp.contains_pointer()
            && matches!(&app.grid.drag, Drag::None | Drag::Select)
        {
            if !app.grid.touch_pan {
                app.grid.drag = Drag::None;
                app.grid.drag_select = false;
                app.grid.touch_pan = true;
            }
        }
    }
    if app.grid.touch_pan && gc_canvas_input {
        if let Some(m) = gc_multi.filter(|m| m.num_touches == 2) {
            let z = if paper { make_geo(app, view.scroll).z } else { sh.zoom as f32 / 100.0 * DISPLAY_SCALE };
            let mut delta = m.translation_delta;
            if sh.right_to_left { delta.x = -delta.x; }
            if delta.x.is_finite() && delta.y.is_finite() && z.is_finite() && z > 0.0 {
                view.scroll -= delta / z;
            }
        }
    }
    // Scrolling.
""")
    show = once(show, "        } else if scroll_delta != egui::Vec2::ZERO {",
        "        } else if scroll_delta != egui::Vec2::ZERO && !app.grid.touch_pan {")
    old = """    if app.grid.touch_pan && !resp.dragged() && !resp.drag_stopped() {
        app.grid.touch_pan = false;
    }
    if app.grid.touch_pan {
        // Skip the frames of a touch pan, its release included.
        if !resp.dragged() {
            app.grid.touch_pan = false;
        }
    } else {"""
    show = once(show, old, """    if app.grid.touch_pan {
        // Preserve ownership through the final finger release.
        if !ui.input(|i| i.any_touches()) {
            app.grid.touch_pan = false;
        }
    } else {""")
    dialog = once(dialog, '    if name.is_none() {\n        ui.label(egui::RichText::new("Enter a valid file name.").small().color(t.danger));\n    }',
        '''    // GC_ANDROID_SAVE_FILENAME_PREVIEW_V1: use the exact SAF filename.
    if let Some(preview) = name.as_ref() {
        ui.label(egui::RichText::new(preview.as_str()).small().color(t.text));
    } else {
        ui.label(egui::RichText::new("Enter a valid file name.").small().color(t.danger));
    }''')
    show_path.write_text(show)
    dialog_path.write_text(dialog)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staged_gridcraft", type=Path)
    stage(parser.parse_args().staged_gridcraft)
