"""Install only in a disposable ArtCraft builder, after vendor/Android patches."""
import re, sys, shutil, subprocess, tomllib
from pathlib import Path
import renderer
from renderer import once
HERE=Path(__file__).resolve().parent
def windows(egui):
    src=egui/'crates/egui/src'
    shutil.copy2(HERE/'glass.rs',src/'glass.rs')
    with (src/'lib.rs').open('a') as out:out.write('\n/// Android panel and wheel appearance.\npub mod glass;\n')
    w=src/'containers/window.rs'
    s=w.read_text()
    a='        let style = ctx.global_style();'
    s=once(s,a,'''        crate::glass::ensure(ctx);
        let wheel=crate::glass::wheel_layer(area.id) ||
            title.text().as_deref().unwrap_or("").contains("Stylus Wheel");
        let lens=if wheel {crate::glass::wheel(ctx)} else {crate::glass::panel_active(ctx)};
        let style=ctx.global_style();''')
    a='        let window_title_frame = title_frame.unwrap_or(window_frame);'
    s=once(s,a,'''        let window_frame=crate::glass::frame(ctx,window_frame,wheel,18);
        let window_title_frame=if lens {window_frame} else {title_frame.unwrap_or(window_frame)};''')
    s=once(s,'let mut header_frame = frame.shadow(Shadow::NONE);\n        if active {','''let mut header_frame = frame.shadow(Shadow::NONE);
        if frame.fill == crate::Color32::from_white_alpha(1) && frame.stroke.width==0.5 && frame.stroke.color.b()==210 {
            // Keep a single continuous glass pane under the header.
            header_frame=header_frame.fill(crate::Color32::from_white_alpha(if active {13} else {6})).stroke(crate::Stroke::NONE);
        } else if active {''')
    w.write_text(s)


def attach(shared, menu, wheel):
    p=shared/'crates/ui-contract/src/primitives/surface.rs'
    hook='        let shapes = Surface::shapes(&surface_style(tokens, kind), None, rect, Corners::All, direction, self.painter.pixels_per_point());'
    p.write_text(once(p.read_text(),hook,'''        if matches!(kind,SurfaceKind::Popup | SurfaceKind::Dialog)
            && egui::glass::panel_active(self.painter.ctx()) {
            let dark=surface_style(tokens,kind).fill.g()<128;
            self.painter.set(self.slot,egui::glass::surface(rect,false,dark));
            return;
        }
'''+hook))
    anchor='ui.menu_button("Appearance", |ui| {'
    menu.write_text(once(menu.read_text(),anchor,anchor+'\n                    egui::glass::panel_menu(ui);'))
    s=once(wheel.read_text(),'ui.label("Style: Default  •  8 segments");','egui::glass::settings(ui);')
    s=once(s,'painter.circle_filled(c, R * scale,','if !egui::glass::lens(&painter,c,R*scale) { painter.circle_filled(c, R * scale,')
    s=once(s,'panel.r(), panel.g(), panel.b(), 245));','panel.r(), panel.g(), panel.b(), 245)); }')
    s=once(s,'painter.add(Shape::convex_polygon(vertices, fill,','''let fill = if egui::glass::wheel(&ctx) {
                        fill.gamma_multiply(if active {0.84} else if i%2==0 {0.11} else {0.22})
                    } else {fill};
                    painter.add(Shape::convex_polygon(vertices, fill,''')
    wheel.write_text(s)

if __name__=='__main__':
    import os
    home=Path(os.environ.get('CARGO_HOME',Path.home()/'.cargo'))
    def checkout(prefix, pin):
        [folder]=(home/'git/checkouts').glob(prefix+'-*/'+pin[:7]+'*')
        assert subprocess.check_output(['git','-C',str(folder),'rev-parse','HEAD'],text=True).strip()==pin
        return folder
    # Only in the ephemeral runner. Leave PDFCraft's own egui-winit overlay intact.
    egui=checkout('egui','f5025284445ea19c35f746d96fc0b75468b3f560')
    shared=checkout('craft-libs','9888a585552d872ec94734daf064f96a0a25c41e')
    renderer.stage(egui)
    windows(egui)
    attach(shared,Path(sys.argv[1])/'crates/ui-egui/src/menus.rs',Path('src/pdfcraft_stylus_wheel.rs'))
