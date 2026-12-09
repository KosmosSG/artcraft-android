#!/usr/bin/env python3
"""Android-only v0.21 runtime compatibility fixes on disposable official checkout."""
from pathlib import Path
import sys

def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("FilmCraft v0.21 source drift: " + old[:90])
    return source.replace(old, new, 1)

def patch_ime(source):
    return once(source, "self.dialog.is_some() || self.native_dialog_open()",
        'self.dialog.is_some() || self.native_dialog_open() || (cfg!(target_os = "android") && self.ui.clip_dialog.is_some())')

def patch_framework(source):
    # An unregistered non-text dock/button stop must not suppress all shortcuts.
    source = once(source, "        None => true,\n    }\n}",
        '        None => if cfg!(target_os = "android") { ctx.text_edit_focused() } else { true },\n    }\n}')
    return once(source, "    let root = RootEnv::new().mode(mode).scale(Scale::new(ctx.zoom_factor()));", '''    let root = RootEnv::new().mode(mode).scale(Scale::new(ctx.zoom_factor()));
    #[cfg(target_os = "android")]
    let root = {
        // FilmCraft uses the suite dock runtime, not egui panel visuals, for
        // these surfaces. Override only its dark-mode pins, not light mode.
        static THEME: LazyLock<Arc<craft_theme::ThemeDef>> = LazyLock::new(|| {
            use craft_theme::{ColorToken as C, Rgba};
            let mut theme = craft_theme::builtins().iter()
                .find(|theme| theme.id.as_str() == craft_theme::SUITE_DEFAULT)
                .expect("suite theme").clone();
            theme.id = craft_theme::ThemeId::parse("filmcraft.android.chrome").expect("theme id");
            for (token, gray) in [
                (C::SurfaceBackground, 29), (C::SurfaceCanvas, 23),
                (C::SurfacePanel, 29), (C::SurfaceChrome, 25),
                (C::SurfaceRaised, 37), (C::SurfaceSunken, 19),
                (C::SurfaceControl, 31), (C::LineDivider, 48),
                (C::LineBorder, 54), (C::LineFrame, 35),
                (C::StateHover, 47), (C::StatePressed, 55),
                (C::StateSelected, 49),
            ] {
                theme.pins.dark.colors.insert(token, Rgba::rgb(gray, gray, gray));
            }
            Arc::new(theme)
        });
        root.library_theme(Arc::clone(&THEME))
    };''')

def patch_keys(source):
    old = '        if crate::framework::keyboard_taken(ctx) || self.dialog == Some(Dialog::Shortcuts) || self.ui.clip_dialog.is_some() {'
    new = '''        // On Android, file chords remain available in focused editors,
        // while text undo/redo and IME composition remain local.
        #[cfg(target_os = "android")]
        if self.dialog.is_none() && self.ui.clip_dialog.is_none() && !self.native_dialog_open()
            && crate::framework::keyboard_taken(ctx)
            && !egui::Popup::is_any_open(ctx) {
            let file_bindings: Vec<_> = self.bindings.iter().filter(|(m, _, id, panel)| {
                panel.is_none() && (m.command || m.ctrl)
                    && matches!(id.as_str(), "file.save" | "file.saveAs" | "file.saveAll" | "file.open" | "file.closeProject")
            }).cloned().collect();
            let fired = ctx.input_mut(|i| file_bindings.iter().filter_map(|(m, k, id, _)| {
                consume_chord(i, *m, *k, false).then(|| id.clone())
            }).collect::<Vec<_>>());
            if !fired.is_empty() {
                self.fire_shortcuts(ctx, fired);
                return;
            }
        }
''' + old
    return once(source, old, new)

def patch_brand_tokens(source):
    # Use the already approved Fc navy/lavender palette, leave neutral surfaces and status colors alone.
    colors = {
        "accent": ("0x2f, 0x6b, 0xdf", "0x00, 0x00, 0x70"),
        "accent_hover": ("0x3f, 0x7c, 0xe8", "0x25, 0x25, 0x8f"),
        "focus": ("0x57, 0x94, 0xec", "0x9a, 0x9a, 0xdb"),
        "hot_text": ("0x40, 0x96, 0xf3", "0x9a, 0x9a, 0xdb"),
        "timecode": ("0x40, 0x96, 0xf3", "0x9a, 0x9a, 0xdb"),
        "playhead": ("0x58, 0x95, 0xec", "0x9a, 0x9a, 0xdb"),
        "track_target": ("0x26, 0x5b, 0xc1", "0x24, 0x24, 0x85"),
    }
    for token, (old, new) in colors.items():
        source = once(source, f"{token}: Color32::from_rgb({old}),",
            f'{token}: if cfg!(target_os = "android") {{ Color32::from_rgb({new}) }} else {{ Color32::from_rgb({old}) }},')
    # Lavender focus/time values need a darker tone on the light theme.
    source = once(source, "                row_selected: Color32::from_rgb(170, 200, 240),",
        """                row_selected: if cfg!(target_os = "android") { Color32::from_rgb(210, 210, 242) } else { Color32::from_rgb(170, 200, 240) },
                focus: if cfg!(target_os = "android") { Color32::from_rgb(0x36, 0x36, 0x91) } else { dark.focus },
                hot_text: if cfg!(target_os = "android") { Color32::from_rgb(0x36, 0x36, 0x91) } else { dark.hot_text },
                timecode: if cfg!(target_os = "android") { Color32::from_rgb(0x36, 0x36, 0x91) } else { dark.timecode },
                playhead: if cfg!(target_os = "android") { Color32::from_rgb(0x36, 0x36, 0x91) } else { dark.playhead },""")
    # Old default-blue highlight preference should not silently overwrite the new brand defaults.
    source = once(source, "        if let Some([r, g, b]) = highlight {",
        """        let highlight = if cfg!(target_os = "android") && highlight == Some([0x2f, 0x6b, 0xdf]) { None } else { highlight };
        if let Some([r, g, b]) = highlight {""")
    return source

def stage(root):
    if root.name != "filmcraft" or "filmcraft-builder" not in root.resolve().parts:
        raise ValueError("Only disposable FilmCraft source may be patched")
    base = root / "crates/ui-egui/src"
    jobs = [(base/"app/ime.rs", patch_ime), (base/"framework.rs", patch_framework), (base/"app/keys.rs", patch_keys), (base/"theme.rs", patch_brand_tokens)]
    changes = [(p, f(p.read_text())) for p, f in jobs]
    for p, content in changes:
        p.write_text(content)
    print("PASS: v0.21 modal IME guard and Android shortcut focus compatibility")

if __name__ == "__main__":
    stage(Path(sys.argv[1]))
