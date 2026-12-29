//! Android pen barrel button and Dk menu share a single modal.
use crate::SlideApp;
use egui::{Color32,Context,Id,Pos2,Shape,Stroke,pos2,FontId,vec2};
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool,Ordering};
fn setting()->&'static AtomicBool {
    static ON:std::sync::OnceLock<AtomicBool>=std::sync::OnceLock::new();
    ON.get_or_init(||AtomicBool::new(Wheel::path().and_then(|p|std::fs::read_to_string(p.with_extension("enabled")).ok()).as_deref()!=Some("0")))
}
pub fn enabled()->bool {setting().load(Ordering::Acquire)}
pub(crate) fn set_enabled(on:bool){
    setting().store(on,Ordering::Release);
    if let Some(path)=Wheel::path(){
        if let Some(dir)=path.parent(){let _=std::fs::create_dir_all(dir);}
        let _=std::fs::write(path.with_extension("enabled"),if on{"1"}else{"0"});
    }
}
static WAKE:Mutex<Option<Context>>=Mutex::new(None);
static NEXT:Mutex<Option<(f32,f32,bool)>>=Mutex::new(None);
pub fn request(x:f32,y:f32){
    pen_request(x,y,false);
}
pub fn pen_request(x:f32,y:f32,erase:bool){
    if let Ok(mut next)=NEXT.lock(){*next=Some((x,y,erase));}
    let wake=WAKE.lock().ok().and_then(|slot|slot.clone());
    if let Some(ctx)=wake{ctx.request_repaint();}
}
fn id()->Id {Id::new("dk.pen.origin")}
pub(crate) fn open(ctx:&Context)->bool {ctx.data(|d|d.get_temp::<Pos2>(id()).is_some() || d.get_temp::<bool>(prefs_id()).unwrap_or(false))}
fn close(ctx:&Context){ctx.data_mut(|d|d.remove::<Pos2>(id()));ctx.request_repaint();}

const DEFAULT:[usize;8]=[2,3,4,1,7,0,6,5];
const LABELS:[&str;16]=["Select","Text","Pen","Eraser","Shapes","Undo","Redo","Hand","Highlighter","New Slide","Copy","Paste","Save","Save As","Present","Open"];
const PINK:Color32=Color32::from_rgb(255,120,135);
#[derive(Clone,PartialEq)]
struct Wheel {slots:[usize;8],size:u8,opacity:u8}
impl Default for Wheel {fn default()->Self {Self{slots:DEFAULT,size:75,opacity:100}}}
impl Wheel {
    fn path()->Option<std::path::PathBuf>{
        std::env::var_os("XDG_CONFIG_HOME").or_else(||std::env::var_os("HOME")).map(|d|std::path::PathBuf::from(d).join("deckcraft-wheel-v2.json"))
    }
    fn load()->Self {
        let Some((slots,size,opacity))=Self::path().and_then(|file|std::fs::read(file).ok())
            .and_then(|bytes|serde_json::from_slice::<([usize;8],u8,u8)>(&bytes).ok()) else{return Self::default()};
        if slots.iter().enumerate().any(|(i,x)|*x>=LABELS.len() || slots[..i].contains(x)){return Self::default();}
        Self{slots,size:size.clamp(75,125),opacity:opacity.clamp(60,100)}
    }
    fn save(&self)->bool{
        let Some(path)=Self::path() else{return false};
        if let Some(dir)=path.parent(){let _=std::fs::create_dir_all(dir);}
        let tmp=path.with_extension("tmp");
        std::fs::write(&tmp,serde_json::json!([self.slots,self.size,self.opacity]).to_string()).and_then(|_|std::fs::rename(tmp,path)).is_ok()
    }
    fn radius(&self)->f32 {self.size as f32*1.28}
}
fn prefs_id()->Id{Id::new("dk.custom.open")}
pub(crate) fn customize(ctx:&Context){
    close(ctx);
    ctx.data_mut(|d|d.insert_temp(prefs_id(),true));
}
fn choose(app:&mut SlideApp,ctx:&Context,tool:usize) {
    use deckcraft_engine::ToolKind;
    use deckcraft_color::Rgba;
    app.android_hand=None;
    let kind=match tool {
        0|7=>ToolKind::Select,
        1=>ToolKind::TextBox,
        2=>ToolKind::Ink{mode:"pen".into(),color:Rgba::rgb(20,20,20),width:1.5},
        3=>ToolKind::Ink{mode:"eraser".into(),color:Rgba::BLACK,width:2.0},
        4=>ToolKind::Shape{preset:"rect".into()},
        8=>ToolKind::Ink{mode:"highlighter".into(),color:Rgba::rgb(255,230,0),width:10.0},
        _=>{
            app.pen_action(ctx,match tool{
                5=>"edit.undo",6=>"edit.redo",9=>"slide.new",10=>"edit.copy",11=>"edit.paste",
                12=>"file.save",13=>"app.saveAsDialog",14=>"show.fromCurrent",15=>"app.openDialog",_=>return
            });return;
        }
    };
    app.session.set_tool(kind);
    if tool==7{app.android_hand=Some(craft::ui::canvas::HandTool::new(crate::canvas::navigation()));}
}
fn paint_hand_icon(painter:&egui::Painter,rect:egui::Rect,ink:Color32) {
    let size=rect.width().min(rect.height());
    let start=rect.center()-vec2(size*0.5,size*0.5);
    let p=|x:f32,y:f32| pos2(start.x+x*size/24.0,start.y+y*size/24.0);
    let stroke=Stroke::new((size/19.0).max(1.1),ink);
    let outline=vec![
        p(6.5,14.5),p(6.2,7.5),p(6.5,6.3),p(7.5,5.9),p(8.6,6.5),
        p(8.9,12.0),p(9.0,4.7),p(9.4,3.6),p(10.5,3.2),p(11.8,4.1),
        p(11.9,11.6),p(12.2,6.5),p(12.8,5.5),p(13.9,5.4),
        p(15.0,6.5),p(15.1,12.5),p(15.3,9.0),p(16.2,8.1),
        p(17.2,8.3),p(18.0,9.3),p(18.2,16.0),p(17.4,19.2),
        p(15.3,20.5),p(11.4,20.6),p(9.3,19.4),p(5.4,16.9),
        p(4.7,15.7),p(5.1,14.8),p(6.5,14.5),
    ];
    painter.add(Shape::line(outline,stroke));
}
fn glyph(p:&egui::Painter,at:Pos2,k:usize,s:f32,ink:Color32) {
    let pt=|x:f32,y:f32|at+vec2(x-12.,y-12.)*s;
    let stroke=Stroke::new((1.55*s).max(0.8),ink);
    let path=|v:&[(i32,i32)],fill:bool|{
        let vs=v.iter().map(|&(x,y)|pt(x as f32,y as f32)).collect::<Vec<_>>();
        p.add(if fill{Shape::convex_polygon(vs,ink,Stroke::NONE)}else{Shape::line(vs,stroke)});
    };
    match k {
        0=>{
            for i in 0..12{
                let arc=(0..=4).map(|j|{
                    let t=(i as f32+j as f32*0.16)*std::f32::consts::TAU/12.;
                    pt(13.+8.5*t.cos(),9.+6.*t.sin())
                }).collect::<Vec<_>>();
                p.add(Shape::line(arc,stroke));
            }
            path(&[(8,14),(7,16),(8,19),(5,22)],false);
        }
        1=>{
            path(&[(3,4),(21,4),(21,20),(3,20),(3,4)],false);
            for (x,y) in [(3.,4.),(21.,4.),(3.,20.),(21.,20.)]{p.rect_filled(egui::Rect::from_center_size(pt(x,y),vec2(4.,4.)*s),0,ink);}
            for y in [9,13,17]{path(&[(7,y),(if y==17{13}else{17},y)],false);}
        }
        2|8=>{
            path(&[(3,21),(5,15),(18,2),(22,6),(9,19),(3,21)],false);
            path(&[(5,15),(18,2),(22,6),(9,19)],true);
            if k==8 {path(&[(10,22),(22,22)],false);}
        }
        3=>{
            path(&[(2,14),(14,2),(21,9),(9,21),(2,14)],false);
            path(&[(2,14),(7,9),(14,16),(9,21)],true);
            path(&[(11,22),(22,22)],false);
        }
        4=>{
            p.circle_stroke(pt(8.,8.),6.*s,stroke);
            path(&[(11,2),(21,2),(21,12),(11,12),(11,2)],false);
            path(&[(8,21),(14,11),(21,21),(8,21)],false);
        }
        5|6=>{
            let mut line=vec![(4,7),(14,7),(18,8),(20,11),(20,14),(18,17),(15,18),(9,18)];
            let mut tip=vec![(2,7),(7,4),(7,10)];
            if k==6{for v in line.iter_mut().chain(tip.iter_mut()){v.0=24-v.0;}}
            path(&line,false);path(&tip,true);
        }
        7=>paint_hand_icon(p,egui::Rect::from_center_size(at,vec2(24.,24.)*s),ink),
        9|14=>{path(&[(2,4),(22,4),(22,19),(2,19),(2,4)],false);
            if k==9{path(&[(8,11),(16,11)],false);path(&[(12,7),(12,15)],false);}else{path(&[(9,7),(16,12),(9,16)],true);}}
        10|11=>{path(&[(8,8),(21,8),(21,22),(8,22),(8,8)],false);path(&[(5,17),(3,17),(3,2),(16,2),(16,5)],false);if k==11{path(&[(11,12),(18,12)],false);}}
        12|13=>{path(&[(3,3),(17,3),(21,7),(21,21),(3,21),(3,3)],false);path(&[(7,3),(7,9),(16,9),(16,3)],false);path(&[(7,21),(7,14),(16,14),(16,21)],false);if k==13{path(&[(18,13),(24,13)],false);path(&[(21,10),(21,16)],false);}}
        _=>path(&[(2,19),(2,4),(9,4),(12,7),(21,7),(21,10),(6,10),(2,19),(19,19),(23,10),(21,10)],false)
    }
}

fn paint(p:&egui::Painter,c:Pos2,r:f32,w:&Wheel,active:Option<usize>,rotation:f32){
    let scale=r/128.;
    let dark=egui::glass::wc_dark(p.ctx());
    let alpha=w.opacity as f32/100.;
    p.ctx().data_mut(|d|d.insert_temp(Id::new("dk.wheel.opacity"),alpha));
    let glass=egui::glass::lens(p,c,r);
    let normal=if dark {Color32::from_gray(43)}else{Color32::from_gray(240)};
    let border=if dark {Color32::from_white_alpha(55)}else{Color32::from_black_alpha(58)};
    let ink=if dark{Color32::WHITE}else{Color32::from_gray(26)};
    let step=std::f32::consts::FRAC_PI_4;
    for slot in 0..8{
        let angle=(slot as f32-2.)*step+rotation;
        let selected=active==Some(slot);
        let mut vs=vec![c];
        for j in 0..=22{vs.push(c+egui::Vec2::angled(angle+(j as f32/22.-0.5)*step*0.992)*r);}
        let fill=if selected{Color32::from_rgb(147,22,41)}else if glass{
            if dark{Color32::from_black_alpha(12)}else{Color32::from_white_alpha(14)}
        }else{normal};
        p.add(Shape::convex_polygon(vs,fill.gamma_multiply(alpha),Stroke::new(if selected{1.3}else{0.65},if selected{PINK}else{border})));
        let at=c+egui::Vec2::angled(angle)*(87.*scale);
        let color=if selected{Color32::WHITE}else{ink};
        let k=w.slots[slot];
        glyph(p,at-vec2(0.,10.)*scale,k,scale,color);
        p.text(at+vec2(0.,13.)*scale,egui::Align2::CENTER_CENTER,LABELS[k],FontId::proportional(if k==8{9.4*scale}else{11.*scale}),color);
    }
    p.circle_stroke(c,r,Stroke::new(0.8,if glass && dark{Color32::from_white_alpha(112)}else{border}));
    p.circle_filled(c,46.*scale,Color32::from_rgb(161,0,10));
    p.circle_stroke(c,46.*scale,Stroke::new(1.3,PINK));
    // Only the letters belong on the circular hub. The toolbar keeps the full tile.
    let key=Id::new("dk.wheel.lettering");
    let letters=p.ctx().data(|d|d.get_temp::<egui::TextureHandle>(key)).unwrap_or_else(||{
        // The approved 64px mark has green 0 on the tile and 113 in the lettering.
        // Exclude the rounded corners and retain antialiasing at the letter edges.
        let mut rgba=[0u8;64*64*4];
        for (i,pixel) in include_bytes!("ribbon/dk.rgba").chunks_exact(4).enumerate() {
            if (5..60).contains(&(i%64)) && (14..50).contains(&(i/64)) {
                let coverage=((pixel[1] as u16).saturating_sub(4).min(109)*255+54)/109;
                rgba[i*4..i*4+4].copy_from_slice(&[255,113,127,coverage as u8]);
            }
        }
        let tex=p.ctx().load_texture("Dk wheel letters",egui::ColorImage::from_rgba_unmultiplied([64,64],&rgba),egui::TextureOptions::LINEAR);
        p.ctx().data_mut(|d|d.insert_temp(key,tex.clone()));
        tex
    });
    p.image(letters.id(),egui::Rect::from_center_size(c-vec2(0.,7.)*scale,vec2(51.,51.)*scale),egui::Rect::from_min_max(pos2(0.,0.),pos2(1.,1.)),Color32::WHITE);
    let caption=active.map(|i|LABELS[w.slots[i]]).unwrap_or(if w.slots==DEFAULT{"Default"}else{"Custom"});
    p.text(c+vec2(0.,23.)*scale,egui::Align2::CENTER_CENTER,caption,FontId::proportional(10.*scale),Color32::WHITE);
}
fn editor(ctx:&Context,w:&mut Wheel) {
    let before=w.clone();
    let mut show=true;
    let mut done=false;
    let screen=ctx.content_rect();
    let dark=egui::glass::wc_dark(ctx);
    let ink=if dark{Color32::WHITE}else{Color32::from_gray(24)};
    let panel=if dark{Color32::from_black_alpha(60)}else{Color32::from_white_alpha(125)};
    let outline=if dark{Color32::from_white_alpha(88)}else{Color32::from_black_alpha(74)};
    let accent=if dark{PINK}else{Color32::from_rgb(170,10,32)};
    let dim=if dark{Color32::from_gray(225)}else{Color32::from_gray(54)};
    let wide=screen.width()>780.;
    let win=egui::Window::new(if w.slots==DEFAULT{"Stylus Wheel — Default"}else{"Stylus Wheel — Custom"})
        .id(Id::new("deckcraft-wheel-settings")).open(&mut show).collapsible(false).resizable(false)
        .default_pos(screen.min+vec2(14.,12.)).default_width(405.)
        .show(ctx,|ui|{
            egui::glass::wc_theme(ui);
            ui.visuals_mut().override_text_color=Some(ink);
            ui.spacing_mut().interact_size.y=27.;
            ui.set_width((screen.width()-64.).clamp(275.,405.));
            ui.label(egui::RichText::new("Choose a tool for each position. Existing selections swap positions.").color(dim).size(12.));
            ui.separator();
            egui::ScrollArea::vertical().max_height((screen.height()-174.).max(130.)).show(ui,|ui|{
                if !wide {
                    let r=w.radius().min(ui.available_width()*0.46);
                    let (rect,_)=ui.allocate_exact_size(vec2(ui.available_width(),2.*r+14.),egui::Sense::hover());
                    paint(ui.painter(),rect.center(),r,w,None,0.0);
                }
                ui.heading("Wheel slots");
                const POSITIONS:[&str;8]=[
                    "Top", "Upper right", "Right", "Lower right",
                    "Bottom", "Lower left", "Left", "Upper left"
                ];
                for slot in 0..8 {
                    egui::Frame::new()
                        .fill(panel)
                        .stroke(Stroke::new(1.0,outline))
                        .corner_radius(egui::CornerRadius::same(7))
                        .inner_margin(egui::Margin::symmetric(9,5))
                        .show(ui,|ui| {
                            ui.horizontal(|ui| {
                                ui.add_sized([22.0,24.0],egui::Label::new(
                                    egui::RichText::new(format!("{:02}",slot+1))
                                        .strong().color(accent)));
                                ui.add_sized([85.0,24.0],egui::Label::new(
                                    egui::RichText::new(POSITIONS[slot]).color(dim)));
                                let mut selected=w.slots[slot];
                                egui::ComboBox::from_id_salt(("deck-wheel-slot",slot))
                                    .selected_text(LABELS[selected])
                                    .width((ui.available_width()-6.).clamp(96.,205.))
                                    .show_ui(ui,|ui| {
                                        for (i,label) in LABELS.iter().enumerate() {
                                            ui.selectable_value(&mut selected,i,*label);
                                        }
                                    });
                                if selected!=w.slots[slot] {
                                    if let Some(old)=w.slots.iter().position(|i| *i==selected) {
                                        w.slots[old]=w.slots[slot];
                                    }
                                    w.slots[slot]=selected;

                                }
                            });
                        });
                    ui.add_space(3.0);
                }
                ui.heading("Appearance");
                egui::Frame::new().fill(panel).stroke(Stroke::new(1.,outline)).corner_radius(8).inner_margin(10).show(ui,|ui|{
                    egui::glass::settings(ui);
                    ui.visuals_mut().selection.bg_fill=accent;
                    ui.add(egui::Slider::new(&mut w.size,75..=125).text("Wheel size").suffix("%"));
                    ui.add(egui::Slider::new(&mut w.opacity,60..=100).text("Opacity").suffix("%"));
                });
            });
            ui.separator();
            ui.label(egui::RichText::new("Changes save automatically.").size(12.).color(dim));
            ui.horizontal(|ui|{
                if ui.button("Restore Default").clicked(){*w=Wheel::default();egui::glass::reset_wheel(ctx);}
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center),|ui|{
                    done=ui.add(egui::Button::new(egui::RichText::new("Done").color(Color32::WHITE)).fill(Color32::from_rgb(171,20,37)).corner_radius(18).min_size(vec2(84.,32.))).clicked();
                });
            });
        });
    if wide && let Some(window)=win {
        let b=window.response.rect;
        let (left,right)=if b.left()-screen.left()>screen.right()-b.right(){(screen.left(),b.left())}else{(b.right(),screen.right())};
        let r=w.radius().min((right-left)*0.48).min(screen.height()*0.47);
        if r>10. {paint(&ctx.layer_painter(egui::LayerId::new(egui::Order::Foreground,Id::new("dk.preview"))),pos2((left+right)*0.5,screen.center().y),r,w,None,0.0);}
    }
    if *w!=before{
        if !w.save(){eprintln!("Could not save wheel preferences");}
        ctx.data_mut(|d|d.insert_temp(Id::new("dk.preferences"),w.clone()));
        ctx.request_repaint();
    }
    if done || !show || (!ctx.any_popup_open() && ctx.input_mut(|i|i.consume_key(egui::Modifiers::NONE,egui::Key::Escape))){
        ctx.data_mut(|d|d.insert_temp(prefs_id(),false));ctx.request_repaint();
    }
}
pub(crate) fn show(app:&mut SlideApp,ctx:&Context) {
    if let Ok(mut slot)=WAKE.lock(){*slot=Some(ctx.clone());}
    let next=NEXT.lock().ok().and_then(|mut n|n.take());
    let mut w=ctx.data_mut(|d|d.get_temp_mut_or_insert_with(Id::new("dk.preferences"),Wheel::load).clone());
    if ctx.data(|d|d.get_temp::<bool>(prefs_id()).unwrap_or(false)){editor(ctx,&mut w);return;}
    if app.backstage.is_some() || app.dialogs.closing.is_some() || app.session.active().is_none() {
        if open(ctx){close(ctx);}
        return;
    }
    let screen=ctx.content_rect();
    if let Some((x,y,erase))=next {
        if erase {close(ctx);choose(app,ctx,3);return;}
        if open(ctx){close(ctx);return;}
        let point=screen.min+vec2(screen.width()*x,screen.height()*y);
        let now=std::time::Instant::now();
        ctx.data_mut(|d|{
            d.insert_temp(id(),point);
            d.insert_temp(Id::new("dk.wheel.started"),now);
        });
        ctx.request_repaint();
    }
    let Some(point)=ctx.data(|d|d.get_temp::<Pos2>(id())) else{return};
    if ctx.input_mut(|i|i.consume_key(egui::Modifiers::NONE,egui::Key::Escape)){close(ctx);return;}
    let opened=ctx.data(|d|d.get_temp::<std::time::Instant>(Id::new("dk.wheel.started")));
    let t=opened.map_or(1.0,|at|(at.elapsed().as_secs_f32()/0.22).clamp(0.0,1.0));
    if t<1.0 {ctx.request_repaint();}
    let remaining=(1.0-t).powi(3);
    let rotation=(-36.0_f32*remaining).to_radians();
    let scale=1.0-0.14*remaining;
    let mut action=None;

    let result=egui::Modal::new(Id::new("dk.pen.modal")).backdrop_color(Color32::TRANSPARENT)
        .frame(egui::Frame::NONE).show(ctx,|ui|{
        let (bounds,response)=ui.allocate_exact_size(screen.size(),egui::Sense::click());
        let r=(bounds.width().min(bounds.height())*0.46).min(w.radius());
        if r<1. {return;}
        let center=bounds.shrink(r).clamp(point);
        let r=r*scale;
        let p=ui.painter();
        let step=std::f32::consts::FRAC_PI_4;
        let cursor=response.interact_pointer_pos().or_else(||response.hover_pos());
        let active=cursor.and_then(|pt|{
            let delta=pt-center;
            if delta.length()>r || delta.length()<r*0.36 {return None;}
            Some((((delta.angle()-rotation)/step+2.5).floor() as i32).rem_euclid(8) as usize)
        });
        paint(p,center,r,&w,active,rotation);
        if response.clicked(){action=active.map(|i|w.slots[i]);close(ctx);}
    });
    if result.should_close(){close(ctx);}
    if let Some(tool)=action{choose(app,ctx,tool);}
}

/// Draw proximity in the same framebuffer as the editor, with no hit target.
pub fn paint_proximity(ctx:&Context,sample:i64) {
    if sample<=0{return;}
    let px=ctx.pixels_per_point().max(0.1);
    let at=pos2(((sample>>32)-1) as f32/px,((sample&0xffff_ffff)-1) as f32/px);
    let p=ctx.layer_painter(egui::LayerId::new(egui::Order::Debug,Id::new("dk.pen.proximity")));
    let edge=Color32::from_black_alpha(225);
    p.circle_filled(at,7.0,Color32::from_white_alpha(42));
    p.circle_stroke(at,7.0,Stroke::new(3.0,edge));
    p.circle_stroke(at,7.0,Stroke::new(1.45,Color32::WHITE));
    p.circle_filled(at,2.1,Color32::WHITE);
    p.circle_filled(at,1.25,Color32::BLACK);
}
