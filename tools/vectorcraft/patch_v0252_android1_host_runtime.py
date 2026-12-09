"""Stage the v0.25.2 host lifecycle and SAF file-service adaptation.

Run against a disposable owner adapter and pinned VectorCraft checkout.
This is a source-level migration stage, not the full legacy patch chain.
"""
from pathlib import Path
import argparse
import json

CHANGES = json.loads(r'''[
  [
    "adapters/vectorcraft/src/lib.rs",
    "use vectorcraft_ui_egui::picks::PickRequest;\nuse vectorcraft_ui_egui::{FilePick, Inbox, Services, VectorcraftApp};",
    "use vectorcraft_ui_egui::{Inbox, Services, VectorcraftApp};\nuse craft::ui::shell::embed;\nmod android_host_v0252;\nuse android_host_v0252::AndroidHostFiles;"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "/// The picker requests in flight: their answer receivers, keyed by request id.",
    "type PickReply = Result<Vec<String>, String>;\n\n/// The picker requests in flight: their answer receivers, keyed by request id."
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "senders: Mutex<HashMap<u64, Sender<Vec<String>>>>",
    "senders: Mutex<HashMap<u64, Sender<PickReply>>>"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "sender: Sender<Vec<String>>",
    "sender: Sender<PickReply>"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "Option<Sender<Vec<String>>>",
    "Option<Sender<PickReply>>"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "/// A MIME type for an open dialog, from its first file-type filter (every file when it has none).\nfn mime_for_filters(pick: &FilePick) -> String {\n    pick.filters\n        .first()\n        .and_then(|(_, exts)| exts.first().copied())\n        .map(mime_for_extension)\n        .unwrap_or_else(|| \"*/*\".to_string())\n}\n\n",
    ""
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "/// Show `request`'s Android picker off the UI thread; the answer arrives on the receiver. `None`\n/// when this host can't (a folder picker): the request is then dropped as cancelled.\nfn start_pick(\n    state: &Arc<PickState>,\n    bridge: &AndroidFileBridge,\n    request: PickRequest,\n) -> Option<Receiver<Vec<String>>> {\n    let id = state.next_id();\n    let (tx, rx) = mpsc::channel();\n    let launch = match request {\n        PickRequest::Open(pick) => {\n            let mime = mime_for_filters(&pick);\n            state.insert(id, tx);\n            bridge.request_open(id, false, &mime)\n        }\n        PickRequest::OpenMany => {\n            state.insert(id, tx);\n            bridge.request_open(id, true, \"*/*\")\n        }\n        PickRequest::Save(pick) => {\n            let name = if pick.name.trim().is_empty() {\n                \"Untitled.svg\".to_string()\n            } else {\n                pick.name.clone()\n            };\n            let mime = mime_for_name(&name);\n            state.insert(id, tx);\n            bridge.request_save(id, &name, &mime)\n        }\n        PickRequest::Folder => return None,\n    };\n    if let Err(error) = launch {\n        state.remove(id);\n        log::error!(\"Could not start the Android file picker: {error}\");\n        return None;\n    }\n    Some(rx)\n}\n\n",
    ""
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "        let paths: Vec<String> = match status {\n            \"cancel\" => Vec::new(),\n            \"ok\" => value\n                .get(\"paths\")\n                .and_then(serde_json::Value::as_array)\n                .into_iter()\n                .flatten()\n                .filter_map(serde_json::Value::as_str)\n                .map(str::to_owned)\n                .collect(),\n            _ => {\n                log::error!(\n                    \"Android file picker failed: {}\",\n                    value\n                        .get(\"message\")\n                        .and_then(serde_json::Value::as_str)\n                        .unwrap_or(\"unknown error\")\n                );\n                Vec::new()\n            }\n        };\n        let _ = sender.send(paths);\n",
    "        let reply: PickReply = match status {\n            \"cancel\" => Ok(Vec::new()),\n            \"ok\" => Ok(value.get(\"paths\").and_then(serde_json::Value::as_array)\n                .into_iter().flatten().filter_map(serde_json::Value::as_str)\n                .map(str::to_owned).collect()),\n            _ => Err(value.get(\"message\").and_then(serde_json::Value::as_str)\n                .unwrap_or(\"Android picker failed\").to_owned()),\n        };\n        let _ = sender.send(reply);\n"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "fn services(bridge: AndroidFileBridge, state: Arc<PickState>, inbox: Inbox) -> Services {\n    let write_bridge = bridge.clone_for_services();\n    let pick_bridge = bridge.clone_for_services();\n    let pick_state = state.clone();\n    Services {\n        // Files the system asked us to open (ACTION_VIEW/ACTION_SEND) are queued here and drained\n        // by the app's own per-frame inbox, exactly like a document chosen in the picker.\n        inbox: Some(inbox),\n        // A staged document is an ordinary file in app-private storage.\n        read: Some(Box::new(|path: &str| {\n            fs::read(path).map_err(|e| format!(\"Could not read {path}: {e}\"))\n        })),\n        write: Some(Box::new(move |path: &str, bytes: &[u8]| {\n            write_mobile(&write_bridge, path, bytes)\n        })),\n        // Shown off the UI thread, so `ask` never calls these; they make the dialogs count as\n        // available (`picks::can`).\n        pick_open: Some(Box::new(|_pick: &FilePick| None)),\n        pick_save: Some(Box::new(|_pick: &FilePick| None)),\n        pick_open_multi: Some(Box::new(Vec::new)),\n        pick_folder: Some(Box::new(|| None)),\n        start_pick: Some(Box::new(move |request: PickRequest| {\n            start_pick(&pick_state, &pick_bridge, request)\n        })),\n        ..Services::default()\n    }\n}\n\n",
    "fn services(bridge: AndroidFileBridge, _state: Arc<PickState>, inbox: Inbox) -> Services {\n    let write_bridge = bridge.clone_for_services();\n    Services {\n        inbox: Some(inbox),\n        read: Some(Box::new(|path: &str| {\n            fs::read(path).map_err(|e| format!(\"Could not read {path}: {e}\"))\n        })),\n        write: Some(Box::new(move |path: &str, bytes: &[u8]| write_mobile(&write_bridge, path, bytes))),\n        exists: Some(Arc::new(|path: &str| Path::new(path).exists())),\n        ..Services::default()\n    }\n}\n\n"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "    picks: Arc<PickState>,\n    fonts: FontUiState,",
    "    picks: Arc<PickState>,\n    host_files: Arc<AndroidHostFiles>,\n    fonts: FontUiState,"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "        self.inner.logic(ctx);\n        self.persist_tick();",
    "        self.host_files.pump(ctx);\n        self.inner.tick(ctx);\n        embed::logic(ctx, || self.inner.close_decision());\n        self.persist_tick();"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "        let modal = self.inner.ui.dialog.is_some() || self.inner.ui.palette_open;",
    "        let modal = self.inner.android_dialog_open() || self.inner.ui.palette_open;"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "        classify_android_precision_scroll(raw);\n        // The long Window/Effect popup lists can receive large batched wheel\n        // steps from Android trackpads. Ease ONLY those menu deltas at ~60Hz.\n        self.menu_scroll.apply(ctx, raw);\n        self.inner.raw_input_hook(raw);",
    "        // Native callback consumer already owns precise wheel correction.\n        // Do not apply the old frame-wide classifier or popup integrator.\n        self.inner.raw_input(ctx, raw);\n        embed::before_input(ctx, |out| self.inner.frame_input(out));"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {\n",
    "    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {\n        embed::before_ui(ui.ctx(), frame);\n"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "            self.inner.ui.about = true;",
    "            if let Err(error) = self.inner.run(\"help.about\", serde_json::json!({})) {\n                log::warn!(\"About could not open: {error}\");\n            }"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "        Box::new(move |_cc| {\n            let mut app = VectorcraftApp::new(",
    "        Box::new(move |cc| {\n            let ctx = &cc.egui_ctx;\n            use craft::host::target::{Caps, ShellInfo};\n            use craft::ui::InstallSpec;\n            use craft::window::system::NoWindows;\n            // Android has one native Activity, files and worker threads, not\n            // desktop viewports, screen capture or desktop window commands.\n            let shell = ShellInfo::current().caps(Caps::FILE_SYSTEM | Caps::THREADS | Caps::SYSTEM_CURSOR);\n            let spec = InstallSpec::new(shell, Arc::new(NoWindows))\n                .app_id(vectorcraft_ui_egui::os_window::app_id());\n            embed::install(ctx, spec, &vectorcraft_ui_egui::ui_fonts()).map_err(|e| e.to_string())?;\n            let host_files = Arc::new(AndroidHostFiles::new(app_bridge.clone_for_services(), app_picks.clone()));\n            let mut app = VectorcraftApp::new("
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "            log::info!(\"VectorCraft startup diagnostic: app_constructed={}ms\", startup_instant.elapsed().as_millis());",
    "            app.host = Arc::new(app.host.with_files(host_files.clone()));\n            app.host.as_ref().clone().install(ctx);\n            app.adopt_context(ctx);\n            log::info!(\"VectorCraft startup diagnostic: app_constructed={}ms\", startup_instant.elapsed().as_millis());"
  ],
  [
    "adapters/vectorcraft/src/lib.rs",
    "                picks: app_picks.clone(),\n                fonts:",
    "                picks: app_picks.clone(),\n                host_files,\n                fonts:"
  ],
  [
    "adapters/vectorcraft/Cargo.toml",
    "[dependencies]\n",
    "[dependencies]\ncraft = { workspace = true, features = [\"ui\", \"ui-app\", \"window\"] }\n"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/lib.rs",
    "    pub(crate) fn any_dialog_open(&self) -> bool {",
    "    #[cfg(target_os = \"android\")]\n    #[doc(hidden)]\n    pub fn android_dialog_open(&self) -> bool {\n        self.any_dialog_open()\n    }\n\n    pub(crate) fn any_dialog_open(&self) -> bool {"
  ]
]''')

def patch(root: Path) -> None:
    prepared = {}
    for relative, old, new in CHANGES:
        path = root / relative
        source = prepared[path] if path in prepared else path.read_text()
        if source.count(old) != 1:
            raise ValueError(f"v0252 host source drift: {relative}: {old[:80]!r}")
        prepared[path] = source.replace(old, new, 1)
    module = root / "adapters/vectorcraft/src/android_host_v0252.rs"
    if module.exists():
        raise ValueError("duplicate v0252 host module")
    helper = Path(__file__).with_name("android_host_v0252.rs").read_text()
    for path, source in prepared.items():
        path.write_text(source)
    module.write_text(helper)
    print("PASS: staged new Craft host lifecycle and Android SAF Files transport")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("builder", type=Path)
    patch(parser.parse_args().builder)
