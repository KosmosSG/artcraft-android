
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

/// Called by menu containers at their reserved background slot only.
pub fn pc_popup(rect:Rect, dark:bool) -> Shape {
    pc_panel(rect,if dark {-32.0} else {-30.0},255)
}

/// A steadier blur and deeper tint keep multiline copy legible over artwork.
pub fn pc_dialog(rect:Rect, dark:bool) -> Shape {
    pc_panel(rect,if dark {-34.0} else {-30.0},255)
}

/// A small optical ring. The inner opening leaves the actual stylus tip clear.
pub fn pc_pen_lens(pos: crate::Pos2) -> Shape {
    pc_panel(Rect::from_center_size(pos,crate::vec2(24.0,24.0)),-40.0,235)
}
