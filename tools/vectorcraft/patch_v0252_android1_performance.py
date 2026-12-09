"""Port Android.16 selection budget and Android.14 worker-buffer reuse.

v0.25.3 upstream SelectionMarks already caches by document revision and
view preferences; retain its own cache rather than importing a second one.
The Android budget applies only to on-screen selection marks.
"""
from pathlib import Path
import argparse
import json

CHANGES = json.loads(r'''[
  [
    "source/vectorcraft/crates/ui-egui/src/canvas/outline.rs",
    "pub(super) const OVERLAY_MAX_ANCHORS: usize = 100_000;",
    "// Android.16 approved selection overlay budget; the new upstream already\n// retains SelectionMarks and moves them without rebuilding on every pan.\n#[cfg(target_os = \"android\")]\npub(super) const OVERLAY_MAX_ANCHORS: usize = 2_048;\n#[cfg(not(target_os = \"android\"))]\npub(super) const OVERLAY_MAX_ANCHORS: usize = 100_000;"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/canvas/selection.rs",
    "    let (sel, symbols, hides) = (&st.selection, st.doc.symbol_boxes(), ViewHides::of(app));\n    let color_of = |id: NodeId| c32(st.doc.layer_color(id));\n    if too_big(app, st) {",
    "    let (sel, hides) = (&st.selection, ViewHides::of(app));\n    let color_of = |id: NodeId| c32(st.doc.layer_color(id));\n    let big = too_big(app, st);\n    // Only assemble symbol boxes when an outline or key-object bounds needs them.\n    let symbols = (!big || sel.key.is_some()).then(|| st.doc.symbol_boxes());\n    if big {"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/canvas/selection.rs",
    "for path in [node_outline(node, &symbols, hides), linked_crosses(node, hides)]",
    "for path in [node_outline(node, symbols.as_ref().expect(\"small selection symbol boxes\"), hides), linked_crosses(node, hides)]"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/canvas/selection.rs",
    "        let path = if too_many_anchors([node], hides) {\n            node.geometric_bounds_with(&symbols).map(bounds_path)\n        } else {\n            Some(node_outline(node, &symbols, hides))\n        };",
    "        let symbols = symbols.as_ref().expect(\"key-object symbol boxes\");\n        let path = if (cfg!(target_os = \"android\") && big) || too_many_anchors([node], hides) {\n            node.geometric_bounds_with(symbols).map(bounds_path)\n        } else {\n            Some(node_outline(node, symbols, hides))\n        };"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/canvas/selection.rs",
    "    let marks = match app.canvas.selection_marks.take() {",
    "    #[cfg(target_os = \"android\")]\n    let vc_selection_started = std::time::Instant::now();\n    let marks = match app.canvas.selection_marks.take() {"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/canvas/selection.rs",
    "    app.canvas.selection_marks = Some(marks);\n}",
    "    app.canvas.selection_marks = Some(marks);\n    #[cfg(target_os = \"android\")]\n    if vc_selection_started.elapsed() >= std::time::Duration::from_millis(24) {\n        log::warn!(\"VC_PERF_SELECTION_OVERLAY elapsed_ms={} (no document content)\", vc_selection_started.elapsed().as_millis());\n    }\n}"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/canvas/raster.rs",
    "/// The frame of `job` from `pixels`,",
    "// VC_ANDROID14_INPLACE_PAN: keep the worker cache in aligned RGBA words,\n// matching v0.25.3 render_words and egui's owned image handoff. No byte-vector\n// allocation may be reinterpreted as an owned word-vector (alignment differs).\n// Copy overlapping rows in the safe order, then zero the newly exposed strips.\n// Invalid dimensions return None, so the caller uses the existing full render.\n// The cache stays sRGB; display-profile conversion still happens after copying.\n#[cfg(any(target_os = \"android\", test))]\nfn moved_pixels_in_place(mut pixels: Vec<u32>, w: u32, h: u32, (dx, dy): (i64, i64)) -> Option<Vec<u32>> {\n    let width = w as usize;\n    let height = h as usize;\n    if width == 0 || height == 0 || width.checked_mul(height) != Some(pixels.len()) {\n        return None;\n    }\n    // Compare in u64 before narrowing to usize, including i64::MIN.\n    if dx.unsigned_abs() >= u64::from(w) || dy.unsigned_abs() >= u64::from(h) {\n        pixels.fill(0);\n        return Some(pixels);\n    }\n    let abs_dx = dx.unsigned_abs() as usize;\n    let abs_dy = dy.unsigned_abs() as usize;\n    let span_w = width - abs_dx;\n    let span_h = height - abs_dy;\n    let src_x = if dx > 0 { 0 } else { abs_dx };\n    let dest_x = if dx > 0 { abs_dx } else { 0 };\n    let src_y = if dy > 0 { 0 } else { abs_dy };\n    let dest_y = if dy > 0 { abs_dy } else { 0 };\n    let copy_row = |row: usize, pixels: &mut Vec<u32>| {\n        let from = (src_y + row) * width + src_x;\n        let to = (dest_y + row) * width + dest_x;\n        pixels.copy_within(from..from + span_w, to);\n    };\n    if dy > 0 {\n        for row in (0..span_h).rev() { copy_row(row, &mut pixels); }\n    } else {\n        for row in 0..span_h { copy_row(row, &mut pixels); }\n    }\n    if dy > 0 {\n        pixels[..dest_y * width].fill(0);\n    } else if dy < 0 {\n        pixels[(dest_y + span_h) * width..].fill(0);\n    }\n    for row in dest_y..dest_y + span_h {\n        let offset = row * width;\n        if dx > 0 {\n            pixels[offset..offset + dest_x].fill(0);\n        } else if dx < 0 {\n            pixels[offset + dest_x + span_w..offset + width].fill(0);\n        }\n    }\n    Some(pixels)\n}\n\n#[cfg(test)]\nmod android14_inplace_pan_tests {\n    use super::{moved_pixels, moved_pixels_in_place};\n\n    #[test]\n    fn android14_inplace_pan_matches_original_pixels_in_every_direction() {\n        for w in 1u32..=13 {\n            for h in 1u32..=9 {\n                let src: Vec<u32> = (0..w * h)\n                    .map(|i| i.wrapping_mul(0x9e3779b9).wrapping_add(0x12345678)).collect();\n                for dy in -(i64::from(h) + 2)..=(i64::from(h) + 2) {\n                    for dx in -(i64::from(w) + 2)..=(i64::from(w) + 2) {\n                        let expected = moved_pixels(bytemuck::cast_slice(&src), w, h, (dx, dy));\n                        let owned = src.clone();\n                        let ptr = owned.as_ptr();\n                        let actual = moved_pixels_in_place(owned, w, h, (dx, dy)).unwrap();\n                        assert_eq!(actual, expected, \"w={w} h={h} dx={dx} dy={dy}\");\n                        assert_eq!(actual.as_ptr(), ptr, \"must reuse the existing allocation\");\n                    }\n                }\n            }\n        }\n    }\n\n    #[test]\n    fn android14_inplace_pan_invalid_frames_and_extreme_offsets() {\n        assert!(moved_pixels_in_place(vec![], 0, 1, (0, 0)).is_none());\n        assert!(moved_pixels_in_place(vec![1], 2, 2, (0, 0)).is_none());\n        assert_eq!(moved_pixels_in_place(vec![1; 4], 2, 2, (i64::MIN, 0)), Some(vec![0; 4]));\n        assert_eq!(moved_pixels_in_place(vec![1; 4], 2, 2, (0, i64::MAX)), Some(vec![0; 4]));\n    }\n}\n\n/// The frame of `job` from `pixels`,"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/canvas/raster.rs",
    "    let copied = kept.as_ref().and_then(|k| {\n        let pan = whole_pixel_pan(k, job)?;\n        let parts = exposed_parts(job.w, job.h, pan)?;\n        composed_frame(r, moved_pixels(k.pixels.as_ref()?, job.w, job.h, pan), parts, job)\n    });",
    "    let copied = kept.as_mut().and_then(|k| {\n        let pan = whole_pixel_pan(k, job)?;\n        let parts = exposed_parts(job.w, job.h, pan)?;\n        // VC_ANDROID14_INPLACE_PAN: consume the worker's old pixels instead of\n        // allocating another full frame on Android. A failed partial render\n        // follows the existing full-frame fallback and replaces kept anyway.\n        #[cfg(target_os = \"android\")]\n        let shifted = moved_pixels_in_place(k.pixels.take()?, job.w, job.h, pan)?;\n        #[cfg(not(target_os = \"android\"))]\n        let shifted = moved_pixels(bytemuck::cast_slice(k.pixels.as_ref()?), job.w, job.h, pan);\n        composed_frame(r, shifted, parts, job)\n    });"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/app.rs",
    "                panel_docking::show(app, ui, cx.shell().is_some_and(|shell| shell.panels_hidden()));",
    "                #[cfg(target_os = \"android\")]\n                let vc_panel_started = std::time::Instant::now();\n                panel_docking::show(app, ui, cx.shell().is_some_and(|shell| shell.panels_hidden()));\n                #[cfg(target_os = \"android\")]\n                if vc_panel_started.elapsed() >= std::time::Duration::from_millis(30) {\n                    log::warn!(\"VC_PERF_DOCKED_PANELS elapsed_ms={} (no document content)\", vc_panel_started.elapsed().as_millis());\n                }"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/canvas/raster.rs",
    "    pub(crate) pixels: Option<Vec<u8>>,",
    "    // Match the renderer's aligned word allocation, including the retained cache.\n    pub(crate) pixels: Option<Vec<u32>>,"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/canvas/raster.rs",
    "        pixels: holds_pixels.then(|| bytemuck::cast_slice(&img.pixels).to_vec()),",
    "        pixels: holds_pixels.then(|| img.pixels.clone()),"
  ]
]''')

def patch(root: Path):
    staged = {}
    for relative, old, new in CHANGES:
        p = root / relative
        s = staged[p] if p in staged else p.read_text()
        if s.count(old) != 1:
            raise ValueError(f"performance source drift: {relative}: {old[:80]}")
        staged[p] = s.replace(old, new, 1)
    for p, s in staged.items():
        p.write_text(s)
    print("PASS: Android.16 selection budget, upstream retained marks, Android.14 in-place panning and timing")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("builder", type=Path)
    patch(p.parse_args().builder)
