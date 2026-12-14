"""WordCraft v0.9.0 modal keys; retain its existing guarded save command."""
from pathlib import Path
import sys


def _one(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"WordCraft craft-ui D/C/S port: {label} anchor found {count}, expected one")
    return text.replace(old, new, 1)


def _apply_craft_ui_dcs(root):
    target = Path(root) / "crates/ui-egui/src/app/files.rs"
    source = target.read_text(encoding="utf-8")
    marker = "WC_ANDROID_CRAFT_UI_DCS_V1"
    if marker in source:
        return
    source = _one(
        source,
        "impl WordApp {\n    /// Answer the Save Changes prompt",
        """impl WordApp {
    /// WC_ANDROID_CRAFT_UI_DCS_V1: the prompt lives in craft's hosted dialog.
    /// The Android input bridge queues D/C/S in the egui context; consume the
    /// answer here, then use WordCraft's normal close guard and Save As flow.
    pub(crate) fn android_unsaved_dcs_active(&self) -> bool {
        self.closing.as_ref().is_some_and(|closing| closing.prompt.is_some())
    }

    /// Answer the Save Changes prompt""",
        "Android active-prompt query",
    )
    source = _one(
        source,
        """    pub(crate) fn pump_close_prompt(&mut self) {
        let Some((window, id)) = self.closing.as_ref().and_then(|c| c.prompt.map(|id| (c.window, id))) else { return };""",
        """    pub(crate) fn pump_close_prompt(&mut self) {
        // The Android shell captures physical D/C/S before the craft UI sees
        // them. Route the choice through the same guard as a dialog-button tap.
        let queued = self.closing.as_ref().filter(|c| c.prompt.is_some())
            .and_then(|_| self.ctx.as_ref())
            .and_then(|ctx| ctx.data_mut(|data| data.remove_temp::<u8>(
                egui::Id::new("wordcraft.unsaved.dcs")
            )));
        if let Some(answer) = queued {
            let answer = match answer {
                1 => CloseAnswer::DontSave,
                2 => CloseAnswer::Cancel,
                3 => CloseAnswer::Save,
                _ => CloseAnswer::Cancel,
            };
            if let Err(error) = self.answer_save_changes(answer) {
                self.status(error);
            }
            return;
        }
        let Some((window, id)) = self.closing.as_ref().and_then(|c| c.prompt.map(|id| (c.window, id))) else { return };""",
        "consume Android shortcut before hosted dialog result",
    )
    # Scope the three label overrides to the hosted close prompt; other
    # dialogs keep their own localized wording. Do not change the close guard.
    frame = target.with_name("frame.rs")
    frame_source = _one(
        frame.read_text(encoding="utf-8"),
        "        self.dialog_host.run(ui);",
        """        #[cfg(target_os = "android")]
        let wc_dcs = self.closing.as_ref().is_some_and(|closing| {
            closing.guard.scope() != craft::quit::CloseScope::Revert
                && closing.prompt.is_some_and(|id| {
                    self.dialog_host.open_dialogs().last().is_some_and(|dialog| dialog.id == id)
                })
        });
        #[cfg(not(target_os = "android"))]
        let wc_dcs = false;
        if wc_dcs {
            use craft::i18n::{Word, WordRows};
            use craft::ui::runtime::env::{with_env, WordsOverride};
            let rows = WordRows::new()
                .row(Word::keyed("unsaved.dontSave", "Don't Save"), "(D) Don't Save")
                .row(Word::keyed("common.cancel", "Cancel"), "(C) Cancel")
                .row(Word::keyed("unsaved.save", "Save"), "(S) Save");
            with_env(ui, |overrides| {
                overrides.words = Some(WordsOverride::Overlay(rows));
            }, |ui| self.dialog_host.run(ui));
        } else {
            self.dialog_host.run(ui);
        }""",
        "label D/C/S directly on hosted close prompt buttons",
    )
    frame.write_text(frame_source, encoding="utf-8")
    target.write_text(source, encoding="utf-8")
    print("PASS: D/C/S routes through craft hosted Save Changes dialog and native close guard")


def apply(root):
    app_files = Path(root) / "crates/ui-egui/src/app/files.rs"
    if app_files.is_file() and "pub(crate) fn pump_close_prompt" in app_files.read_text(encoding="utf-8"):
        _apply_craft_ui_dcs(root)
        return
    # Upstream v0.14.0 split the save dialog into dispatch.rs and chrome.rs.
    # Keep the shipped v0.9.0 implementation available for regression tests.
    if (Path(root) / "crates/ui-egui/src/dialogs/dispatch.rs").is_file():
        from patch_unsaved_dcs_v014 import apply as apply_v014
        return apply_v014(root)
    target = Path(root) / "crates/ui-egui/src/dialogs.rs"
    source = target.read_text()
    start = source.index('        Dialog::SaveChanges { name, message, .. } => {')
    end = source.index('        Dialog::RecipientList', start)
    old = source[start:end]
    new = old.replace('ui.button(tl!("Cancel"))', 'ui.button(format!("{} (C)", tl!("Cancel")))').replace('ui.button(tl!("Don\'t Save"))', 'ui.button(format!("{} (D)", tl!("Don\'t Save")))').replace('primary_button(ui, tl!("Save"))', 'primary_button(ui, format!("{} (S)", tl!("Save")))')
    anchor = '            let answer = if ui.input(|i| i.key_pressed(egui::Key::Escape)) {'
    replacement = '''            let queued = ui.ctx().data_mut(|data| data.remove_temp::<u8>(egui::Id::new("wordcraft.unsaved.dcs")));
            let shortcut = match queued.or_else(|| take_dcs(ui.ctx())).or_else(|| {
                ui.input(|i| {
                    if i.modifiers.any() { None }
                    else if i.key_pressed(egui::Key::D) { Some(1) }
                    else if i.key_pressed(egui::Key::C) { Some(2) }
                    else if i.key_pressed(egui::Key::S) { Some(3) }
                    else { None }
                })
            }) {
                Some(1) => Some("dontSave"), Some(2) => Some("cancel"), Some(3) => Some("save"), _ => None,
            };
            let answer = if let Some(answer) = shortcut {
                Some(answer)
            } else if ui.input(|i| i.key_pressed(egui::Key::Escape)) {'''
    if new == old or new.count(anchor) != 1: raise ValueError("WordCraft upstream dialog anchor changed")
    new = new.replace(anchor, replacement, 1)
    source = source[:start] + new + source[end:]
    target.write_text(source + HELPER + Path(__file__).with_name("dcs_tests.rs").read_text())

    # The ordinary egui Window is not modal. Install an interactive,
    # foreground backdrop *behind* Save Changes to intercept canvas touches.
    chrome = target
    chrome_source = target.read_text()
    window_anchor = '    let window = crate::window_close::window(ctx, egui::Window::new(tl!(title)).id(id).collapsible(false).resizable(false));'
    if chrome_source.count(window_anchor) != 1:
        raise ValueError("WordCraft dialog window anchor changed")
    modal_backdrop = '''    if matches!(&d, Dialog::SaveChanges { .. }) {
        // This Area precedes the dialog Window in the foreground layer:
        // background editor/ribbon input must not pass through.
        egui::Area::new(egui::Id::new("wordcraft.unsaved.modal.backdrop"))
            .order(egui::Order::Foreground)
            .fixed_pos(egui::Pos2::ZERO)
            .interactable(true)
            .show(ctx, |ui| {
                let rect = ctx.content_rect();
                ui.allocate_rect(rect, egui::Sense::click_and_drag());
                ui.painter().rect_filled(
                    rect, 0.0, egui::Color32::from_black_alpha(100),
                );
            });
    }
'''
    # Force the dialog to the same foreground order as the backdrop;
    # egui's default Window order is Middle, which lets the backdrop
    # steal every click from the Save / Don't Save / Cancel buttons.
    foreground_window = window_anchor.replace(
        '.collapsible(false).resizable(false)',
        '.collapsible(false).resizable(false).order(egui::Order::Foreground)',
    )
    patched = chrome_source.replace(window_anchor, modal_backdrop + foreground_window, 1)
    chrome.write_text(patched)

HELPER = '\n/// Consume only unmodified D/C/S presses; ignore repeats and preserve IME events.\nfn take_dcs(ctx: &egui::Context) -> Option<u8> {\n    ctx.input_mut(|i| {\n        let mut answer = None;\n        let mut consumed = false;\n        i.events.retain(|e| {\n            if let egui::Event::Key { key, pressed, repeat, modifiers, .. } = e {\n                let action = match key { egui::Key::D => 1, egui::Key::C => 2, egui::Key::S => 3, _ => 0 };\n                if action != 0 && !modifiers.any() {\n                    consumed = true;\n                    if *pressed && !*repeat && answer.is_none() { answer = Some(action); }\n                    return false;\n                }\n            }\n            true\n        });\n        if consumed {\n            i.events.retain(|e| !matches!(e, egui::Event::Text(t) if matches!(t.as_str(), "d" | "D" | "c" | "C" | "s" | "S")));\n        }\n        answer\n    })\n}\n\nimpl WordApp {\n    pub fn android_unsaved_dcs_active(&self) -> bool {\n        matches!(self.dialog, Some(Dialog::SaveChanges { .. }))\n    }\n\n    pub fn android_capture_unsaved_dcs(&self, ctx: &egui::Context) {\n        if self.android_unsaved_dcs_active() {\n            if let Some(action) = take_dcs(ctx) {\n                ctx.data_mut(|d| d.insert_temp(egui::Id::new("wordcraft.unsaved.dcs"), action));\n            }\n        }\n    }\n}\n'
if __name__ == "__main__": apply(sys.argv[1])
