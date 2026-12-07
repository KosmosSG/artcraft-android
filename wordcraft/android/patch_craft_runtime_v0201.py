#!/usr/bin/env python3
"""Install the Craft runtime lifecycle in the isolated WordCraft Android shell.

Run after the v0.20.1 compatibility overlay; keep the baseline Java input bridge.
All generator edits fail closed on changed anchors.
"""
from pathlib import Path
import sys


def once(text, old, new, label):
    if text.count(old) != 1:
        raise RuntimeError(f"{label}: expected exactly one anchor, got {text.count(old)}")
    return text.replace(old, new, 1)


def transform(s):
    # The launcher now directly hosts the same Craft runtime as the desktop app.
    s = once(s, '    (staging_dir / "Cargo.toml").write_text(manifest)',
        '    if app == "wordcraft":\n'
        '        manifest = manifest.replace("[dependencies]\\n", "[dependencies]\\ncraft = { workspace = true, features = [\\"ui\\", \\"dialogs\\", \\"window\\"] }\\n", 1)\n'
        '    (staging_dir / "Cargo.toml").write_text(manifest)', "launcher craft dependency")
    s = once(s, '    app_upper = re.sub(r"[^A-Za-z0-9]", "_", app).upper()',
        '''    if app == "wordcraft":
        inner_hook = "craft::ui::shell::embed::before_input(ctx, |out| self.inner.frame_input(out));"
        inner_logic = """self.inner.logic(ctx);
        if let Some(panels) = &mut self.wc_file_panels {
            panels.pump_with(self.inner.dialog_host_mut(), Some(frame));
        }
        craft::ui::shell::embed::logic(ctx, || self.inner.close_decision());"""
        inner_ui = """craft::ui::shell::embed::before_ui(ui.ctx(), frame);
        self.inner.ui(ui);
        if let Some(panels) = &mut self.wc_file_panels {
            panels.pump_with(self.inner.dialog_host_mut(), Some(frame));
        }"""
    app_upper = re.sub(r"[^A-Za-z0-9]", "_", app).upper()''', "frame lifecycle")
    # Modify the final generated launcher (not other applications).
    old = '    (staging_dir / "src" / "lib.rs").write_text(entry)'
    new = '''    if app == "wordcraft":
        def wc_runtime_once(old, new):
            global entry
            if entry.count(old) != 1:
                raise SystemExit("WordCraft Craft runtime anchor changed: " + old)
            entry = entry.replace(old, new, 1)
        wc_runtime_once("    inner: WordApp,", "    inner: WordApp," + chr(10) + "    wc_file_panels: Option<craft::dialogs::service::FilePanels>,")
        wc_runtime_once("Self { inner, app, ime,", "Self { inner, wc_file_panels: None, app, ime,")
        wc_runtime_once("Box::new(move |_cc| Ok(Box::new(shell)))", """Box::new(move |cc| {
            let mut shell = shell;
            let ctx = &cc.egui_ctx;
            let lang = wordcraft_ui_egui::i18n::Lang::from_pref(&shell.inner.ui.language);
            let wake_ctx = ctx.clone();
            let (files, panels) = craft::dialogs::service::FileService::new(
                craft::host::Wake::new(move || wake_ctx.request_repaint()));
            let host = std::sync::Arc::new(craft::host::Host::builder(wordcraft_ui_egui::APP)
                .i18n(wordcraft_ui_egui::i18n::catalogs())
                .lang(lang.craft_lang())
                .files(std::sync::Arc::new(files))
                .build());
            shell.inner = shell.inner.with_host(host);
            shell.wc_file_panels = Some(panels);
            let caps = craft::host::target::Caps::FILE_SYSTEM
                | craft::host::target::Caps::THREADS
                | craft::host::target::Caps::SYSTEM_CURSOR;
            let spec = craft::ui::InstallSpec::new(
                craft::host::target::ShellInfo::current().caps(caps),
                std::sync::Arc::new(craft::window::system::NoWindows))
                .app_id("com.artcraft.wordcraft.candidate_v0201clean6");
            craft::ui::shell::embed::install(ctx, spec, &wordcraft_ui_egui::ui_fonts(lang))
                .map_err(|e| format!("WordCraft Android Craft runtime install: {e}"))?;
            log::info!("WC_ANDROID_CRAFT_RUNTIME_V1 installed");
            Ok(Box::new(shell))
        })""")
        if "    inner: WordApp," + chr(10) + "    wc_file_panels: Option<craft::dialogs::service::FilePanels>," not in entry:
            raise SystemExit("WordCraft generated launcher: file panel field is not on a new line")
        for marker in ("embed::before_input", "embed::before_ui", "embed::logic", "WC_ANDROID_CRAFT_RUNTIME_V1 installed", "panels.pump_with"):
            if marker not in entry:
                raise SystemExit("WordCraft Craft runtime missing: " + marker)
    (staging_dir / "src" / "lib.rs").write_text(entry)'''
    # The generator runs at module scope in a Python heredoc. Its nested helper
    # intentionally updates the module-level entry string.
    return once(s, old, new, "generated WordCraft entry")


def main():
    shell = Path(sys.argv[1]) / "lib/build-common.sh"
    result = transform(shell.read_text(encoding="utf-8"))
    shell.write_text(result, encoding="utf-8")
    print("PASS: WordCraft Craft runtime lifecycle and file host wired into isolated launcher")


if __name__ == "__main__":
    main()
