#!/usr/bin/env python3
"""DeckCraft Android.5: stage after the entire stable Android.4 reconstruction.
Only disposable builder paths are edited. Source anchors fail closed.
Initial candidate: GPU panel and wheel port; device lighting and broader dialog
coverage are not yet certified.
"""
from pathlib import Path
import shutil, sys
import toml
import liquid_glass_renderer
def once(s,a,b):
    if s.count(a)!=1: raise RuntimeError(f"DeckCraft glass anchor: {s.count(a)} occurrences of {a[:100]!r}")
    return s.replace(a,b,1)
def edit(p,a,b):
    p.write_text(once(p.read_text(),a,b))
def stage(builder,egui_source):
    ui=builder/'source/deckcraft/crates/ui-egui/src'
    egui=builder/'source/artcraft-glass-egui'
    if egui.exists(): raise RuntimeError("Refusing to overwrite local egui checkout")
    shutil.copytree(egui_source,egui)
    # Keep the Android.4 clipboard, mouse, and IME bridges when eframe uses
    # the local egui-winit workspace rather than a separate vendored crate.
    vendor=builder/'vendor/egui-winit'
    dest=egui/'crates/egui-winit'
    shutil.rmtree(dest/'src')
    shutil.copytree(vendor/'src',dest/'src')
    # Parse with stdlib TOML (quoted cfg keys may be normalised by legacy toml).
    # Retain the original upstream workspace manifest; append only missing
    # Android bridge dependencies, avoiding a round-trip of workspace metadata.
    import tomllib, re
    manifest=dest/'Cargo.toml'
    original=manifest.read_text()
    m=tomllib.loads(original)
    vm=tomllib.loads((vendor/'Cargo.toml').read_text())
    def android_deps(manifest):
        out={}
        for key,table in manifest.get('target',{}).items():
            if re.fullmatch(r'''cfg\(target_os\s*=\s*["']android["']\)''',key.strip()):
                out.update(table.get('dependencies',{}))
        return out
    required={'jni':'0.22.4','ndk-context':'0.1.1','android-activity':{'version':'0.6.1','features':['game-activity']}}
    source=android_deps(vm)
    # The protected port_egui037.py pins these exact three dependencies.
    # Handle absent/normalised cfg table without dropping bridge dependencies.
    required.update({k:v for k,v in source.items() if k in required})
    present=android_deps(m)
    missing={k:v for k,v in required.items() if k not in present}
    if missing:
        if present:
            raise RuntimeError("Unexpected existing Android dependency table: "+str(present))
        target='cfg(target_os = "android")'
        if target in m.get('target',{}):
            raise RuntimeError("Unexpected existing Android target table")
        import json
        def inline(value):
            if isinstance(value,str): return json.dumps(value)
            if isinstance(value,list): return '['+', '.join(inline(v) for v in value)+']'
            if isinstance(value,dict): return '{ '+', '.join(k+' = '+inline(v) for k,v in value.items())+' }'
            raise TypeError("Unexpected dependency value: "+repr(value))
        additions='\n[target.\'cfg(target_os = "android")\'.dependencies]\n'
        additions+=''.join(k+' = '+inline(v)+'\n' for k,v in missing.items())
        parsed=tomllib.loads(original+additions)
        assert all(k in android_deps(parsed) for k in required)
        manifest.write_text(original+additions)
    print("PASS: Android egui-winit bridge dependency table resolved", sorted(required))
    liquid_glass_renderer.stage(builder)
    shutil.copy2(Path(__file__).with_name('android_glass.rs'),ui/'android_glass.rs')
    edit(ui/'lib.rs','mod desktop;','mod desktop;\nmod android_glass;')
    edit(ui/'lib.rs','ui.menu_button("Appearance", |ui| {','ui.menu_button("Appearance", |ui| {\n                            crate::android_glass::panel_menu(ui);')
    edit(ui/'app.rs','        let use_android_save_modal =','        crate::android_glass::ensure(&ctx);\n        let use_android_save_modal =')
    p=ui/'dialogs.rs'
    s=p.read_text()
    i=s.index('deckcraft.confirm.modal')
    j=s.index('.show(ctx, |ui| {',i)
    frame=s[i:j]
    frame=once(frame,'.frame(egui::Frame::popup(','.frame(crate::android_glass::frame(ctx,egui::Frame::popup(')
    frame=once(frame,'egui::Margin::same(18)))','egui::Margin::same(18)),false,20))')
    p.write_text(s[:i]+frame+s[j:].replace('.show(ctx, |ui| {','.show(ctx, |ui| { if crate::android_glass::panel_active(ctx) {crate::android_glass::light_visuals(ui);}',1))
    p=ui/'android_save_as.rs'
    s=p.read_text()
    s=once(s,'let t=Tokens::get(ctx);','let glass=crate::android_glass::panel_active(ctx);\n    let t=Tokens::get(ctx);')
    s=once(s,'.frame(egui::Frame::popup(&ctx.global_style())','.frame(crate::android_glass::frame(ctx,egui::Frame::popup(&ctx.global_style())')
    s=once(s,'.fill(t.card).corner_radius(12).inner_margin(egui::Margin::same(24)))','.fill(t.card).corner_radius(12).inner_margin(egui::Margin::same(24)),false,20))')
    s=once(s,'ui.set_width(width);','if glass {crate::android_glass::light_visuals(ui);}\n            ui.set_width(width);')
    s=once(s,'if !okay || all {','{')
    s=once(s,'format!("File: {}.{} (all slides; separate image files)",stem(name),extension(bs.file_type))','format!("File: {}.{}{}",stem(name),extension(bs.file_type),if all {" (all slides; separate image files)"} else {""})')
    s=once(s,'if ui.selectable_label(bs.file_type==id,label).clicked(){bs.file_type=id;}','''let selected=bs.file_type==id;
                    let text=if selected {format!("✓  {label}")} else {format!("    {label}")};
                    let mut button=egui::Button::new(if selected {
                        RichText::new(text).color(if glass {t.text} else {t.accent_text})
                    } else {RichText::new(text).color(t.text)});
                    if selected {button=button.fill(if glass {egui::Color32::from_black_alpha(34)} else {t.accent});}
                    let row=ui.add_sized([ui.available_width(),32.0],button);
                    if row.hovered() || row.has_focus() {
                        ui.painter().rect_stroke(row.rect,6.0,egui::Stroke::new(if row.has_focus(){2.0}else{1.0},if glass {egui::Color32::from_black_alpha(92)} else {t.accent}),egui::StrokeKind::Inside);
                    }
                    if row.clicked(){bs.file_type=id;}''')
    # Repeated known extensions are removed before preview and native writer.
    s=once(s,'let name=name.trim();\n    if let Some((base,ext))=name.rsplit_once(\'.\') {','let mut name=name.trim();\n    while let Some((base,ext))=name.rsplit_once(\'.\') {')
    s=once(s,'return base;','name=base;\n            continue;')
    s=once(s,'        }\n    }\n    name\n}','        }\n        break;\n    }\n    name\n}')
    s=once(s,'assert_eq!(stem("Presentation.pptx"),"Presentation");','assert_eq!(stem("Presentation.pptx"),"Presentation");\n        assert_eq!(stem("Presentation.pptx.PDF"),"Presentation");')
    p.write_text(s)
    p=ui/'android_wheel.rs';s=p.read_text()
    s=once(s,'slots: [usize; 8], size: f32, opacity: f32,','slots: [usize; 8], size: f32, opacity: f32, wheel_style:u8,')
    s=once(s,'slots: DEFAULT, size: DEFAULT_SIZE, opacity: DEFAULT_OPACITY,','slots: DEFAULT, size: DEFAULT_SIZE, opacity: DEFAULT_OPACITY, wheel_style:0,')
    s=once(s,'if bits.len() == 5 && bits[0] == "v1" {','if (bits.len()==5 || bits.len()==6) && bits[0]=="v1" {\n                w.wheel_style=bits.get(5).and_then(|v|v.parse::<u8>().ok()).filter(|v|*v<=3).unwrap_or(0);')
    s=once(s,'format!("v1|{}|{:.0}|{:.0}|{}",','format!("v1|{}|{:.0}|{:.0}|{}|{}",')
    s=once(s,'.map(usize::to_string).collect::<Vec<_>>().join(","));','.map(usize::to_string).collect::<Vec<_>>().join(","),self.wheel_style);')
    s=once(s,'let win=egui::Window::new("Stylus Wheel — Default")','''let mode=crate::android_glass::effective_wheel(ctx,w.wheel_style);
        ctx.data_mut(|d|d.insert_temp(Id::new("dk.wheel.effective"),mode));
        let glass=mode!=0;
        let window=egui::Window::new("Stylus Wheel — Default");
        let window=if glass {window.frame(crate::android_glass::frame(ctx,egui::Frame::window(&ctx.global_style()),true,22))} else {window};
        let win=window''')
    s=once(s,'ui.set_min_width(406.0);','if glass {crate::android_glass::light_visuals(ui);}\n                ui.set_min_width(406.0);')
    s=once(s,'changed |= deckcraft_slider(ui, "Wheel size"', '''let labels=["Follow panel style","Standard","Liquid Glass – Regular","Liquid Glass – Clear"];
                        ui.label("Wheel style");
                        egui::ComboBox::from_id_salt("dk-wheel-style").selected_text(labels[w.wheel_style as usize]).show_ui(ui,|ui|{
                            for (i,label) in labels.iter().enumerate(){
                                changed|=ui.selectable_value(&mut w.wheel_style,i as u8,*label).changed();
                            }
                        });
                        changed |= deckcraft_slider(ui, "Wheel size"''')
    s=once(s,'w.size=DEFAULT_SIZE;','w.wheel_style=0;\n                        w.size=DEFAULT_SIZE;')
    s=once(s,'let alpha=w.opacity/100.0;\n    let dark=ui.visuals().dark_mode;','''let alpha=w.opacity/100.0;
    let mode=crate::android_glass::effective_wheel(ui.ctx(),w.wheel_style);
    ui.ctx().data_mut(|d|d.insert_temp(Id::new("dk.wheel.effective"),mode));
    let glass=mode!=0;
    let dark=ui.visuals().dark_mode;''')
    a=s.index("    // PhotoCraft's close, feathered")
    z=s.index('    for slot in 0..8 {',a)
    s=s[:a]+'''    if glass {
        let radius=R*scale;
        painter.add(Shape::Callback(egui::epaint::PaintCallback {
            rect:egui::Rect::from_center_size(c,vec2(radius*2.0,radius*2.0)),
            callback:std::sync::Arc::new(("dk.wheel.glass",radius,dark,true)),
        }));
    } else {
'''+s[a:z]+'''    }
'''+s[z:]
    s=once(s,'let fill=if selected {','''let ink=if glass && !dark && !selected {Color32::from_rgb(40,38,42)} else {Color32::WHITE};
        let fill=if glass {
            if selected {BURGUNDY} else if dark {Color32::from_white_alpha(13)} else {Color32::from_black_alpha(10)}
        } else if selected {''')
    s=once(s,'crate::icons::paint_monochrome(&painter,icon_box,icon);','crate::icons::paint_monochrome_ink(&painter,icon_box,icon,ink);')
    s=once(s,'paint_hand_icon(&painter,icon_box,Color32::WHITE);','paint_hand_icon(&painter,icon_box,ink);')
    s=once(s,'FontId::proportional(11.0*scale),label_ink);','FontId::proportional(11.0*scale),if glass {ink} else {label_ink});')
    import re as rim_re
    s=rim_re.sub(r'(?m)^([ \t]*)painter\.circle_stroke\(\s*c\s*,\s*R\*scale\s*,[^;]+?\);',r'\1// Keep the neutral glass rim.',s)
    p.write_text(s)
    p=ui/'icons.rs';s=p.read_text()
    s=once(s,'pub fn paint_monochrome(painter: &egui::Painter, rect: egui::Rect, icon: Icon) {','''pub fn paint_monochrome(painter: &egui::Painter, rect: egui::Rect, icon: Icon) {
    paint_monochrome_ink(painter,rect,icon,Color32::WHITE);
}
#[cfg(target_os="android")]
pub fn paint_monochrome_ink(painter: &egui::Painter, rect: egui::Rect, icon: Icon, ink:Color32) {''')
    s=once(s,'ink:Color32::WHITE, dis:false, mono:true','ink, dis:false, mono:true')
    # The existing mono path must tint every internal accent, not only the outline.
    s=s.replace('if self.mono { Color32::WHITE }','if self.mono { self.ink }')
    p.write_text(s)
    print("DeckCraft candidate glass stage complete; compilation and device checks required")
if __name__=='__main__':
    stage(Path(sys.argv[1]),Path(sys.argv[2]))
