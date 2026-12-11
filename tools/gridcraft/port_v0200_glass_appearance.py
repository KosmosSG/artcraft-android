#!/usr/bin/env python3
"""Candidate-only appearance and point-wheel latency overlay after the pilot.
Build #2: enhanced egui glass styling plus an isolated native HONOR material preview.
Build #5 separately stages a GPU optical backdrop pilot.
"""
from pathlib import Path
import argparse
import runpy

def once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError("Android.11 anchor drift: " + old[:100])
    return s.replace(old, new, 1)

GLASS = r'''
// GC_ANDROID_GLASS_STYLE_V1: lightweight alpha-composited dialog surfaces.
// No framebuffer readback, continuous animation, or pretend backdrop blur.
fn gc_glass_preference() -> &'static std::sync::Mutex<u8> {
    static MODE: std::sync::OnceLock<std::sync::Mutex<u8>> = std::sync::OnceLock::new();
    MODE.get_or_init(|| {
        let stored = gc_glass_path().and_then(|p| std::fs::read_to_string(p).ok())
            .and_then(|v| v.trim().parse::<u8>().ok()).filter(|v| *v <= 3);
        std::sync::Mutex::new(stored.unwrap_or(3))
    })
}
fn gc_glass_path() -> Option<std::path::PathBuf> {
    std::env::var_os("HOME").map(|p| std::path::PathBuf::from(p).join(".gridcraft-android-glass-mode"))
}
pub(crate) fn gc_glass_mode() -> u8 {
    *gc_glass_preference().lock().unwrap_or_else(|e| e.into_inner())
}
pub(crate) fn gc_set_glass_mode(mode: u8) -> bool {
    if mode > 3 { return false; }
    let Some(path) = gc_glass_path() else { return false; };
    let tmp = path.with_extension("tmp");
    if std::fs::write(&tmp, mode.to_string()).is_err() { return false; }
    if std::fs::rename(&tmp, &path).is_err() { let _ = std::fs::remove_file(tmp); return false; }
    *gc_glass_preference().lock().unwrap_or_else(|e| e.into_inner()) = mode;
    true
}

pub(crate) fn gc_effective_glass(ctx: &egui::Context) -> (u8, u8) {
    let mode = gc_glass_mode();
    if mode != 3 { return (mode, 100); }
    // Java packs mode and transparency slider. Missing/OEM-blocked settings
    // fall back to the app's liquid style, not a claim of native material.
    let state = ctx.data(|d| d.get_temp::<i32>(egui::Id::new("gc.glass.system"))).unwrap_or(2 | (100 << 8));
    (((state & 3) as u8).min(2), (((state >> 8) & 127) as u8).min(100))
}
fn gc_glass_colors(ctx: &egui::Context, dark: bool, mode: u8, amount: u8) -> (egui::Color32, egui::Color32) {
    let (r,g,b,alpha,rim) = match (dark, mode) {
        (true, 1) => (35, 38, 39, 220, egui::Color32::from_rgb(115, 125, 120)),
        (true, _) => (28, 32, 34, 165, egui::Color32::from_rgb(177, 194, 183)),
        (false, 1) => (248, 250, 249, 224, egui::Color32::from_rgb(188, 199, 192)),
        (false, _) => (247, 251, 249, 172, egui::Color32::from_rgb(210, 226, 217)),
    };
    // GC_ANDROID_GLASS_COATING_V4: do not paint a nearly opaque second
    // tint over the optical shader. Keep the previous readable fallback.
    let gpu = ctx.data(|d| d.get_temp::<bool>(egui::Id::new("gc.glass.gpu.capable"))).unwrap_or(false);
    // GC_ANDROID_GLASS_SYSTEM_MAPPING_V5: keep the OEM transparency
    // preference without covering the lens in a nearly opaque second coat.
    // 40% liquid => alpha 32 (12%), keeping the background-dependent bevel visible.
    let a = if amount == 0 || mode == 0 { 255 } else if gpu {
        let base: u16 = if mode == 2 { 8 } else { 62 };
        let range: u16 = if mode == 2 { 40 } else { 65 };
        (base + range * (100 - amount as u16) / 100) as u8
    } else {
        (alpha as u16 + (255 - alpha as u16) * (100 - amount as u16) / 100) as u8
    };
    (egui::Color32::from_rgba_unmultiplied(r,g,b,a), rim)
}
pub(crate) fn gc_glass_visuals(ctx: &egui::Context, theme: egui::Theme, v: &mut egui::Visuals) {
    let (mode, amount) = gc_effective_glass(ctx);
    let dark = theme == egui::Theme::Dark;
    let base = if dark { egui::Visuals::dark() } else { egui::Visuals::light() };
    let t = if dark { crate::theme::Tokens::dark() } else { crate::theme::Tokens::light() };
    // GC_ANDROID_GLASS_POPUPS_V2: shared popup/window styling. Keep sheet,
    // ribbon layout, selection colors and standard-mode geometry untouched.
    if mode == 0 {
        v.window_fill = t.menu_bg;
        v.window_stroke = base.window_stroke;
        v.window_corner_radius = egui::CornerRadius::same(10);
        v.menu_corner_radius = egui::CornerRadius::same(8);
        v.window_shadow = base.window_shadow;
        v.popup_shadow = egui::epaint::Shadow { offset: [0,4], blur: 16, spread: 0, color: t.shadow };
        return;
    }
    let (fill, rim) = gc_glass_colors(ctx, dark, mode, amount);
    v.window_fill = fill;
    v.window_stroke = egui::Stroke::new(if mode == 2 {0.5} else {1.0}, rim);
    v.window_corner_radius = egui::CornerRadius::same(gc_tune_radius(ctx,if mode == 2 {22} else {14}));
    v.menu_corner_radius = egui::CornerRadius::same(gc_tune_radius(ctx,if mode == 2 {18} else {12}));
    v.window_shadow = egui::epaint::Shadow { offset: [0,7], blur: 24, spread: 1, color: egui::Color32::from_black_alpha(gc_tune_shadow(ctx,if dark {100} else {55})) };
    v.popup_shadow = egui::epaint::Shadow { offset: [0,5], blur: 18, spread: 0, color: egui::Color32::from_black_alpha(gc_tune_shadow(ctx,if dark {90} else {50})) };
}
pub(crate) fn gc_refresh_glass_styles(ctx: &egui::Context) {
    let (mode, amount) = gc_effective_glass(ctx);
    let key = egui::Id::new("gc.glass.applied");
    let gpu = ctx.data(|d| d.get_temp::<bool>(egui::Id::new("gc.glass.gpu.capable"))).unwrap_or(false);
    let state = (mode, amount, gpu, gc_tune(ctx));
    if ctx.data(|d| d.get_temp::<(u8,u8,bool,[u8;10])>(key)) == Some(state) { return; }
    for theme in [egui::Theme::Dark, egui::Theme::Light] {
        let mut v = ctx.style_of(theme).visuals.clone();
        gc_glass_visuals(ctx, theme, &mut v);
        ctx.set_visuals_of(theme, v);
    }
    ctx.data_mut(|d| d.insert_temp(key, state));
    ctx.request_repaint();
}
pub(crate) fn gc_glass_frame(ctx: &egui::Context, frame: egui::Frame) -> egui::Frame {
    let (mode, amount) = gc_effective_glass(ctx);
    if mode == 0 { return frame; }
    let (fill,rim) = gc_glass_colors(ctx, ctx.theme() == egui::Theme::Dark, mode, amount);
    frame.fill(fill).stroke(egui::Stroke::new(if mode == 2 {0.5} else {1.0},rim))
        .corner_radius(egui::CornerRadius::same(gc_tune_radius(ctx,if mode == 2 {22} else {14})))
        .shadow(egui::epaint::Shadow { offset: [0,8], blur: 24, spread: 1, color: egui::Color32::from_black_alpha(gc_tune_shadow(ctx,90)) })
}


// GC_ANDROID_GLASS_TUNING_V7: renderer parameters and portable text profiles.
mod android_glass_profile;
const GC_TUNE_KEY: &str = "gc.glass.tune.v1";
fn gc_tune_path()->Option<std::path::PathBuf>{
    std::env::var_os("HOME").map(|p|std::path::PathBuf::from(p).join(".artcraft-glass-profile-v1"))
}
fn gc_tune(ctx:&egui::Context)->[u8;10] {
    let id=egui::Id::new(GC_TUNE_KEY);
    if let Some(p)=ctx.data(|d|d.get_temp::<[u8;10]>(id)){return p;}
    let p=gc_tune_path().and_then(|p|std::fs::read_to_string(p).ok())
        .and_then(|s|android_glass_profile::decode(&s)).unwrap_or(android_glass_profile::DEFAULT);
    ctx.data_mut(|d|d.insert_temp(id,p));p
}
fn gc_tune_update(ctx:&egui::Context,p:[u8;10]){
    ctx.data_mut(|d|{
        d.insert_temp(egui::Id::new(GC_TUNE_KEY),p);
        d.insert_temp(egui::Id::new("gc.glass.tune.dirty"),true);
    });
    gc_refresh_glass_styles(ctx);
    ctx.request_repaint();
}
fn gc_tune_save(ctx:&egui::Context,p:[u8;10])->bool {
    if !ctx.data(|d|d.get_temp::<bool>(egui::Id::new("gc.glass.tune.dirty"))).unwrap_or(false){return true;}
    let Some(path)=gc_tune_path() else{return false;};
    let tmp=path.with_extension("tmp");
    if std::fs::write(&tmp,android_glass_profile::encode(p)).is_err(){return false;}
    if std::fs::rename(&tmp,&path).is_err(){let _=std::fs::remove_file(tmp);return false;}
    ctx.data_mut(|d|d.insert_temp(egui::Id::new("gc.glass.tune.dirty"),false));true
}
fn gc_tune_radius(ctx:&egui::Context,base:u8)->u8{
    let p=gc_tune(ctx);
    ((base as f32)*(0.5+p[7] as f32/100.)).round().clamp(4.,36.) as u8
}
fn gc_tune_shadow(ctx:&egui::Context,base:u8)->u8{
    (base as f32*gc_tune(ctx)[8] as f32/50.).round().clamp(0.,180.) as u8
}
pub(crate) fn gc_tuning_open(ctx:&egui::Context)->bool{
    ctx.data(|d|d.get_temp::<bool>(egui::Id::new("gc.glass.tune.open"))).unwrap_or(false)
}
pub(crate) fn gc_show_glass_tuning(ctx:&egui::Context){
    if !gc_tuning_open(ctx){return;}
    let open=egui::Id::new("gc.glass.tune.open");
    let import=egui::Id::new("gc.glass.tune.import");
    let msg=egui::Id::new("gc.glass.tune.message");
    let mut p=gc_tune(ctx);
    let previous=p;
    let mut code=ctx.data(|d|d.get_temp::<String>(import)).unwrap_or_default();
    let mut message=ctx.data(|d|d.get_temp::<String>(msg)).unwrap_or_default();
    let mut close=false;
    let mut force_save=false;
    let width=(ctx.content_rect().width()-64.).clamp(240.,430.);
    let height=(ctx.content_rect().height()-155.).clamp(160.,550.);
    let modal=egui::Modal::new(egui::Id::new("gc.glass.tuning.modal"))
        .backdrop_color(egui::Color32::from_black_alpha(20))
        .frame(gc_glass_frame(ctx,egui::Frame::popup(&ctx.style_of(ctx.theme()))))
        .show(ctx,|ui|{
        ui.set_width(width);
        ui.heading("Fine-tune Liquid Glass");
        ui.small("Live preview: this panel uses your active glass material.");
        if gc_effective_glass(ctx).0==0 {ui.small("Select Liquid Glass or Frosted Glass to see optical changes.");}
        egui::ScrollArea::vertical().max_height(height).show(ui,|ui|{
            ui.horizontal_wrapped(|ui|{
                for (name,value) in [("HONOR Style",android_glass_profile::DEFAULT),("Thicker Glass",android_glass_profile::THICK_GLASS),
                    ("Crystal Clear",android_glass_profile::CRYSTAL),("Soft Frosted",android_glass_profile::SOFT)] {
                    if ui.selectable_label(p==value,name).clicked(){p=value;force_save=true;}
                }
            });
            if ![android_glass_profile::DEFAULT,android_glass_profile::THICK_GLASS,android_glass_profile::CRYSTAL,android_glass_profile::SOFT].contains(&p){ui.small("Custom profile");}
            ui.separator();
            for (i,label) in ["Refraction","Thickness","Depth","Dispersion","Frost / blur","Tint","Edge light","Corner curvature","Shadow"].iter().enumerate(){
                ui.label(*label);
                ui.add(egui::Slider::new(&mut p[i],0..=100).suffix("%"));
            }
            let mut adaptive=p[9]!=0;
            if ui.checkbox(&mut adaptive,"Adaptive backdrop colours").changed(){p[9]=if adaptive{100}else{0};}
            ui.small("Text stays theme-contrasted. Native HONOR preview has separate material settings.");
            ui.separator();
            ui.horizontal_wrapped(|ui|{
                if ui.button("Reset defaults").clicked(){p=android_glass_profile::DEFAULT;force_save=true;}
                if ui.button("Copy profile").clicked(){
                    ctx.copy_text(android_glass_profile::encode(p));
                    message="Profile sent to clipboard. Paste into an ArtCraft profile importer.".into();
                }
            });
            ui.label("Import profile code");
            ui.add(egui::TextEdit::singleline(&mut code).desired_width(width-24.).char_limit(128).hint_text("ARTCRAFT-GLASS/1:…"));
            if ui.button("Apply imported profile").clicked(){
                if let Some(value)=android_glass_profile::decode(&code){p=value;force_save=true;message="Profile applied.".into();}
                else{message="Invalid or unsupported profile. Existing settings unchanged.".into();}
            }
        });
        if !message.is_empty(){ui.small(&message);}
        ui.horizontal(|ui|{
            if ui.button("Save settings").clicked(){force_save=true;}
            if ui.button("Done").clicked(){close=true;}
        });
    });
    close |= modal.should_close();
    if previous!=p{gc_tune_update(ctx,p);}
    if force_save || close || !ctx.input(|i|i.pointer.any_down()){
        if !gc_tune_save(ctx,p){message="Unable to persist profile. Use Save settings to retry.".into();close=false;}
        else if force_save && message.is_empty(){message="Settings saved.".into();}
    }
    ctx.data_mut(|d|{d.insert_temp(import,code);d.insert_temp(msg,message);if close{d.insert_temp(open,false);}});
}

'''

MENU = r'''                    // GC_ANDROID_GLASS_PREFERENCE_V1: durable per-app appearance.
                    ui.menu_button("Glass effect", |ui| {
                        let mode = crate::gc_glass_mode();
                        for (value, title) in [(3, "Follow MagicOS"), (0, "Standard"), (1, "Frosted Glass"), (2, "Liquid Glass")] {
                            if ui.selectable_label(mode == value, title).clicked() {
                                if crate::gc_set_glass_mode(value) {
                                    ui.ctx().data_mut(|d| d.insert_temp(egui::Id::new("gc.glass.error"), false));
                                    crate::gc_refresh_glass_styles(ui.ctx());
                                }
                                else { ui.ctx().data_mut(|d| d.insert_temp(egui::Id::new("gc.glass.error"), true)); }
                            }
                        }
                        if ui.ctx().data(|d| d.get_temp::<bool>(egui::Id::new("gc.glass.error"))).unwrap_or(false) {
                            ui.small("Unable to save appearance preference.");
                        }
                        if ui.button("Fine-tune Glass…").clicked() {
                            ui.ctx().data_mut(|d|d.insert_temp(egui::Id::new("gc.glass.tune.open"),true));
                            ui.ctx().request_repaint();
                            ui.close();
                        }
                        let state = ui.ctx().data(|d| d.get_temp::<i32>(egui::Id::new("gc.glass.system"))).unwrap_or(0);
                        ui.small(if state & (1 << 16) != 0 { "HONOR material API detected (not device-verified)." } else { "HONOR material unavailable or not yet detected." });
                        if ui.button("Test native glass preview…").clicked() {
                            ui.ctx().data_mut(|d| d.insert_temp(command_id, "glass_preview".to_owned()));
                            ui.ctx().request_repaint();
                            ui.close();
                        }
                        let (effective, transparency) = crate::gc_effective_glass(ui.ctx());
                        let status = ui.ctx().data(|d| d.get_temp::<String>(egui::Id::new("gc.glass.gpu.status"))).unwrap_or_else(|| "Awaiting renderer".to_owned());
                        ui.small(format!("Effective: {} / transparency {}%", match effective {0 => "Standard",1 => "Frosted",_ => "Liquid"}, transparency));
                        ui.small(status);
                        let (coat, _) = crate::gc_glass_colors(ui.ctx(), ui.ctx().theme() == egui::Theme::Dark, effective, transparency);
                        ui.small(format!("Build #10 • surface coating {}%", (coat.a() as u16 * 100 / 255)));
                        ui.small("Backdrop adjustable lens V7; native HONOR preview is separate.");
                    });
'''

WHEEL = r'''        // GC_ANDROID_POINT_WHEEL_LOW_LATENCY_V1: the Android bridge emits smooth
        // large scroll amounts as Point deltas, with Move but no Start phase.
        // Give unmodified point events a start phase so egui does not low-pass
        // them a second time. Preserve line/page wheel and Ctrl/Shift semantics.
        let mut gc_events = Vec::with_capacity(raw.events.len());
        let mut gc_started = false;
        for event in std::mem::take(&mut raw.events) {
            if let egui::Event::MouseWheel { unit: egui::MouseWheelUnit::Point,
                phase: egui::TouchPhase::Move, source, modifiers, .. } = &event {
                if !modifiers.any() && !gc_started {
                    gc_events.push(egui::Event::MouseWheel {
                        unit: egui::MouseWheelUnit::Point, delta: egui::Vec2::ZERO,
                        phase: egui::TouchPhase::Start, source: *source, modifiers: *modifiers,
                    });
                    gc_started = true;
                }
            }
            gc_events.push(event);
        }
        raw.events = gc_events;
'''


JAVA_GLASS = r'''
    // GC_ANDROID_HONOR_GLASS_PREVIEW_V2. Runtime capability probe only.
    // No hidden API bypass, no dependency on a proprietary SDK at compile time.
    private boolean gcHasHonorGlass() {
        try {
            Class<?> mgr = Class.forName("com.hihonor.android.graphics.material.HnMaterialManager");
            Class<?> mat = Class.forName("com.hihonor.android.graphics.material.HnLiquidGlassMaterial");
            mgr.getMethod("setWindowLiquidGlassEnable", android.view.SurfaceControl.class, boolean.class, mat);
            return true;
        } catch (ReflectiveOperationException | LinkageError | SecurityException ignored) { return false; }
    }

    public int gcGlassSystemState() {
        int mode = 2;
        int slider = 100;
        try {
            android.content.ContentResolver cr = getContentResolver();
            int enabled = android.provider.Settings.System.getInt(cr, "system_current_transparent_mode", -1);
            int material = android.provider.Settings.System.getInt(cr, "transparency_material", -1);
            if (enabled == 0) mode = 0;
            else if (enabled == 1 && material == 1) mode = 1;
            slider = Math.max(0, Math.min(100, android.provider.Settings.System.getInt(cr, "transparency_value", 100)));
        } catch (RuntimeException ignored) {}
        return mode | (slider << 8) | (gcHasHonorGlass() ? (1 << 16) : 0);
    }

    public void gcShowNativeGlassPreview() {
        runOnUiThread(() -> {
            if (isFinishing() || isDestroyed()) return;
            final boolean dark = (getResources().getConfiguration().uiMode &
                android.content.res.Configuration.UI_MODE_NIGHT_MASK) == android.content.res.Configuration.UI_MODE_NIGHT_YES;
            android.widget.LinearLayout content = new android.widget.LinearLayout(this);
            content.setOrientation(android.widget.LinearLayout.VERTICAL);
            int pad = (int)(24 * getResources().getDisplayMetrics().density);
            content.setPadding(pad,pad,pad,pad);
            android.widget.TextView title = new android.widget.TextView(this);
            title.setText("MagicOS native glass preview");
            title.setTextSize(22);
            android.widget.TextView result = new android.widget.TextView(this);
            result.setTextSize(15);
            title.setTextColor(dark ? android.graphics.Color.WHITE : android.graphics.Color.BLACK);
            result.setTextColor(dark ? android.graphics.Color.WHITE : android.graphics.Color.BLACK);
            result.setText("Checking the native material on this window…");
            content.addView(title);
            content.addView(result);
            android.widget.Button close = new android.widget.Button(this);
            close.setText("Close");
            content.addView(close);
            android.app.Dialog dialog = new android.app.Dialog(this);
            dialog.setContentView(content);
            close.setOnClickListener(v -> dialog.dismiss());
            dialog.show();
            android.view.Window w = dialog.getWindow();
            if (w == null) { dialog.dismiss(); return; }
            android.graphics.drawable.GradientDrawable background = new android.graphics.drawable.GradientDrawable();
            background.setColor(dark ? 0xD025292B : 0xE5F5F8F6);
            background.setCornerRadius(pad);
            background.setStroke(Math.max(1, pad / 16), dark ? 0xFFB4C6BA : 0xFFB0C5B8);
            w.setBackgroundDrawable(background);
            w.setDimAmount(0.15f);
            w.setLayout(Math.min(getResources().getDisplayMetrics().widthPixels - pad * 2, pad * 20), -2);
            w.getDecorView().post(() -> {
                if (!dialog.isShowing()) return;
                try {
                    Class<?> mgr = Class.forName("com.hihonor.android.graphics.material.HnMaterialManager");
                    Class<?> material = Class.forName("com.hihonor.android.graphics.material.HnLiquidGlassMaterial");
                    Class<?> blurClass = Class.forName("com.hihonor.android.graphics.material.atomiceffect.BlurParamEx");
                    Object mat = material.getConstructor().newInstance();
                    Object blur = blurClass.getConstructor().newInstance();
                    blurClass.getMethod("setRadius", float.class).invoke(blur, 32f);
                    material.getMethod("setBlurParamEx", blurClass).invoke(mat, blur);
                    Object surface = mgr.getMethod("getSurfaceControl", android.view.View.class).invoke(null, w.getDecorView());
                    if (!(surface instanceof android.view.SurfaceControl) || !((android.view.SurfaceControl)surface).isValid())
                        throw new IllegalStateException("Window surface not ready");
                    mgr.getMethod("setWindowLiquidGlassEnable", android.view.SurfaceControl.class, boolean.class, material)
                        .invoke(null, surface, true, mat);
                    result.setText("HONOR window material call accepted. Inspect the backdrop visually; refraction is not yet verified.");
                    dialog.setOnDismissListener(d -> {
                        try {
                            if (((android.view.SurfaceControl)surface).isValid())
                                mgr.getMethod("setWindowLiquidGlassEnable", android.view.SurfaceControl.class, boolean.class, material)
                                    .invoke(null, surface, false, mat);
                        } catch (Exception | LinkageError ignored) {}
                    });
                } catch (Exception | LinkageError ex) {
                    if (android.os.Build.VERSION.SDK_INT >= 31) {
                        try { w.setBackgroundBlurRadius(36); } catch (RuntimeException ignored) {}
                    }
                    result.setText("HONOR material unavailable on this window. Standard Android blur requested if supported.");
                }
            });
        });
    }
'''

RUST_GLASS_POLL = r'''
        // Read small system preferences on active frames, at most once per two seconds.
        // No timer-driven repaint loop and no repeated per-frame JNI settings reads.
        if self.gc_glass_checked.is_none_or(|t| t.elapsed() >= std::time::Duration::from_secs(2)) {
            self.gc_glass_checked = Some(std::time::Instant::now());
            let state = self.vm.attach_current_thread(|env| -> jni::errors::Result<i32> {
                let raw = self.app.activity_as_ptr() as jni::sys::jobject;
                let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
                let value = env.call_method(&*activity, jni_str!("gcGlassSystemState"), jni_sig!("()I"), &[]);
                if value.is_err() { env.exception_clear(); }
                value?.i()
            });
            if let Ok(state) = state {
                let id = egui::Id::new("gc.glass.system");
                if ctx.data(|d| d.get_temp::<i32>(id)) != Some(state) {
                    ctx.data_mut(|d| d.insert_temp(id, state));
                    ctx.request_repaint();
                }
            }
        }
'''
RUST_GLASS_ACTION = r'''
                "glass_preview" => {
                    let _ = self.vm.attach_current_thread(|env| -> jni::errors::Result<()> {
                        let raw = self.app.activity_as_ptr() as jni::sys::jobject;
                        let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
                        let result = env.call_method(&*activity, jni_str!("gcShowNativeGlassPreview"), jni_sig!("()V"), &[]);
                        if result.is_err() { env.exception_clear(); }
                        result?;
                        Ok(())
                    });
                },
'''

def stage_native_glass(builder):
    addons = builder / "tools/gridcraft_android"
    java = addons / "GridCraftJavaMethods.java.inc"
    java.write_text(java.read_text() + "\n" + JAVA_GLASS)
    tools = addons / "gridcraft_tools.rs"
    s = tools.read_text()
    s = once(s, "    wheel_android_ready: bool,", "    wheel_android_ready: bool,\n    gc_glass_checked: Option<std::time::Instant>,")
    s = once(s, "            wheel_android_ready: false,", "            wheel_android_ready: false,\n            gc_glass_checked: None,")
    s = once(s, "        // GRIDCRAFT_PHOTO_WHEEL_V1 — switch pen routing", RUST_GLASS_POLL + "        // GRIDCRAFT_PHOTO_WHEEL_V1 — switch pen routing")
    s = once(s, '                "import" => self.try_action(Action::Import),', RUST_GLASS_ACTION + '                "import" => self.try_action(Action::Import),')
    tools.write_text(s)
    wheel = addons / "gridcraft_stylus_wheel.rs"
    s = wheel.read_text()
    s = once(s, "        let c = rect.center();\n        let painter = ui.painter_at(rect);\n        // Twelve soft", '''        let c = rect.center();
        let painter = ui.painter_at(rect);
        // GC_ANDROID_GLASS_WHEEL_V2: keep green active wedge, logo and geometry.
        let glass = ui.ctx().global_style().visuals.window_fill.a() < 255;
        // Twelve soft''')
    s = once(s, "15,24,20,(244.0*self.opacity_percent/100.0) as u8", "15,24,20,((if glass { 175.0 } else { 244.0 })*self.opacity_percent/100.0) as u8")
    s = once(s, "let color = color.gamma_multiply(self.opacity_percent/100.0);", "let color = color.gamma_multiply(self.opacity_percent/100.0 * if glass && !active { 0.83 } else { 1.0 });")
    wheel.write_text(s)

def stage(builder):
    root = builder / "source/gridcraft"
    runpy.run_path(str(Path(__file__).with_name("port_v0200_glass_gesture_pilot.py")))["stage"](root)
    ui = root / "crates/ui-egui/src"
    lib = ui / "lib.rs"
    lib.write_text(lib.read_text() + "\n" + GLASS)
    (ui / "android_glass_profile.rs").write_text(Path(__file__).with_name("android_glass_profile.rs").read_text())
    title = ui / "ribbon/title_bar.rs"
    title.write_text(once(title.read_text(), '                    // Touch drag selection defaults off; two-finger scrolling is untouched.', MENU + '                    // Touch drag selection defaults off; two-finger scrolling is untouched.'))
    dialog = ui / "dialogs/show.rs"
    s = dialog.read_text()
    s = once(s, '    let mut open = true;\n    let modal = egui::Modal::new', '    let frame = crate::gc_glass_frame(ctx, frame);\n    let mut open = true;\n    let modal = egui::Modal::new')
    s = once(s, '    let window = super::sort_dialog::window(window, &d.name, ctx, app.ui.language);', '''    let window = if crate::gc_glass_mode() == 0 { window } else {
        window.frame(crate::gc_glass_frame(ctx, egui::Frame::window(&ctx.style_of(ctx.theme()))))
    };
    let window = super::sort_dialog::window(window, &d.name, ctx, app.ui.language);''')
    s = once(s, 'if crate::gc_glass_mode() == 0 { window }', 'if crate::gc_effective_glass(ctx).0 == 0 { window }')
    s = once(s, '.backdrop_color(egui::Color32::from_black_alpha(145))',
             '.backdrop_color(egui::Color32::from_black_alpha(if crate::gc_effective_glass(ctx).0 == 2 { 26 } else { 110 }))')
    s = once(s, '    let field = if t.dark { egui::Color32::from_rgb(42, 42, 42) } else { egui::Color32::from_rgb(255, 255, 255) };',
        '''    let glass = crate::gc_effective_glass(ui.ctx()).0;
    let field = if glass == 0 {
        if t.dark { egui::Color32::from_rgb(42,42,42) } else { egui::Color32::WHITE }
    } else if t.dark { egui::Color32::from_rgba_unmultiplied(45,49,50,235) }
    else { egui::Color32::from_rgba_unmultiplied(255,255,255,236) };''')
    dialog.write_text(s)
    theme = ui / "theme.rs"
    theme.write_text(once(theme.read_text(), '        ctx.set_visuals_of(theme, v);',
        '        crate::gc_glass_visuals(ctx, theme, &mut v);\n        ctx.set_visuals_of(theme, v);'))
    app = ui / "app.rs"
    app.write_text(once(app.read_text(), '    pub fn ui(&mut self, ui: &mut egui::Ui) {\n        let ctx = ui.ctx().clone();',
        '    pub fn ui(&mut self, ui: &mut egui::Ui) {\n        let ctx = ui.ctx().clone();\n        crate::gc_refresh_glass_styles(&ctx);'))
    app.write_text(once(app.read_text(), '            self.run_framework_dialogs(ui);', '            self.run_framework_dialogs(ui);\n            if self.dialog.is_none() && self.message.is_none() { crate::gc_show_glass_tuning(&ctx); }'))
    stage_native_glass(builder)
    inp = ui / "app/input.rs"
    inp.write_text(once(inp.read_text(), '        ctx.options_mut(|o| o.zoom_with_keyboard = false);', '        ctx.options_mut(|o| o.zoom_with_keyboard = false);\n' + WHEEL))
    # Candidate identity only; the original production package and certificate stay untouched.
    generator = builder / "lib/android_project.py"
    g = generator.read_text().replace("com.artcraft.gridcraft.saveas10.candidate", "com.artcraft.gridcraft.glass11.candidate").replace("0.20.0-android.10-test", "0.20.0-android.11-test").replace("16782345", "16782353")
    assert "com.artcraft.gridcraft.glass11.candidate" in g and "0.20.0-android.11-test" in g
    compile(g, str(generator), "exec")
    generator.write_text(g)
    print("Android.11 candidate appearance and point-wheel sources staged; device measurements pending")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("builder", type=Path)
    stage(parser.parse_args().builder)
