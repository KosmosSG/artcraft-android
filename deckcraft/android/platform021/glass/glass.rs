//! Android-only appearance preferences. No global workspace theme changes.
use crate as egui;
use crate::{Color32, Context, Frame, Id, Stroke};
const PANEL: &str = "dk.panel.mode";
fn path() -> Option<std::path::PathBuf> {
    std::env::var_os("XDG_CONFIG_HOME").or_else(||std::env::var_os("HOME")).map(std::path::PathBuf::from)
        .map(|dir|dir.join("artcraft-panel-style.v1"))
}
fn parse(s: &str)->u8 { match s.trim() {"1"=>1,"2"=>2,_=>0} }
pub fn ensure(ctx:&Context) {
    if !cfg!(target_os="android") {return;}
    ctx.data_mut(|d| {
        let key=Id::new(PANEL);
        if d.get_temp::<u8>(key).is_none() {
            let mode=path().and_then(|p|std::fs::read_to_string(p).ok()).map_or(2,|s|parse(&s));
            d.insert_temp(key,mode);
        }
    });
}
pub fn panel_mode(ctx:&Context)->u8 {
    ctx.data(|d|d.get_temp::<u8>(Id::new(PANEL)).unwrap_or(0))
}
pub fn panel_active(ctx:&Context)->bool {
    ctx.data(|d|d.get_temp::<bool>(Id::new("dk.glass.gpu.capable")).unwrap_or(false))
}
pub fn effective_wheel(ctx:&Context,style:u8)->u8 {
    let hardware=ctx.data(|d|d.get_temp::<bool>(Id::new("dk.glass.hardware")).unwrap_or(false));
    if !hardware {return 0;}
    match style {0=>panel_mode(ctx),1=>0,2=>1,3=>2,_=>0}
}
pub fn panel_menu(ui:&mut egui::Ui) {
    ensure(ui.ctx());
    let mut mode=panel_mode(ui.ctx());
    let before=mode;
    let mut on=mode!=0;
    if ui.checkbox(&mut on,"Liquid Glass menus").changed(){mode=if on {2} else {0};}
    if on {
        ui.menu_button("Glass material",|ui|{
            ui.radio_value(&mut mode,1,"Regular");
            ui.radio_value(&mut mode,2,"Clear");
        });
    }
    ui.separator();
    if mode!=before {
        ui.ctx().data_mut(|d|d.insert_temp(Id::new(PANEL),mode));
        if let Some(p)=path() {
            if let Some(dir)=p.parent(){let _=std::fs::create_dir_all(dir);}
            if let Err(e)=std::fs::write(p,mode.to_string()) { eprintln!("ArtCraft panel style persistence: {e}"); }
        }
        ui.ctx().request_repaint();
    }
    if mode!=0 && !panel_active(ui.ctx()) {ui.small("Standard fallback when GPU glass is unavailable.");}
}
pub fn frame(ctx:&Context,base:Frame,wheel:bool,radius:u8)->Frame {
    let active=if wheel {ctx.data(|d|d.get_temp::<u8>(Id::new("dk.wheel.effective")).unwrap_or(0)!=0)} else {panel_active(ctx)};
    if !active {return base;}
    let dark=wc_dark(ctx);
    let _ = radius;
    panel_frame(base,wheel,dark)
}
/// Preserve the app's content palette. Encode the background in a frame marker.
pub(crate) fn panel_frame(base:Frame,wheel:bool,dark:bool)->Frame {
    base.fill(Color32::from_white_alpha(1))
        .stroke(Stroke::new(0.5,Color32::from_rgb(if wheel {212} else {210},if dark {209} else {210},210)))
        .corner_radius(14u8).shadow(Default::default())
}
/// Same optical path for custom surfaces and egui menus.
pub fn surface(rect:egui::Rect,wheel:bool,dark:bool)->egui::Shape {
    let tag=if wheel {"dk.wheel.glass"} else {"dk.optical.glass.v3"};
    egui::Shape::Callback(epaint::PaintCallback{
        rect,callback:std::sync::Arc::new((tag,14.0f32,dark,false))
    })
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn style_migration_and_independence() {
        assert_eq!(parse(""),0);
        assert_eq!(parse("2\n"),2);
        assert_eq!(parse("9"),0);
        let ctx=Context::default();
        for panel in 0..=2 {
            ctx.data_mut(|d|{d.insert_temp(Id::new(PANEL),panel);d.insert_temp(Id::new("dk.glass.hardware"),true);});
            assert_eq!(effective_wheel(&ctx,0),panel);
            assert_eq!(effective_wheel(&ctx,1),0);
            assert_eq!(effective_wheel(&ctx,2),1);
            assert_eq!(effective_wheel(&ctx,3),2);
        }
        ctx.data_mut(|d|d.insert_temp(Id::new("dk.glass.hardware"),false));
        assert_eq!(effective_wheel(&ctx,3),0);
    }
}

pub fn wheel_layer(id: Id)->bool {
    ["deckcraft-wheel-settings","effectcraft-stylus-customize","filmcraft.stylus.settings","wc_stylus_wheel_settings","lightcraft.android.wheel.settings.window","dc-wheel-customize-dialog","cadcraft_android_wheel_customize"].iter().any(|s|Id::new(*s)==id)
}
fn wheel_choice(ctx:&Context)->u8 {
    ensure(ctx);
    let key=Id::new("artcraft.wheel.choice");
    ctx.data_mut(|d|*d.get_temp_mut_or_insert_with(key,||{
        path().and_then(|p|std::fs::read_to_string(p.with_extension("wheel.v1")).ok())
            .and_then(|s|s.trim().parse::<u8>().ok()).filter(|i|*i<=3).unwrap_or(0)
    }))
}
pub fn wheel(ctx:&Context)->bool {
    let mode=effective_wheel(ctx,wheel_choice(ctx));
    ctx.data_mut(|d|d.insert_temp(Id::new("dk.wheel.effective"),mode));
    mode!=0
}
pub fn settings(ui:&mut egui::Ui) {
    if wheel(ui.ctx()) {
        wc_theme(ui); let v=ui.visuals_mut();
        let dark=v.dark_mode;
        let ink=if dark {Color32::WHITE} else {Color32::BLACK};
        v.override_text_color=Some(ink);
        let tint=|alpha| if dark {Color32::from_white_alpha(alpha)}else{Color32::from_black_alpha(alpha)};
        v.extreme_bg_color=tint(22);
        v.faint_bg_color=tint(14);
        v.selection.bg_fill=tint(55);
        v.selection.stroke=Stroke::new(1.0,ink);
        let w=&mut v.widgets;
        for (state,a) in [(&mut w.inactive,22),(&mut w.hovered,42),(&mut w.active,65),(&mut w.open,50)] {
            state.bg_fill=tint(a);
            state.weak_bg_fill=tint(a);
            state.bg_stroke=Stroke::new(0.8,tint(a+36));
            state.fg_stroke.color=ink;
            state.corner_radius=7u8.into();
        }
    }
    let mut choice=wheel_choice(ui.ctx());
    let before=choice;
    let items=["Follow panel style","Standard","Liquid Glass – Regular","Liquid Glass – Clear"];
    ui.horizontal_wrapped(|ui|{
        ui.label("Wheel style");
        egui::ComboBox::from_id_salt("artcraft-wheel-mode").selected_text(items[choice as usize]).show_ui(ui,|ui|{
            for (idx,item) in items.iter().enumerate(){ui.selectable_value(&mut choice,idx as u8,*item);}
        });
    });
    if choice!=before {
        ui.ctx().data_mut(|d|d.insert_temp(Id::new("artcraft.wheel.choice"),choice));
        if let Some(p)=path(){
            if let Some(dir)=p.parent(){let _=std::fs::create_dir_all(dir);}
            if let Err(e)=std::fs::write(p.with_extension("wheel.v1"),choice.to_string()){eprintln!("Wheel style: {e}");}
        }
        ui.ctx().request_repaint();
    }
    let _=wheel(ui.ctx());
}
pub fn lens(p:&egui::Painter,c:egui::Pos2,r:f32)->bool {
    if !wheel(p.ctx()){return false;}
    p.add(egui::Shape::Callback(epaint::PaintCallback{
        rect:egui::Rect::from_center_size(c,egui::Vec2::splat(2.0*r)),
        callback:std::sync::Arc::new(("dk.wheel.glass",r,wc_dark(p.ctx()),true))
    }));
    true
}



/// Relay proximity without generating a contact or changing the keyboard focus.
pub fn menu_hover(raw:&mut egui::RawInput, pen:Option<egui::Pos2>) {
    use egui::Event;
    std::thread_local! { static LAST:std::cell::Cell<Option<egui::Pos2>>=const {std::cell::Cell::new(None)}; }
    let pos=pen.filter(|p|p.x.is_finite() && p.y.is_finite());
    let prev=LAST.with(|last|last.replace(pos));
    if raw.events.iter().any(|e|matches!(e,Event::PointerButton{..}|Event::Touch{..})) {return;}
    if let Some(p)=pos {
        if prev!=pos || raw.events.iter().any(|e|matches!(e,Event::PointerMoved(_)|Event::PointerGone)) {
            raw.events.push(Event::PointerMoved(p));
        }
    } else if prev.is_some() && !raw.events.iter().any(|e|matches!(e,Event::PointerMoved(_))) {
        raw.events.push(Event::PointerGone);
    }
}


pub fn wc_dark(ctx:&Context)->bool {
    let mode=ctx.data(|d| d.get_temp::<String>(Id::new("wc_menu_interface_theme")));
    match mode.as_deref(){Some("light")=>false,Some("dark")=>true,_=>ctx.global_style().visuals.dark_mode}
}
pub fn wc_theme(ui:&mut egui::Ui){
    let dark=wc_dark(ui.ctx());
    if ui.visuals().dark_mode!=dark {
        *ui.visuals_mut()=if dark {egui::Visuals::dark()}else{egui::Visuals::light()};
    }
}

pub fn reset_wheel(ctx:&Context) {
    ctx.data_mut(|d|d.insert_temp(Id::new("artcraft.wheel.choice"),0u8));
    if let Some(p)=path(){let _=std::fs::remove_file(p.with_extension("wheel.v1"));}
    let _=wheel(ctx);
    ctx.request_repaint();
}
