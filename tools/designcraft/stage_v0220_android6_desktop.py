#!/usr/bin/env python3
"""DesignCraft-only UI and desktop keyboard improvements over owner-tested build 5."""
from pathlib import Path
import sys

def once(path, old, new):
    s = path.read_text()
    assert s.count(old) == 1, (str(path), old[:160], s.count(old))
    path.write_text(s.replace(old, new, 1))

def main(android):
    assert android.name == "designcraft-android"
    root = android.parents[1]
    assert root.name == "designcraft"
    d = root / "crates/ui-egui/src/dialogs.rs"
    once(d, '    crate::modal_drag::modal(ctx, host, instance).backdrop_color(egui::Color32::TRANSPARENT).show(ctx, |ui| {', '''    let backdrop = if d.id == "dcSaveAs" {
        egui::Color32::from_black_alpha(115)
    } else { egui::Color32::TRANSPARENT };
    crate::modal_drag::modal(ctx, host, instance).backdrop_color(backdrop).show(ctx, |ui| {''')
    once(d, '            "alert" => 440.0,', '            "dcSaveAs" => 360.0,\n            "alert" => 440.0,')
    once(d, '        ui.set_min_width(380.0_f32.min(width));', '''        ui.set_min_width(if d.id == "dcSaveAs" { width } else { 380.0_f32.min(width) });''')
    once(d, '        ui.set_max_width(width);\n        let title_top = ui.cursor().top();', '''        ui.set_max_width(width);
        let title_size = if d.id == "dcSaveAs" { 22.0 } else { 16.0 };
        let title_top = ui.cursor().top();''')
    for line in ['                    crate::rtl::label(ui, egui::RichText::new(title).font(semibold(16.0)));',
                 '            crate::rtl::label(ui, egui::RichText::new(title).font(semibold(16.0)));']:
        once(d, '\n'+line+'\n', '\n'+line.replace('semibold(16.0)', 'semibold(title_size)')+'\n')
    once(d, '        ui.add_space(10.0);\n        // Keep the title and action buttons', '        ui.add_space(if d.id == "dcSaveAs" { 14.0 } else { 10.0 });\n        // Keep the title and action buttons')
    once(d, '''                        ui.label("File format");
                        combo(ui, &mut d, "format", &[("designcraft", "DesignCraft (.designcraft)"), ("idml", "InDesign interchange (.idml)")]);
                        ui.add_space(8.0);
                        ui.label(if d.s("format") == "idml" { "IDML may not retain all DesignCraft features." } else { "Preserves editable DesignCraft document content." });''', '''                        ui.scope(|ui| {
                            ui.set_min_width(body_width);
                            ui.spacing_mut().interact_size.y = 30.0;
                            ui.spacing_mut().item_spacing.y = 6.0;
                            let options = [("designcraft", "DesignCraft Document (.designcraft)"),
                                           ("idml", "Adobe InDesign Markup (.idml)")];
                            let cur = d.s("format");
                            let selected = options.iter().find(|(value, _)| *value == cur)
                                .map(|(_, label)| *label).unwrap_or(options[0].1);
                            let label = ui.label(egui::RichText::new("File format").size(14.0));
                            let combo_width = (ui.available_width() - 4.0).max(1.0);
                            craft_ui::ComboBox::from_id_salt("dc_save_format_desktop")
                                .selected_text(selected).width(combo_width)
                                .show_ui(ui, |ui| {
                                    for (value, caption) in options {
                                        if ui.selectable_label(cur == value, caption).clicked() {
                                            d.fields.insert("format".into(), json!(value));
                                        }
                                    }
                                }).response.labelled_by(label.id);
                            ui.add_space(8.0);
                            let idml = d.s("format") == "idml";
                            let hint = if idml { "IDML may not retain all DesignCraft features." }
                                else { "Preserves editable document content." };
                            ui.add(egui::Label::new(egui::RichText::new(hint)
                                .color(crate::theme::Tokens::get(ui.ctx()).text_dim)).wrap());
                        });''')
    # Route common physical Ctrl chords into the official desktop keymap as
    # egui key events, rather than inventing duplicate app commands.
    vendor = root / "vendor/android-activity/src"
    policy = Path(__file__).with_name("dc_desktop_keys.rs")
    (vendor / "dc_desktop_keys.rs").write_bytes(policy.read_bytes())
    with (vendor / "lib.rs").open("a") as f:
        f.write("""
#[cfg(feature = "native-activity")]
mod dc_desktop_keys;
#[cfg(feature = "native-activity")]
static DC_DESKTOP_KEYS: std::sync::Mutex<Vec<i32>> = std::sync::Mutex::new(Vec::new());
#[cfg(feature = "native-activity")]
pub fn dc_desktop_key_capture(code: i32, meta: i32, action: i32, repeat: i32) -> bool {
    let Some(chord) = dc_desktop_keys::desktop_chord(code, meta) else { return false; };
    if action == 0 && repeat == 0 {
        if let Ok(mut keys) = DC_DESKTOP_KEYS.lock() {
            if keys.len() < 32 { keys.push(chord); }
        }
    }
    true
}
#[cfg(feature = "native-activity")]
pub fn dc_desktop_keys_take() -> Vec<i32> {
    DC_DESKTOP_KEYS.lock().map(|mut keys| std::mem::take(&mut *keys)).unwrap_or_default()
}
""")
    native = vendor / "native_activity/mod.rs"
    once(native, '                if crate::dc_editor_escape_capture(', '''                if crate::dc_desktop_key_capture(
                    unsafe { ndk_sys::AKeyEvent_getKeyCode(raw) },
                    unsafe { ndk_sys::AKeyEvent_getMetaState(raw) },
                    unsafe { ndk_sys::AKeyEvent_getAction(raw) },
                    unsafe { ndk_sys::AKeyEvent_getRepeatCount(raw) }
                ) {
                    queue.finish_event(ndk_event, true);
                    return true;
                }
                if crate::dc_editor_escape_capture(''')
    java, = (android / "java").rglob("DesignCraftActivity.java")
    once(java, '    public int dcTakeUndoAction() { return dcUndoAction.getAndSet(0); }', '''    public int dcTakeUndoAction() { return dcUndoAction.getAndSet(0); }
    private final java.util.concurrent.ConcurrentLinkedQueue<Integer> dcDesktopKeys =
        new java.util.concurrent.ConcurrentLinkedQueue<>();
    public int dcTakeDesktopKey() {
        Integer key = dcDesktopKeys.poll();
        return key == null ? 0 : key;
    }
    private boolean dcHandleDesktopKey(KeyEvent event) {
        if (event == null || !event.isCtrlPressed() || event.isMetaPressed()) return false;
        int key = event.getKeyCode();
        boolean shift = event.isShiftPressed(), alt = event.isAltPressed();
        if (key == KeyEvent.KEYCODE_S) {
            if (shift && alt) return false;
        } else if (key == KeyEvent.KEYCODE_Z) {
            if (!shift || alt) return false;
        } else if (key == KeyEvent.KEYCODE_N || key == KeyEvent.KEYCODE_O
                || key == KeyEvent.KEYCODE_E || key == KeyEvent.KEYCODE_F
                || key == KeyEvent.KEYCODE_P) {
            if (shift || alt) return false;
        } else return false;
        if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0
                && dcDesktopKeys.size() < 32) {
            dcDesktopKeys.offer(key | (shift ? 256 : 0) | (alt ? 512 : 0));
        }
        return true;
    }''')
    once(java, '        if (dcHandleEscape(event)) return true;', '        if (dcHandleEscape(event)) return true;\n        if (dcHandleDesktopKey(event)) return true;')
    host = android / "src/lib.rs"
    once(host, '        pub fn dc_undo_action(&self) -> Result<i32, String> {', '''        pub fn dc_desktop_key(&self) -> Result<i32, String> {
            self.vm.attach_current_thread(|env| -> jni::errors::Result<i32> {
                let ptr = self.app.activity_as_ptr() as jni::sys::jobject;
                let activity = unsafe { env.as_cast_raw::<JObject>(&ptr)? };
                env.call_method(&*activity, jni_str!("dcTakeDesktopKey"),
                    jni_sig!("()I"), &[])?.i()
            }).map_err(|e| e.to_string())
        }
        pub fn dc_undo_action(&self) -> Result<i32, String> {''')
    wrapper = android / "src/v016_android.rs"
    once(wrapper, '    let native_escape = android_activity::dc_editor_escape_take();', '''    // Drain Java/native keyboard paths into the upstream configurable keymap.
    // Dialogs, text fields and clipboard keep their existing focus policy.
    let mut chords = android_activity::dc_desktop_keys_take();
    for _ in 0..32 {
        match bridge.dc_desktop_key() {
            Ok(key) if key != 0 => chords.push(key),
            _ => break,
        }
    }
    for chord in chords {
        let key = match chord & 255 {
            42 => egui::Key::N, 43 => egui::Key::O, 47 => egui::Key::S,
            33 => egui::Key::E, 34 => egui::Key::F, 44 => egui::Key::P,
            54 => egui::Key::Z, _ => continue,
        };
        let modifiers = egui::Modifiers { ctrl: true, command: true,
            shift: chord & 256 != 0, alt: chord & 512 != 0, ..Default::default() };
        if raw.events.iter().any(|e| matches!(e, egui::Event::Key {
            key: k, pressed: true, modifiers: m, ..
        } if *k == key && (m.ctrl || m.command) && m.shift == modifiers.shift && m.alt == modifiers.alt)) {
            continue;
        }
        raw.events.push(egui::Event::Key { key, physical_key: Some(key), pressed: true,
            repeat: false, modifiers });
        raw.events.push(egui::Event::Key { key, physical_key: Some(key), pressed: false,
            repeat: false, modifiers });
    }
    let native_escape = android_activity::dc_editor_escape_take();''')
    assert "dcBackgroundTask(swipe)" in java.read_text()
    assert "if (!confirmedEdgeSwipe)" in java.read_text()
    print("PASS: FilmCraft-inspired Save As and hardware desktop chord routing staged; approved gesture policy preserved")

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
