#!/usr/bin/env python3
"""Build 10: Android toolbar Selection/Direct Selection and Hand icon polish."""
from pathlib import Path
import sys

def once(path, old, new):
    source = path.read_text()
    assert source.count(old) == 1, (str(path), old[:160], source.count(old))
    path.write_text(source.replace(old, new, 1))

def main(android):
    assert android.name == "designcraft-android" and android.parents[1].name == "designcraft"
    ui = android.parents[1] / "crates/ui-egui/src"
    icons = ui / "icons.rs"
    once(icons, '''    let pts = [(5.0, 2.5), (5.0, 16.0), (8.4, 12.8), (10.8, 18.0), (13.0, 17.0), (10.6, 11.9), (15.0, 11.6)];
    if hollow {
        pen.closed(&pts);
    } else {
        let v: Vec<Pos2> = pts.iter().map(|&(x, y)| pen.pt(x, y)).collect();
        pen.p.add(Shape::Path(egui::epaint::PathShape { points: v, closed: true, fill: pen.c, stroke: egui::epaint::PathStroke::NONE }));
    }''', '''    // dc-toolbar-arrow: egui fills convex polygons, not a concave arrow.
    // Draw a triangle and a convex shaft meeting on the same straight edge.
    // Use the identical silhouette for the hollow Direct Selection glyph.
    let pts = [(4.5, 1.7), (4.5, 15.2), (8.28, 13.625),
               (10.8, 17.9), (12.96, 16.73), (10.44, 12.725), (15.3, 10.7)];
    if hollow {
        pen.closed(&pts);
    } else {
        pen.fill(&[pts[0], pts[1], pts[6]]);
        pen.fill(&[pts[2], pts[3], pts[4], pts[5]]);
    }''')
    once(icons, '''        "tool-hand" => {
            pen.line(&[(6.0, 11.0), (6.0, 5.0)]);
            pen.line(&[(8.5, 10.0), (8.5, 3.5)]);
            pen.line(&[(11.0, 10.0), (11.0, 4.0)]);
            pen.line(&[(13.5, 10.5), (13.5, 6.0)]);
            pen.line(&[(6.0, 11.0), (4.0, 9.0), (3.0, 10.0), (6.5, 16.5), (13.5, 17.5), (15.0, 13.0), (13.5, 10.5)]);
        }''', '''        "tool-hand" => {
            // dc-toolbar-hand: one connected open-palm outline, rounded
            // fingertip silhouettes and a distinct thumb, no floating lines.
            pen.w = 1.35;
            pen.closed(&[
                (6.5, 11.5), (4.6, 9.6), (3.4, 9.6), (2.8, 10.6),
                (3.4, 11.7), (6.1, 15.8), (7.5, 17.2), (12.8, 17.2),
                (14.5, 15.8), (15.4, 13.5), (15.4, 7.1), (14.7, 6.3),
                (13.8, 6.3), (13.2, 7.1), (13.2, 9.6), (12.9, 9.6),
                (12.9, 4.6), (12.2, 3.8), (11.3, 3.8), (10.7, 4.6),
                (10.7, 9.0), (10.4, 9.0), (10.4, 3.0), (9.7, 2.2),
                (8.8, 2.2), (8.2, 3.0), (8.2, 9.6), (7.9, 9.6),
                (7.9, 5.4), (7.2, 4.6), (6.5, 5.4),
            ]);
        }''')
    # Keep existing tool bindings and hitboxes. Refine the optional custom
    # pointer glyph while retaining Android's native cursor fallback.
    cursors = ui / "cursors.rs"
    once(cursors, '''    let pts = at(o, &[(0.0, 0.0), (0.0, 15.0), (3.8, 11.4), (6.4, 17.0), (8.6, 16.0), (6.1, 10.6), (11.0, 10.6)]);
    ink.halo(Shape::closed_line(pts.clone(), Stroke::new(3.0, HALO)));
    // The arrow is concave: fill it as two convex parts, then outline it.
    let fill = if hollow { HALO } else { INK };
    let part = |idx: &[usize]| idx.iter().filter_map(|&i| pts.get(i).copied()).collect::<Vec<_>>();
    ink.add(Shape::convex_polygon(part(&[0, 1, 2, 5, 6]), fill, Stroke::NONE));
    ink.add(Shape::convex_polygon(part(&[2, 3, 4, 5]), fill, Stroke::NONE));''', '''    // dc-cursor-arrow: same two convex pieces as the toolbar, with tip
    // still at (0,0) and the original contrasting cursor outline.
    let pts = at(o, &[(0.0, 0.0), (0.0, 15.0), (4.2, 13.25), (7.0, 18.0),
        (9.4, 16.7), (6.6, 12.25), (12.0, 10.0)]);
    ink.halo(Shape::closed_line(pts.clone(), Stroke::new(3.0, HALO)));
    let fill = if hollow { HALO } else { INK };
    let part = |idx: &[usize]| idx.iter().filter_map(|&i| pts.get(i).copied()).collect::<Vec<_>>();
    ink.add(Shape::convex_polygon(part(&[0, 1, 6]), fill, Stroke::NONE));
    ink.add(Shape::convex_polygon(part(&[2, 3, 4, 5]), fill, Stroke::NONE));''')
    assert 'Cursor::Hand => C::Grab' in cursors.read_text()
    assert 'Cursor::HandGrab => C::Grabbing' in cursors.read_text()
    print("PASS: corrected Selection/Direct Selection arrow fill and connected Hand toolbar glyph; cursor hotspot and system Grab/Grabbing retained")

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
