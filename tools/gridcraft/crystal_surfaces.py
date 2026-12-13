"""Stage MagicOS-inspired surfaces after the Android.10 overlay and menu lens."""
from pathlib import Path
import sys

def once(s, old, new):
    if s.count(old)!=1:
        raise ValueError(f"Expected one occurrence of {old!r}, found {s.count(old)}")
    return s.replace(old,new)

def stage(b):
    ui=b/"source/gridcraft/crates/ui-egui/src"
    eg=b/"source/artcraft-glass-egui/crates/egui/src/containers"
    lib=ui/"lib.rs"
    lib.write_text(lib.read_text()+r'''

pub(crate) fn gc_uses_glass(ctx: &egui::Context) -> bool {
    ctx.data(|d| d.get_temp::<bool>(egui::Id::new("gc.glass.gpu.capable")).unwrap_or(false))
}
// Shared by custom Area menus and GridCraft's two separate dialog paths.
pub(crate) fn gc_crystal(ctx: &egui::Context, frame: egui::Frame, radius: u8) -> egui::Frame {
    if !ctx.data(|d| d.get_temp::<bool>(egui::Id::new("gc.glass.gpu.capable")).unwrap_or(false)) {
        return frame;
    }
    gc_glass_frame(frame,radius)
}
pub fn gc_glass_frame(frame: egui::Frame, radius:u8) -> egui::Frame {
    let dark = frame.fill.g() < 128;
    let rim = if dark { egui::Color32::from_rgb(177,194,183) }
              else { egui::Color32::from_rgb(210,226,217) };
    frame.fill(frame.fill.gamma_multiply(0.032))
        .stroke(egui::Stroke::new(0.5,rim))
        .corner_radius(egui::CornerRadius::same(radius))
        .shadow(egui::epaint::Shadow {offset:[0,5],blur:18,spread:0,color:egui::Color32::from_black_alpha(23)})
}
''')
    p=ui/"dialogs/show.rs"
    s=p.read_text()
    hook="    let window = super::sort_dialog::window(window, &d.name, ctx, app.ui.language);"
    s=once(s,hook,'''    let light_panel = matches!(d.name.as_str(), "saveChanges" | "saveLoss" | "saveCopy" | "about" | "zoom" | "find" | "goTo" | "commandSearch" | "nameManager" | "pasteName" | "pasteSpecial" | "dataValidation" | "advancedFilter" | "pickList");
    let standard = egui::Frame::window(&ctx.style_of(if light_panel {egui::Theme::Light} else {ctx.theme()}));
    let panel = crate::gc_crystal(ctx, standard, 20);
    // A title is part of the pane, never a second lens over the first.
    let window = if panel.fill.a() < 255 {
        let header = standard.fill(egui::Color32::from_white_alpha(14))
            .stroke(egui::Stroke::new(0.5,egui::Color32::from_white_alpha(55)))
            .corner_radius(egui::CornerRadius::same(20));
        let panel = if d.name == "saveChanges" {panel.inner_margin(egui::Margin::same(15))} else {panel};
        window.frame(panel).title_frame(header)
    } else { window };
'''+hook)
    s=once(s,'    let modal = egui::Modal::new','    let frame = crate::gc_crystal(ctx, frame, 22);\n    let modal = egui::Modal::new')
    s=once(s,'backdrop_color(egui::Color32::from_black_alpha(145))','backdrop_color(egui::Color32::from_black_alpha(if crate::gc_uses_glass(ctx) {50} else {145}))')
    s=once(s,'let shortcut = gridcraft_android_take_dcs(ui.ctx());','''let shortcut = gridcraft_android_take_dcs(ui.ctx());
                    ui.add_space(10.0);
                    ui.style_mut().spacing.item_spacing.x = 8.0;''')
    s=once(s,'let clicked = ui.button(format!("{label} ({key})")).clicked();','''let primary = action == 3;
                            let dark = ui.visuals().dark_mode;
                            let mut text = egui::RichText::new(format!("{label} ({key})"));
                            if primary { text = text.color(egui::Color32::WHITE); }
                            let coat = if primary { egui::Color32::from_rgba_unmultiplied(0,104,24,238) }
                                else if dark { egui::Color32::from_white_alpha(25) }
                                else { egui::Color32::from_white_alpha(118) };
                            let edge = if dark || primary { egui::Color32::from_white_alpha(104) }
                                else { egui::Color32::from_black_alpha(58) };
                            let response = ui.add(egui::Button::new(text).fill(coat)
                                .stroke(egui::Stroke::new(1.0, edge))
                                .corner_radius(egui::CornerRadius::same(16))
                                .min_size(egui::vec2(82.0,33.0)));
                            if response.hovered() || response.has_focus() {
                                ui.painter().rect_stroke(response.rect, egui::CornerRadius::same(16),
                                    egui::Stroke::new(1.5,if dark || primary {egui::Color32::from_rgb(171,232,128)}
                                    else {egui::Color32::from_rgb(0,104,24)}),egui::StrokeKind::Inside);
                            }
                            let clicked = response.clicked();''')
    a=s.index('let action = egui::Button::new(egui::RichText::new("Choose location")')
    z=s.index('let escape =',a)
    s=s[:a]+s[a:z].replace('CornerRadius::same(6)','CornerRadius::same(17)').replace('.fill(field)', '.fill(field.gamma_multiply(0.52))').replace('.fill(gc_green)', '.fill(gc_green.gamma_multiply(0.94))')+s[z:]
    p.write_text(s)
    p=ui/"grid/menus.rs"
    s=p.read_text()
    anchor='egui::Frame::popup(ui.style()).show(ui, |ui| {'
    assert s.count(anchor)==5
    p.write_text(s.replace(anchor,'''// GC_GRID_LIGHT_MENU_V6
        let pale=ui.ctx().style_of(egui::Theme::Light).visuals.clone();
        if crate::gc_uses_glass(ui.ctx()) {ui.style_mut().visuals=pale;}
        let mut panel=crate::gc_crystal(ui.ctx(), egui::Frame::popup(ui.style()), 16);
        if panel.fill.a()<255 {panel.stroke.color=egui::Color32::from_rgb(211,226,217);}
        panel.show(ui, |ui| {'''))
    p=ui/"ribbon.rs"
    s=once(p.read_text(),'ui.painter().rect_filled(card, 10.0, t.ribbon);','''if crate::gc_uses_glass(ui.ctx()) {
            ui.painter().rect_filled(card, 10.0, t.ribbon.gamma_multiply(0.84));
            ui.painter().rect_stroke(card.shrink(0.8), 10.0,
                Stroke::new(0.8, egui::Color32::from_white_alpha(if t.ribbon.g()<128 {34} else {154})),
                StrokeKind::Inside);
            } else {ui.painter().rect_filled(card,10.0,t.ribbon);}''')
    p.write_text(s)
    p=b/"tools/gridcraft_android/gridcraft_stylus_wheel.rs"
    s=p.read_text()
    a=s.index('        // Twelve soft, tightly')
    z=s.index('        for i in 0..8 {',a)
    s=s[:a]+'''        let lens = self.glass_mode(ui.ctx())!=0;
        if lens {
            let radius = R*scale;
            painter.add(Shape::Callback(egui::epaint::PaintCallback {
                rect: egui::Rect::from_center_size(c,vec2(radius*2.0,radius*2.0)),
                callback:std::sync::Arc::new(("gc.wheel.glass",radius,false,true)),
            }));
        } else {
'''+s[a:z]+'        }\n'+s[z:]
    # GC_WHEEL_GLASS_V6: one backdrop pass for the full disk. Preserve hit geometry.
    s=once(s,'rect: egui::Rect, action: usize) {','rect: egui::Rect, action: usize, ink: Color32) {')
    # The curved arrow helper sits outside draw_icon. Follow the active slot ink
    # even if Undo and Redo are reassigned to other positions.
    s=once(s,'rect: egui::Rect, redo: bool) {','rect: egui::Rect, redo: bool, ink: Color32) {')
    s=once(s,'Stroke::new(2.15 * scale, Color32::WHITE)','Stroke::new(2.15 * scale, ink)')
    for direction in ('false','true'):
        s=once(s,f'deck_style_curved_arrow(p, rect, {direction})',f'deck_style_curved_arrow(p, rect, {direction}, ink)')
    a=s.index('fn draw_icon(')
    z=s.index('const DARK:',a)
    s=s[:a]+s[a:z].replace('Color32::WHITE','ink')+s[z:]
    s=once(s,'let color = color.gamma_multiply(self.opacity_percent/100.0);','''// GC_WHEEL_GLASS_V6
            let ink=if lens && !active {Color32::from_rgb(21,41,31)} else {Color32::WHITE};
            let amount=self.opacity_percent/100.0;
            let color=if !lens {color.gamma_multiply(amount)}
                else if active {DARK.gamma_multiply(0.88+0.12*amount)}
                else if i%2==0 {Color32::from_white_alpha((76.0*amount) as u8)}
                else {Color32::from_rgba_unmultiplied(209,237,226,(43.0*amount) as u8)};''')
    s=once(s,'if active { BRIGHT } else { Color32::from_gray(75) }',
        'if active { BRIGHT } else if lens {Color32::from_rgba_unmultiplied(25,75,51,64)} else { Color32::from_gray(75) }')
    s=once(s,'draw_icon(&painter,icon_box,self.slots[i]);','draw_icon(&painter,icon_box,self.slots[i],ink);')
    s=once(s,'FontId::proportional(11.0*scale),Color32::WHITE);','FontId::proportional(11.0*scale),ink);')
    s=once(s,'painter.circle_stroke(c,R*scale,Stroke::new(0.8*scale,LIME));',
        '''if lens {
            painter.circle_stroke(c,R*scale,Stroke::new(1.1*scale,Color32::from_white_alpha(207)));
            painter.circle_stroke(c,(R-1.6)*scale,Stroke::new(0.65*scale,Color32::from_black_alpha(54)));
        } else {painter.circle_stroke(c,R*scale,Stroke::new(0.8*scale,LIME));}''')
    s=once(s,'painter.circle_filled(c,(INNER+2.0)*scale,DARK);',
        'painter.circle_filled(c,(INNER+2.0)*scale,if lens {Color32::from_rgba_unmultiplied(240,253,245,210)} else {DARK});')
    s=once(s,'Stroke::new(1.3,LIME)','Stroke::new(1.3,if lens {Color32::from_white_alpha(226)} else {LIME})')
    s=once(s,'FontId::proportional(10.0*scale),Color32::WHITE);','FontId::proportional(10.0*scale),if lens {DARK} else {Color32::WHITE});')
    # The customization window lives in the Android launcher, outside GridCraft dialogs.
    s=once(s,'let response = egui::Window::new("Stylus Wheel — Default")','''// GC_WHEEL_SETTINGS_V7
        let glass=self.glass_mode(ctx)!=0;
        let window=egui::Window::new("Stylus Wheel — Default");
        let window=if glass {
            let light=egui::Frame::window(&ctx.style_of(egui::Theme::Light));
            let panel=gridcraft_ui_egui::gc_glass_frame(light,22)
                .stroke(Stroke::new(0.5,Color32::from_rgb(212,226,217)))
                .inner_margin(egui::Margin::same(15));
            let title=light.fill(Color32::from_white_alpha(14))
                .stroke(Stroke::new(0.5,Color32::from_white_alpha(55)))
                .corner_radius(egui::CornerRadius::same(22));
            window.frame(panel).title_frame(title)
        } else {window};
        let response = window''')
    s=once(s,'ui.label("Style: Default  •  8 segments");','''if glass {
                    let visuals=&mut ui.style_mut().visuals;
                    visuals.extreme_bg_color=Color32::from_white_alpha(160);
                    visuals.widgets.inactive.bg_fill=Color32::from_white_alpha(158);
                    visuals.widgets.inactive.weak_bg_fill=Color32::from_white_alpha(114);
                    visuals.widgets.inactive.bg_stroke=Stroke::new(0.9,Color32::from_black_alpha(65));
                    visuals.widgets.hovered.bg_stroke=Stroke::new(1.0,DARK);
                    visuals.widgets.active.bg_stroke=Stroke::new(1.2,DARK);
                    for state in [&mut visuals.widgets.inactive,&mut visuals.widgets.hovered,
                                  &mut visuals.widgets.active,&mut visuals.widgets.open] {
                        state.corner_radius=egui::CornerRadius::same(7);
                    }
                }
                ui.label("Style: Default  •  8 segments");''')
    p.write_text(s)
    p=eg/'window.rs'
    s=once(p.read_text(),'if active {\n            header_frame = header_frame.fill(ui.visuals().widgets.open.weak_bg_fill);',
        '''if active && header_frame.fill == crate::Color32::from_white_alpha(14) {
            header_frame = header_frame.fill(crate::Color32::from_white_alpha(22));
        } else if active {
            header_frame = header_frame.fill(ui.visuals().widgets.open.weak_bg_fill);''')
    anchor='        let mut area_content_ui = area.content_ui(ctx);'
    s=once(s,anchor,anchor+'''
        // Apply the light palette before rendering both title controls and body.
        if (window_frame.stroke.color == crate::Color32::from_rgb(210,226,217) || window_frame.stroke.color == crate::Color32::from_rgb(212,226,217))
            && window_frame.fill.a() < 255 {
            area_content_ui.style_mut().visuals = ctx.style_of(crate::Theme::Light).visuals.clone();
        }''')
    p.write_text(s)
    p=eg/'area.rs'
    s=once(p.read_text(),'crate::remap_clamp(age, 0.0..=ctx.global_style().animation_time, 0.0..=1.0);',
        '''crate::remap_clamp(age, 0.0..=if self.layer_id.order == crate::Order::Foreground
                    && ctx.global_style().animation_time > 0.0 {0.18} else {ctx.global_style().animation_time}, 0.0..=1.0);''')
    p.write_text(s)

if __name__=="__main__":
    stage(Path(sys.argv[1]))
