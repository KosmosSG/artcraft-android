//! Android pen barrel button and Dk menu share a single modal.
use crate::SlideApp;
use egui::{Color32,Context,Id,Pos2,vec2};
use std::sync::Mutex;
static NEXT:Mutex<Option<(f32,f32)>>=Mutex::new(None);
pub fn request(x:f32,y:f32){
    if let Ok(mut next)=NEXT.lock(){*next=Some((x,y));}
}
fn id()->Id {Id::new("dk.pen.origin")}
pub(crate) fn open(ctx:&Context)->bool {ctx.data(|d|d.get_temp::<Pos2>(id()).is_some())}
fn close(ctx:&Context){ctx.data_mut(|d|d.remove::<Pos2>(id()));ctx.request_repaint();}
const ITEMS:[(&str,&str);8]=[
    ("Undo","edit.undo"),("Redo","edit.redo"),("Copy","edit.copy"),("Paste","edit.paste"),
    ("Save","file.save"),("Save As","app.saveAsDialog"),("Present","show.fromCurrent"),("Open","app.openDialog")
];
pub(crate) fn show(app:&mut SlideApp,ctx:&Context) {
    let next=NEXT.lock().ok().and_then(|mut n|n.take());
    if app.backstage.is_some() || app.dialogs.closing.is_some() || app.session.active().is_none() {
        if open(ctx){close(ctx);}
        return;
    }
    let screen=ctx.content_rect();
    if let Some((x,y))=next {
        if open(ctx){close(ctx);return;}
        let point=screen.min+vec2(screen.width()*x,screen.height()*y);
        ctx.data_mut(|d|d.insert_temp(id(),point));
        ctx.request_repaint();
    }
    let Some(point)=ctx.data(|d|d.get_temp::<Pos2>(id())) else{return};
    if ctx.input_mut(|i|i.consume_key(egui::Modifiers::NONE,egui::Key::Escape)){close(ctx);return;}
    let mut action=None;
    let dark=egui::glass::wc_dark(ctx);
    let ink=if dark{Color32::WHITE}else{Color32::from_rgb(26,27,30)};
    let result=egui::Modal::new(Id::new("dk.pen.modal")).backdrop_color(Color32::TRANSPARENT)
        .frame(egui::Frame::NONE).show(ctx,|ui|{
        let (bounds,response)=ui.allocate_exact_size(screen.size(),egui::Sense::click());
        let r=(bounds.width().min(bounds.height())*0.46).min(132.);
        if r<1. {return;}
        let center=bounds.shrink(r).clamp(point);
        let p=ui.painter();
        if !egui::glass::lens(p,center,r){
            p.circle_filled(center,r,if dark{Color32::from_gray(43)}else{Color32::from_gray(245)});
        }
        let step=std::f32::consts::FRAC_PI_4;
        let cursor=response.interact_pointer_pos().or_else(||response.hover_pos());
        let active=cursor.and_then(|pt|{
            let delta=pt-center;
            if delta.length()>r || delta.length()<r*0.32 {return None;}
            Some(((delta.angle()/step+2.5).floor() as i32).rem_euclid(8) as usize)
        });
        for (i,(label,cmd)) in ITEMS.iter().enumerate(){
            let angle=(i as f32-2.)*step;
            let spoke=egui::Vec2::angled(angle-step*0.5);
            p.line_segment([center+spoke*(0.32*r),center+spoke*r],egui::Stroke::new(0.7,ink.gamma_multiply(0.32)));
            let at=center+egui::Vec2::angled(angle)*(r*0.68);
            let selected=active==Some(i);
            if selected{
                p.circle_filled(at,r*0.255,Color32::from_rgb(175,46,18));
                if response.clicked(){action=Some(*cmd);}
            }
            p.text(at,egui::Align2::CENTER_CENTER,*label,egui::FontId::proportional(r*0.112),if selected{Color32::WHITE}else{ink});
        }
        p.circle_stroke(center,r,egui::Stroke::new(0.8,ink.gamma_multiply(0.36)));
        p.circle_filled(center,r*0.32,Color32::from_rgb(152,0,10));
        p.text(center,egui::Align2::CENTER_CENTER,"Dk",egui::FontId::proportional(r*0.24),Color32::WHITE);
        if response.clicked(){close(ctx);}
    });
    if result.should_close(){close(ctx);}
    if let Some(cmd)=action {let _=app.run(cmd,serde_json::json!({}));}
}