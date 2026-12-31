#!/usr/bin/env python3
"""Adapt the isolated WordCraft v0.20.1 Android shell to the migrated craft UI APIs."""
from pathlib import Path
import re
import sys

def once(text: str, old: str, new: str, label: str) -> str:
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"{label}: expected one anchor, found {n}")
    return text.replace(old, new, 1)

def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: patch_wordcraft_v0201_api.py <pinned builder checkout>")
    root = Path(sys.argv[1]).resolve()
    shell = root / "lib/build-common.sh"
    s = shell.read_text(encoding="utf-8")

    old_load = '''if let Some(bytes) = persist_read(dir, "ui.json") {
        if let Some(ui) = @UI@::UiState::from_json(&bytes) {
            inner.apply_prefs(ui);
        }
    }'''
    new_load = '''if let Some(bytes) = persist_read(dir, "ui.json") {
        match serde_json::from_slice::<@UI@::prefs::Prefs>(&bytes) {
            Ok(ui) => inner.apply_prefs(ui),
            Err(error) => log::warn!("WordCraft settings: {error}"),
        }
    }'''
    s = once(s, old_load, new_load, "migrate WordCraft preference restore to prefs::Prefs")

    # The v0.20.1 host Services API deliberately no longer exposes the legacy
    # open_async/download/printers/print_native/inbox callbacks. File dialogs
    # are handled by the pinned Android rfd SAF backend instead.
    start = s.index('SAF_RECIPES = {')
    recipe_start = s.index('    "wordcraft": {', start)
    recipe_end = s.index('\n    },\n}', recipe_start) + len('\n    },')
    block = s[recipe_start:recipe_end]
    block = once(block, "pub type SafInbox = wordcraft_ui_egui::Inbox;", "pub type SafInbox = Arc<Mutex<Vec<(String, Vec<u8>)>>>;",
                 "remove retired WordCraft Inbox type")
    svc_start = block.index('"services": \'\'\'')
    svc_body_start = block.index("\n", svc_start) + 1
    svc_end = block.index("\n''',\n        \"poll\": \'\'\'", svc_body_start)
    block = block[:svc_body_start] + '''fn saf_services(_bridge: saf::Bridge, _state: Arc<SafState>, _inbox: SafInbox) -> Services {
    Services::default()
}''' + block[svc_end:]
    poll_start = block.index('"poll": \'\'\'')
    poll_body_start = block.index("\n", poll_start) + 1
    poll_end = block.index("\n'''", poll_body_start)
    block = block[:poll_body_start] + '''fn saf_poll(bridge: &saf::Bridge, state: &SafState, _inbox: &SafInbox) {
    for _ in 0..16 {
        let raw = match bridge.poll() {
            Ok(Some(raw)) => raw,
            Ok(None) => break,
            Err(error) => {
                log::error!("Could not poll the Android file picker: {error}");
                break;
            }
        };
        let value: serde_json::Value = match serde_json::from_str(&raw) {
            Ok(value) => value,
            Err(error) => {
                log::error!("Ignoring a malformed Android picker result ({error}): {raw}");
                continue;
            }
        };
        let Some(id) = value.get("id").and_then(serde_json::Value::as_u64) else { continue };
        let kind = value.get("kind").and_then(serde_json::Value::as_str).unwrap_or_default();
        let status = value.get("status").and_then(serde_json::Value::as_str).unwrap_or("error");
        let paths: Option<Vec<std::path::PathBuf>> = if status == "ok" {
            Some(saf::picker_paths(&value).into_iter().map(std::path::PathBuf::from).collect())
        } else {
            None
        };
        // A save's staged destination is written by the app itself; watch it so the write is
        // mirrored to the chosen SAF document.
        if kind == "save" {
            if let Some(ref paths) = paths {
                if let Some(path) = paths.first() {
                    state.mirror.track(id, &path.to_string_lossy());
                }
            }
        }
        rfd::artcraft_saf::deliver(id, paths);
    }
    state.mirror.sync(bridge);
}''' + block[poll_end:]
    block = once(block, "    saves: Mutex<HashMap<u64, Vec<u8>>>,", "    saves: Mutex<HashMap<u64, Vec<u8>>>,\n    mirror: saf::SaveMirror,", "track staged SAF writes")
    block = once(block, '        "activity": "WordCraftActivity",', '        "activity": "WordCraftActivity",\n        "setup": ' + repr("    let launcher_bridge = saf_bridge.clone_ref();\n    rfd::artcraft_saf::install(std::sync::Arc::new(move |id, kind| {\n        match kind {\n            rfd::artcraft_saf::Kind::Open => { launcher_bridge.request_open(id, false).ok(); }\n            rfd::artcraft_saf::Kind::Save(ref name) => { launcher_bridge.request_save(id, name).ok(); }\n            rfd::artcraft_saf::Kind::Folder => { launcher_bridge.request_folder(id).ok(); }\n        }\n    }));\n    let platform_services = saf_services(saf_bridge.clone_ref(), std::sync::Arc::clone(&saf_state), saf_inbox.clone());\n") + ',', "install the SAF request bridge")
    # Custom setup suppresses the builder's default platform_services binding.
    # Parse the actual emitted recipe, not merely the patch source.
    import ast
    # Recipe fields refer to generator constants, so validate only the setup literal.
    setup_line = next(line for line in block.splitlines() if line.startswith('        "setup": '))
    setup_code = ast.literal_eval(setup_line.split(": ", 1)[1].rstrip(","))
    assert setup_code.count("let platform_services = saf_services(") == 1
    assert setup_code.index("rfd::artcraft_saf::install") < setup_code.index("let platform_services")
    assert setup_code.endswith(chr(10))
    s = s[:recipe_start] + block + s[recipe_end:]
    s = once(s, "if re.search(r\"\\brfd::\", ui_text) else ''", "if app == 'wordcraft' or re.search(r\"\\brfd::\", ui_text) else ''", "direct Android rfd dependency")

    # The Android touch adapter now receives the optional rectangle through
    # CanvasState::canvas_rect(), not a public field.
    s = once(s, "self.inner.canvas.canvas_rect);",
             "self.inner.canvas.canvas_rect());",
             "update touch-pan canvas rectangle API")
    shell.write_text(s, encoding="utf-8")

    files = root / "source/wordcraft/crates/ui-egui/src/app/files.rs"
    f = files.read_text(encoding="utf-8")
    f = once(f, "pub(crate) fn android_unsaved_dcs_active(&self) -> bool",
             "pub fn android_unsaved_dcs_active(&self) -> bool",
             "expose Android close-prompt query to launcher crate")
    files.write_text(f, encoding="utf-8")
    print("PASS: WordCraft v0.20.1 prefs, SAF, touch-pan and D/C/S APIs adapted in isolated builder")

if __name__ == "__main__":
    main()
