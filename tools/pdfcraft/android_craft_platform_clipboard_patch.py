#!/usr/bin/env python3
"""Select the JNI-backed arboard clipboard on Android, not the Unix Wayland module."""
from pathlib import Path
import os
import subprocess
import sys

# PDFCraft v0.23.2 pins craft-libs to this immutable git revision in Cargo.lock.
REV = "9888a585552d872ec94734daf064f96a0a25c41e"
cargo_home = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")).resolve()
matches = list((cargo_home / "git/checkouts").glob(f"craft-libs-*/{REV[:7]}*"))
if len(matches) != 1:
    raise SystemExit(f"Expected one fetched craft-libs checkout at {REV}; found {len(matches)}")
src = matches[0]
actual = subprocess.check_output(["git", "-C", str(src), "rev-parse", "HEAD"], text=True).strip()
if actual != REV:
    raise SystemExit(f"craft-libs checkout is {actual}, expected immutable revision {REV}")

offer_dir = src / "crates/platform/src/clipboard/offer"
mod_path = offer_dir / "mod.rs"
backend_path = src / "crates/platform/src/clipboard/backend.rs"
android_path = offer_dir / "android.rs"
if not mod_path.is_file() or not backend_path.is_file():
    raise SystemExit("craft-platform clipboard source layout changed; refusing an unreviewed patch")

mod = mod_path.read_text()
backend = backend_path.read_text()

old_unix_mod = '#[cfg(all(unix, not(target_os = "macos")))]\nmod unix;'
new_unix_mod = '#[cfg(all(unix, not(any(target_os = "macos", target_os = "android"))))]\nmod unix;\n#[cfg(target_os = "android")]\nmod android;'
old_unix_use = '#[cfg(all(unix, not(target_os = "macos")))]\nuse self::unix as platform;'
new_unix_use = '#[cfg(all(unix, not(any(target_os = "macos", target_os = "android"))))]\nuse self::unix as platform;\n#[cfg(target_os = "android")]\nuse self::android as platform;'
old_unix_has = '#[cfg(all(unix, not(target_os = "macos")))]\n    let holds = unix::offered_has;'
new_unix_has = '#[cfg(all(unix, not(any(target_os = "macos", target_os = "android"))))]\n    let holds = unix::offered_has;'
old_named_has = '#[cfg(any(windows, target_os = "macos"))]\n    let holds = named_has;'
new_named_has = '#[cfg(any(windows, target_os = "macos", target_os = "android"))]\n    let holds = named_has;'
if old_unix_mod in mod:
    if mod.count(old_unix_mod) != 1:
        raise SystemExit("unexpected Unix module declaration count")
    mod = mod.replace(old_unix_mod, new_unix_mod, 1)
elif new_unix_mod not in mod:
    raise SystemExit("Unix module declaration changed; review required")
if old_unix_use in mod:
    if mod.count(old_unix_use) != 1:
        raise SystemExit("unexpected Unix platform alias count")
    mod = mod.replace(old_unix_use, new_unix_use, 1)
elif new_unix_use not in mod:
    raise SystemExit("Unix platform alias changed; review required")
if old_unix_has in mod:
    if mod.count(old_unix_has) != 1:
        raise SystemExit("unexpected Unix clipboard has() cfg count")
    mod = mod.replace(old_unix_has, new_unix_has, 1)
elif new_unix_has not in mod:
    raise SystemExit("Unix clipboard has() cfg changed; review required")
if old_named_has in mod:
    if mod.count(old_named_has) != 1:
        raise SystemExit("unexpected named clipboard has() cfg count")
    mod = mod.replace(old_named_has, new_named_has, 1)
elif new_named_has not in mod:
    raise SystemExit("named clipboard has() cfg changed; review required")

old_named_cfg = '#[cfg(any(windows, target_os = "macos"))]\nfn named_has'
new_named_cfg = '#[cfg(any(windows, target_os = "macos", target_os = "android"))]\nfn named_has'
if old_named_cfg in mod:
    mod = mod.replace(old_named_cfg, new_named_cfg, 1)
elif new_named_cfg not in mod:
    raise SystemExit("named_has platform cfg changed; review required")

old_backend_has = '''    // vectorcraft: crates/ui-egui/src/sysclip.rs:29 SystemClipboard::has
    fn has(&mut self, mimes: &[&str]) -> bool {
        offer::has(&mut self.offer, mimes)
    }'''
new_backend_has = '''    // Android has no MIME-offer enumeration API; probe the JNI-backed text clipboard directly.
    #[cfg(target_os = "android")]
    fn has(&mut self, mimes: &[&str]) -> bool {
        mimes.iter().any(|mime| *mime == TEXT) && self.open().is_ok_and(|handle| handle.get().text().is_ok())
    }

    // vectorcraft: crates/ui-egui/src/sysclip.rs:29 SystemClipboard::has
    #[cfg(not(target_os = "android"))]
    fn has(&mut self, mimes: &[&str]) -> bool {
        offer::has(&mut self.offer, mimes)
    }'''
if old_backend_has in backend:
    if backend.count(old_backend_has) != 1:
        raise SystemExit("SystemClipboard::has implementation count changed")
    backend = backend.replace(old_backend_has, new_backend_has, 1)
elif new_backend_has not in backend:
    raise SystemExit("SystemClipboard::has implementation changed; review required")

android_source = '''//! Android clipboard offer adapter. Android has a text clipboard, not a Wayland/X11 offer list.
use super::{Plan, ClipboardError, system_error};

pub(super) struct State;

impl State {
    pub(super) fn new() -> Self { Self }
    pub(super) fn forget(&mut self) {}
}

pub(super) fn write(
    handle: &mut arboard::Clipboard,
    _state: &mut State,
    plan: &Plan<'_>,
    _owner: &[u8],
) -> Result<usize, ClipboardError> {
    // Android's JNI arboard backend supports plain text. Prefer text even when rich HTML is
    // also present: arboard's Android HTML method is intentionally a no-op.
    if let Some(text) = &plan.text {
        handle.set_text(text.text.clone()).map_err(system_error)?;
        return Ok(text.index);
    }
    if let Some(html) = &plan.html {
        handle.set_text(html.text.clone()).map_err(system_error)?;
        return Ok(html.index);
    }
    Err(ClipboardError::NoFormat)
}

pub(super) fn rtf(_state: &mut State, _limit: u64) -> Result<Option<Vec<u8>>, ClipboardError> {
    Ok(None)
}

pub(super) fn formats(_state: &mut State) -> Vec<String> {
    Vec::new()
}

pub(super) fn owns(_state: &mut State, _owner: &[u8]) -> Option<bool> {
    None
}
'''
# Keep the Android module deliberately small: no wl-clipboard-rs, x11rb, or Unix sockets.
if android_path.exists():
    if android_path.read_text() != android_source:
        raise SystemExit("existing Android clipboard adapter differs; review required")
else:
    android_path.write_text(android_source)

mod_path.write_text(mod)
backend_path.write_text(backend)
print("PASS: craft-platform selects JNI text clipboard on Android; Wayland/X11 stays desktop-only")

# PDFCraft's v0.23.2 uses the pinned craft-ui canvas for wheel, touch-derived
# pan and pinch. A dropdown that cannot consume a wheel share may otherwise
# pass it to the canvas below. Apply an Android-only, guarded patch in the
# same candidate-local Cargo checkout used by the clipboard adapter.
canvas_path = src / "crates/ui-canvas/src/canvas/mod.rs"
canvas = canvas_path.read_text()
old_canvas_wheel = '''        let wheel = cx.take_wheel();
        let wheeled = wheel.is_some();'''
new_canvas_wheel = '''        let wheel = cx.take_wheel();
        // PDFCRAFT_ANDROID_MENU_SCROLL_ISOLATION: consume only the canvas's
        // assigned share. Menu widgets retain their own wheel input, including
        // touch-derived pan, trackpad scroll and momentum. Never let a menu
        // at its scroll limit pass navigation through to the PDF underneath.
        #[cfg(target_os = "android")]
        let wheel = if crate::menu::bar::is_open(&ctx) || egui::Popup::is_any_open(&ctx) {
            motion.glide.stop();
            cx.stop_wheel_ease();
            motion.wheel_zoom.stop_if(true);
            motion.wheel = WheelNavigation::default();
            None
        } else {
            wheel
        };
        let wheeled = wheel.is_some();'''
if new_canvas_wheel in canvas:
    if canvas.count(new_canvas_wheel) != 1:
        raise SystemExit("PDFCraft menu isolation duplicated")
elif canvas.count(old_canvas_wheel) == 1:
    canvas = canvas.replace(old_canvas_wheel, new_canvas_wheel, 1)
    canvas_path.write_text(canvas)
else:
    raise SystemExit("Pinned canvas wheel dispatch changed; review menu isolation")
print("PASS: PDFCraft Android menu-open canvas wheel/pinch and momentum isolation")

# PDFCraft save prompt: explicit Android D/C/S mnemonics and visible buttons.
# Keep the shared framework's modal ownership and close guard intact.
def guarded_replace(text, before, after):
    if after in text:
        if text.count(after) != 1:
            raise SystemExit("Duplicate PDFCraft DCS patch")
        return text
    if text.count(before) != 1:
        raise SystemExit("Pinned DCS dialog anchor changed: " + before[:80])
    return text.replace(before, after, 1)

footer_path = src / "crates/ui-panels/src/sections/footer.rs"
unsaved_path = src / "crates/ui-panels/src/dialog/unsaved.rs"
footer = footer_path.read_text()
for before, after in [
    ("    stays_open: bool,\n}", "    stays_open: bool,\n    android_dcs: bool,\n}"),
    ("disabled_reason: None, tooltip: None, stays_open: false }", "disabled_reason: None, tooltip: None, stays_open: false, android_dcs: false }"),
    ("    /// A modified chord that presses the button while its dialog is the top modal", "    // PDFCRAFT_ANDROID_DCS: explicit, always-visible keyboard hints.\n    #[cfg(target_os = \"android\")]\n    pub(crate) fn android_dcs(mut self, letter: char) -> Self {\n        self.android_dcs = true;\n        self.letter = Some(letter);\n        self.label = Label::from(format!(\"({}) {}\", letter, self.label.as_str()));\n        self\n    }\n\n    /// A modified chord that presses the button while its dialog is the top modal"),
    ("DialogRole::Cancel | DialogRole::Alternate if quiet => Variant::GHOST,", "DialogRole::Cancel | DialogRole::Alternate if quiet && !button.android_dcs => Variant::GHOST,"),
    ("let letter = key.map(Chord::plain).filter(|_| lettered);", "let letter = key.map(Chord::plain).filter(|_| lettered || (button.android_dcs && chorded));"),
    ("let chords = letter.into_iter().chain(alt).chain(modified);", "let escape = (button.android_dcs && chorded && button.role == DialogRole::Cancel)\n                            .then(|| Chord::plain(Key::Escape));\n                        let chords = letter.into_iter().chain(alt).chain(modified).chain(escape);"),
]:
    footer = guarded_replace(footer, before, after)
unsaved = guarded_replace(unsaved_path.read_text(), "        let mut prompt = Prompt::new(title, message).alert().answers(buttons(&env, replies));", "        let footer = buttons(&env, replies);\n        #[cfg(target_os = \"android\")]\n        let footer = if self.document_wording && self.scope != CloseScope::Revert {\n            footer.into_iter().zip(answers.iter()).map(|(button, answer)| {\n                button.android_dcs(match answer {\n                    CloseAnswer::DontSave => 'D',\n                    CloseAnswer::Cancel => 'C',\n                    CloseAnswer::Save => 'S',\n                })\n            }).collect::<Vec<_>>()\n        } else { footer };\n        let mut prompt = Prompt::new(title, message).alert().answers(footer);")
footer_path.write_text(footer)
unsaved_path.write_text(unsaved)
print("PASS: PDFCraft Android D/C/S button hints, secondary styling, top-modal keyboard capture and Escape")


# PDFCRAFT_ANDROID_PALETTE_EMPTY_LAYOUT: the upstream virtualized list's
# zero-row placeholder can paint in a collapsed body, under Stack's footer.
# Give the Android dialog a real measured non-selectable row instead. Keep
# the native list (focus, key routing, selection, scroll) and result count.
palette_path = src / "crates/ui-patterns/src/patterns/panels/palette.rs"
palette = palette_path.read_text()
palette = guarded_replace(palette,
    "    let keys = layout(input.entries, &state.query, &folder, &texts, input.recent, suggested, input.fallback.is_some());",
    '''    let keys = layout(input.entries, &state.query, &folder, &texts, input.recent, suggested, input.fallback.is_some());
    #[cfg(target_os = "android")]
    let mut keys = keys;''')
palette = guarded_replace(palette,
    "    let rows = row_data(input.ctx, input.entries, &texts, &keys, &heading, &fallback_text, env);",
    '''    let rows = row_data(input.ctx, input.entries, &texts, &keys, &heading, &fallback_text, env);
    #[cfg(target_os = "android")]
    let mut rows = rows;
    // PDFCRAFT_ANDROID_PALETTE_EMPTY_LAYOUT
    #[cfg(target_os = "android")]
    if input.fill && keys.is_empty() {
        keys.push(Line::Heading);
        rows.push(RowData {
            label: env.resolve(&input.words.palette_empty).as_str().to_owned(),
            path: None, chord: None, enabled: false, heading: true, separator: false,
        });
        // Reserve a full row plus breathing room before the shortcut footer.
        ui.set_min_height(44.0);
    }''')
palette_path.write_text(palette)
print("PASS: Android command palette empty result uses a measured non-selectable row")


# Keep Save As's two fields vertically stacked like the EffectCraft dialog,
# using framework-managed text and Select controls (keyboard, theme, focus).
# Limit this to PDFCraft's own filename and format rows; no shared app changes.
rows_path = src / "crates/ui-patterns/src/patterns/form_dialogs/rows.rs"
rows = rows_path.read_text()
rows = guarded_replace(rows,
    "        let mut field = Field::new(self.name.clone()).id_salt(self.key).enabled(self.enabled);",
    '''        let mut field = Field::new(self.name.clone()).id_salt(self.key).enabled(self.enabled);
        // PDFCRAFT_ANDROID_SAVE_AS_STACKED_FIELDS
        #[cfg(target_os = "android")]
        if self.key == "android_pdfcraft_filename" || self.key == "android_pdfcraft_filetype" {
            field = field.layout(FieldLayout::Above).sizing(Sizing::FillWidth);
        }''')
rows_path.write_text(rows)
print("PASS: PDFCraft Save As filename and file type use stacked field layout")


# PDFCRAFT_ANDROID_SAVE_AS_CAD_STYLE: keep the native framework controls,
# but give the two Save As controls matching widths. Only this dialog's
# unique field keys and accepting footer label are affected.
rows = rows_path.read_text()
rows = guarded_replace(rows,
    '                    let mut field = TextField::new(line.name.clone(), Bind::given(value.clone())).id_salt("text");',
    '''                    let mut field = TextField::new(line.name.clone(), Bind::given(value.clone())).id_salt("text");
                    #[cfg(target_os = "android")]
                    if line.key == "android_pdfcraft_filename" {
                        field = field.sizing(Sizing::FillWidth);
                    }''')
rows = guarded_replace(rows,
    '            let mut select = Select::new(line.name.clone(), Bind::given(value.clone()), &entries);',
    '''            let mut select = Select::new(line.name.clone(), Bind::given(value.clone()), &entries);
            #[cfg(target_os = "android")]
            if line.key == "android_pdfcraft_filetype" {
                select = select.sizing(Sizing::FillWidth);
            }''')
rows_path.write_text(rows)

footer = footer_path.read_text()
footer = guarded_replace(footer,
    '                let quiet = Env::of(ui).get::<DialogButtonLook>() == DialogButtonLook::Quiet;',
    '''                let quiet = Env::of(ui).get::<DialogButtonLook>() == DialogButtonLook::Quiet;
                // This static label is set only by PDFCraft's Android Save As.
                // Preserve the framework's real Accept/Cancel roles and shortcuts.
                let pdf_save_as = cfg!(target_os = "android") && buttons.len() == 2
                    && buttons.iter().any(|b| b.role == DialogRole::Accept && b.label.as_str() == "Choose location")
                    && buttons.iter().any(|b| b.role == DialogRole::Cancel);''')
footer = guarded_replace(footer,
    '                    for at in display_order(&roles, os == Os::Windows, column) {',
    '                    for at in display_order(&roles, os == Os::Windows && !pdf_save_as, column) {')
footer = guarded_replace(footer,
    'DialogRole::Cancel | DialogRole::Alternate if quiet && !button.android_dcs => Variant::GHOST,',
    'DialogRole::Cancel | DialogRole::Alternate if quiet && !button.android_dcs && !pdf_save_as => Variant::GHOST,')
footer = guarded_replace(footer,
    '                        let mut widget = Button::new(button.label.clone()).variant(variant).enabled(button.enabled).least_width(least);',
    '''                        let mut widget = Button::new(button.label.clone()).variant(variant).enabled(button.enabled).least_width(least);
                        if pdf_save_as && button.role == DialogRole::Accept {
                            // PDFCraft brand red, shaded for readable light text.
                            widget = widget.tint(craft_theme::Rgba::rgb(184, 38, 56));
                        }''')
footer_path.write_text(footer)
print("PASS: PDFCraft CAD-style Save As equal-width fields, outlined Cancel and red Accept")
