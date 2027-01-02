
// Only alter chrome in floating UI layers. Never restyle document primitives.
const PC_GLASS: epaint::TextureId = epaint::TextureId::User(u64::MAX-42);

fn pc_panel(rect: Rect, band: f32, alpha:u8) -> Shape {
    let mut mesh = epaint::Mesh::with_texture(PC_GLASS);
    mesh.add_rect_with_uv(rect,Rect::from_min_max(epaint::emath::pos2(band,0.0),epaint::emath::pos2(band+1.0,1.0)),
        epaint::Color32::from_white_alpha(alpha));
    Shape::mesh(mesh)
}


// Read once at Android startup, never on a paint or hover event.
static PC_PATH: std::sync::OnceLock<std::path::PathBuf> = std::sync::OnceLock::new();
static PC_ENABLED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// Initialize the appearance from Android private storage.
pub fn pc_load_appearance(dir: &std::path::Path) {
    let path = PC_PATH.get_or_init(||dir.join("photocraft-glass-v1"));
    PC_CLEAR.store(std::fs::read_to_string(path.with_extension("material")).map_or(true,|s|s.trim()!="regular"),std::sync::atomic::Ordering::Release);
    let mode = std::fs::read_to_string(path.with_extension("cursor")).ok()
        .and_then(|s|s.trim().parse::<u8>().ok()).filter(|v| *v < 3).unwrap_or(2);
    PC_WHEEL_STYLE.store(std::fs::read_to_string(path.with_extension("wheel-style")).ok().and_then(|s|s.trim().parse::<u8>().ok()).filter(|v|*v<=3).unwrap_or(0),std::sync::atomic::Ordering::Release);
    PC_CURSOR.store(mode,std::sync::atomic::Ordering::Release);
    PC_ENABLED.store(std::fs::read_to_string(path).map_or(false,|v|v.trim()!="off"), std::sync::atomic::Ordering::Release);
}

/// Standard is the default for new installs.
pub fn pc_glass_enabled() -> bool {
    PC_ENABLED.load(std::sync::atomic::Ordering::Acquire)
}

/// Persist atomically and apply without restarting.
pub fn pc_set_appearance(enabled:bool) -> std::io::Result<()> {
    if let Some(path) = PC_PATH.get() {
        let temp = path.with_extension("tmp");
        std::fs::write(&temp, if enabled {"on"} else {"off"})?;
        std::fs::rename(temp,path)?;
    }
    PC_ENABLED.store(enabled,std::sync::atomic::Ordering::Release);
    Ok(())
}

static PC_CLEAR: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(true);

/// The alternate high-transmission glass material.
pub fn pc_clear() -> bool { PC_CLEAR.load(std::sync::atomic::Ordering::Acquire) }

/// Keep material independent of the master switch and pen preference.
pub fn pc_set_clear(clear:bool) -> std::io::Result<()> {
    if let Some(path)=PC_PATH.get() {
        let tmp=path.with_extension("material.tmp");
        std::fs::write(&tmp,if clear {"clear"} else {"regular"})?;
        std::fs::rename(tmp,path.with_extension("material"))?;
    }
    PC_CLEAR.store(clear,std::sync::atomic::Ordering::Release);
    Ok(())
}

// Carry per-surface touch position and pressure in otherwise unused vertex RGB.
// No extra widgets or input consumption. Keep the last position through release.
fn pc_interactive(painter:&crate::Painter,rect:Rect,band:f32,new_document:bool) -> Shape {
    if !rect.is_finite() || rect.width()<=0.0 || rect.height()<=0.0 { return Shape::Noop; }
    let ctx=painter.ctx();
    let key=painter.layer_id().id.with(("pc_glass_press",band as i32));
    let touch=ctx.input(|i| if i.pointer.primary_down() {i.pointer.interact_pos()} else {None})
        .filter(|pos|rect.contains(*pos));
    let down=touch.is_some();
    let pressure=ctx.animate_bool_with_time(key,down,if down {0.180} else {0.320});
    let mut loc=crate::vec2(0.5,0.5);
    if pressure>0.0 || down {
        loc=ctx.data_mut(|data| {
            if let Some(pos)=touch {
                let delta=pos-rect.min;
                let uv=crate::vec2(delta.x/rect.width(),delta.y/rect.height());
                data.insert_temp(key,uv);
                uv
            } else { data.get_temp::<crate::Vec2>(key).unwrap_or(crate::vec2(0.5,0.5)) }
        });
    }
    let byte=|v:f32| (v.clamp(0.0,1.0)*255.0).round() as u8;
    let mut mesh=epaint::Mesh::with_texture(PC_GLASS);
    let y=if new_document {4.0} else if pc_clear(){2.0}else{0.0};
    mesh.add_rect_with_uv(rect,Rect::from_min_max(crate::pos2(band,y),crate::pos2(band+1.0,y+1.0)),
        epaint::Color32::from_rgb(byte(loc.x),byte(loc.y),byte(pressure)));
    Shape::mesh(mesh)
}

/// Glass menu or dropdown.
pub fn pc_popup(rect:Rect,dark:bool,painter:&crate::Painter)->Shape {
    pc_interactive(painter,rect,if dark {-32.0} else {-30.0},false)
}

/// Glass modal or tool window.
pub fn pc_dialog(rect:Rect,dark:bool,painter:&crate::Painter)->Shape {
    pc_interactive(painter,rect,if dark {-34.0} else {-30.0},false)
}

/// Diffused sheet with independent edge lighting for the preset browser.
pub fn pc_document(rect:Rect,dark:bool,painter:&crate::Painter)->Shape {
    pc_interactive(painter,rect,if dark {-34.0} else {-30.0},true)
}

static PC_CURSOR: std::sync::atomic::AtomicU8 = std::sync::atomic::AtomicU8::new(2);

/// Clear, Ice blue or Clear + Precision.
pub fn pc_cursor_style() -> u8 {
    PC_CURSOR.load(std::sync::atomic::Ordering::Acquire)
}

/// Store separately so the Android Save As toggle stays compatible.
pub fn pc_set_cursor_style(value:u8) -> std::io::Result<()> {
    let value = value.min(2);
    if let Some(path) = PC_PATH.get() {
        let temp = path.with_extension("cursor.tmp");
        std::fs::write(&temp,value.to_string())?;
        std::fs::rename(temp,path.with_extension("cursor"))?;
    }
    PC_CURSOR.store(value,std::sync::atomic::Ordering::Release);
    Ok(())
}

/// Compact glass disc with a fixed geometric centre.
pub fn pc_pen_lens(pos: crate::Pos2) -> Shape {
    let band = match pc_cursor_style() {0 => -44.0, 2 => -46.0, _ => -40.0};
    pc_panel(Rect::from_center_size(pos,crate::vec2(23.0,23.0)),band,255)
}

/// Dark glass dial, independent of the brush and cursor size.
pub fn pc_compass(rect:Rect) -> Shape { pc_panel(rect,-42.0,255) }

/// Restyle only the wheel editor's controls. Reuse their precise painted geometry
/// so scrolling, focus, drag values, icons and hit targets remain untouched.
pub fn pc_wheel_controls(ui:&crate::Ui, first:ShapeIdx) {
    if pc_wheel_mode()==0 { return; }
    let dark = ui.visuals().dark_mode;
    let clear = pc_wheel_mode()==2;
    fn decorate(shape:&mut Shape,dark:bool,clear:bool) {
        let (rect,round)=match shape {
            Shape::Vec(group) => { for child in group {decorate(child,dark,clear);} return; }
            Shape::Rect(f) if f.fill.a()>50 && f.rect.height()>=4.0 && f.rect.height()<42.0
                && f.rect.width()>10.0 => {
                f.fill=f.fill.gamma_multiply(if clear {0.22}else{0.38});
                (f.rect,false)
            }
            Shape::Circle(c) if c.fill.a()>50 && c.radius>=4.0 => {
                c.fill=c.fill.gamma_multiply(0.18);
                (Rect::from_center_size(c.center,crate::Vec2::splat(c.radius*2.0)),true)
            }
            _ => return,
        };
        let band = match (round,dark) {(true,true)=>-36.0,(true,false)=>-38.0,
            (false,true)=>-32.0,(false,false)=>-30.0};
        let mut mesh=epaint::Mesh::with_texture(PC_GLASS);
        let y=if clear {2.0}else{0.0};
        mesh.add_rect_with_uv(rect,Rect::from_min_max(crate::pos2(band,y),crate::pos2(band+1.0,y+1.0)),
            epaint::Color32::from_rgba_premultiplied(0,0,0,218));
        let original=std::mem::replace(shape,Shape::Noop);
        *shape=Shape::Vec(vec![Shape::mesh(mesh),original]);
    }
    let layer=ui.layer_id();
    ui.ctx().graphics_mut(|g|{
        let list=g.entry(layer);
        let end=list.next_idx().0;
        for idx in first.0..end {
            list.mutate_shape(ShapeIdx(idx),|entry|decorate(&mut entry.shape,dark,clear));
        }
    });
}

/// Restyle wide controls within the current Layer Style surface only.
pub fn pc_style_controls(painter:&crate::Painter, slot:ShapeIdx, dark:bool, popup:bool) {
    fn decorate(shape:&mut Shape,dark:bool,popup:bool) {
        match shape {
            Shape::Vec(children) => { for child in children { decorate(child,dark,popup); } }
            Shape::Rect(f) => {
                let size=f.rect.size();
                if !(14.0..=38.0).contains(&size.y) || size.x<2.0*size.y {return;}
                let c=f.fill;
                let neutral=c.r().abs_diff(c.g())<=10 && c.g().abs_diff(c.b())<=10;
                let primary=!popup && c.b().saturating_sub(c.r())>90 && size.x<=115.0 && c.a()>160;
                let outlined=c.a()==0 && f.stroke.width>0.0 && f.stroke.color.a()>100;
                if !(primary || outlined || (neutral && c.a()>150 && c.g()>28 && c.g()<235)) {return;}
                let highlight=if dark {c.g()>86} else {c.g()<195};
                let tone=if dark {255} else {0};
                let ink=|alpha| epaint::Color32::from_rgba_unmultiplied(tone,tone,tone,alpha);
                f.fill=ink(if primary {55} else if outlined {15} else if highlight {44} else {23});
                f.corner_radius=crate::CornerRadius::same(6);
                f.stroke=crate::Stroke::new(1.0,ink(if primary {145} else if outlined || highlight {86} else {49}));
            }
            _ => {}
        }
    }
    painter.ctx().graphics_mut(|g| {
        let list=g.entry(painter.layer_id());
        let end=list.next_idx().0;
        for idx in slot.0+1..end {
            list.mutate_shape(ShapeIdx(idx),|entry|decorate(&mut entry.shape,dark,popup));
        }
    });
}

static PC_WHEEL_STYLE: std::sync::atomic::AtomicU8 = std::sync::atomic::AtomicU8::new(0);
pub fn pc_wheel_mode() -> u8 {
    match PC_WHEEL_STYLE.load(std::sync::atomic::Ordering::Acquire) {
        0 if !pc_glass_enabled() => 0,
        0 if pc_clear() => 2,
        0 => 1,
        n => n - 1,
    }
}
pub fn pc_wheel_picker(ui: &mut crate::Ui) {
    let mut choice = PC_WHEEL_STYLE.load(std::sync::atomic::Ordering::Acquire);
    let old = choice;
    let labels = ["Follow panel style","Standard","Liquid Glass – Regular","Liquid Glass – Clear"];
    crate::ComboBox::from_label("Wheel style").selected_text(labels[choice as usize]).show_ui(ui, |ui| {
        for (i,label) in labels.iter().enumerate() {
            ui.selectable_value(&mut choice, i as u8, *label);
        }
    });
    if old != choice {
        if let Some(path) = PC_PATH.get() {
            let tmp = path.with_extension("wheel-style.tmp");
            if std::fs::write(&tmp,choice.to_string()).and_then(|_|std::fs::rename(tmp,path.with_extension("wheel-style"))).is_err() {
                ui.label("Could not save wheel style");
                return;
            }
        }
        PC_WHEEL_STYLE.store(choice,std::sync::atomic::Ordering::Release);
        ui.ctx().request_repaint();
    }
}
