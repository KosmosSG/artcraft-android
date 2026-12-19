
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
    PC_CLEAR.store(std::fs::read_to_string(path.with_extension("material")).is_ok_and(|s|s.trim()=="clear"),std::sync::atomic::Ordering::Release);
    let mode = std::fs::read_to_string(path.with_extension("cursor")).ok()
        .and_then(|s|s.trim().parse::<u8>().ok()).filter(|v| *v < 3).unwrap_or(2);
    PC_CURSOR.store(mode,std::sync::atomic::Ordering::Release);
    PC_ENABLED.store(std::fs::read_to_string(path).is_ok_and(|v|v.trim()=="on"), std::sync::atomic::Ordering::Release);
}

/// Classic is the default for new installs.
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

static PC_CLEAR: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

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
fn pc_interactive(painter:&crate::Painter,rect:Rect,band:f32) -> Shape {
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
    let y=if pc_clear(){2.0}else{0.0};
    mesh.add_rect_with_uv(rect,Rect::from_min_max(crate::pos2(band,y),crate::pos2(band+1.0,y+1.0)),
        epaint::Color32::from_rgb(byte(loc.x),byte(loc.y),byte(pressure)));
    Shape::mesh(mesh)
}

/// Glass menu or dropdown.
pub fn pc_popup(rect:Rect,dark:bool,painter:&crate::Painter)->Shape {
    pc_interactive(painter,rect,if dark {-32.0} else {-30.0})
}

/// Glass modal or tool window.
pub fn pc_dialog(rect:Rect,dark:bool,painter:&crate::Painter)->Shape {
    pc_interactive(painter,rect,if dark {-34.0} else {-30.0})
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
    pc_panel(Rect::from_center_size(pos,crate::vec2(20.0,20.0)),band,255)
}

/// Dark glass dial, independent of the brush and cursor size.
pub fn pc_compass(rect:Rect) -> Shape { pc_panel(rect,-42.0,255) }
