"""Port official request-bound reset lifecycle to the pinned Android egui-winit.

Reuses the official ResetBridge and real Java restart acknowledgements.
Do not simply ignore retired_ime_resets. Retired requests must reach egui
without a synthetic completion, and the old framework temp-token writer
must not authorize undispatched requests.
"""
from pathlib import Path
import json
import argparse
import shutil

CHANGES = json.loads(r'''[
  [
    "pub mod clipboard;",
    "pub mod clipboard;\n#[cfg(target_os = \"android\")]\nmod vc_ime_reset;"
  ],
  [
    "    allow_ime: bool,\n    ime_rect_px:",
    "    allow_ime: bool,\n    #[cfg(target_os = \"android\")]\n    vc_ime_reset: vc_ime_reset::ResetBridge<winit::window::WindowId>,\n    ime_rect_px:"
  ],
  [
    "            allow_ime: false,\n            ime_rect_px:",
    "            allow_ime: false,\n            #[cfg(target_os = \"android\")]\n            vc_ime_reset: Default::default(),\n            ime_rect_px:"
  ],
  [
    "    pub fn set_allow_ime(&mut self, allow: bool) {\n        self.allow_ime = allow;\n    }",
    "    pub fn set_allow_ime(&mut self, allow: bool) {\n        #[cfg(target_os = \"android\")]\n        {\n            self.vc_take_java_ack();\n            self.vc_ime_reset.external_allowed(allow);\n            self.vc_sync_ime_slot();\n        }\n        self.allow_ime = allow;\n    }\n\n    #[cfg(target_os = \"android\")]\n    fn vc_take_java_ack(&mut self) {\n        let key = egui::Id::unique((\"vc-android-ime-ack\", self.viewport_id));\n        let ack = self.egui_ctx.data_mut(|data| data.remove_temp::<Option<egui::ImeResetId>>(key).flatten());\n        if let Some(id) = ack {\n            self.vc_ime_reset.complete_java(self.viewport_id, id);\n        }\n    }\n\n    #[cfg(target_os = \"android\")]\n    fn vc_sync_ime_slot(&self) {\n        let key = egui::Id::unique((\"vc-android-ime-reset\", self.viewport_id));\n        self.egui_ctx.data_mut(|data| {\n            if let Some(id) = self.vc_ime_reset.dispatched() {\n                data.insert_temp(key, Some(id));\n            } else {\n                data.remove_temp::<Option<egui::ImeResetId>>(key);\n            }\n        });\n    }\n\n    #[cfg(target_os = \"android\")]\n    fn vc_invalidate_ime(&mut self) {\n        self.vc_take_java_ack();\n        self.vc_ime_reset.invalidate();\n        self.vc_sync_ime_slot();\n        self.egui_ctx.request_repaint();\n    }"
  ],
  [
    "        self.egui_input.take()\n    }",
    "        #[cfg(target_os = \"android\")]\n        {\n            self.vc_take_java_ack();\n            self.vc_ime_reset.drain_retired(&mut self.egui_input.events);\n            self.vc_sync_ime_slot();\n        }\n        self.egui_input.take()\n    }"
  ],
  [
    "                self.egui_input.focused = focused;\n                if !focused {",
    "                self.egui_input.focused = focused;\n                #[cfg(target_os = \"android\")]\n                if !focused {\n                    self.vc_invalidate_ime();\n                }\n                if !focused {"
  ],
  [
    "            | WindowEvent::Destroyed\n",
    ""
  ],
  [
    "            // Things that may require repaint:\n",
    "            WindowEvent::Destroyed => {\n                #[cfg(target_os = \"android\")]\n                self.vc_invalidate_ime();\n                EventResponse { repaint: true, consumed: false }\n            }\n\n            // Things that may require repaint:\n"
  ],
  [
    "            | WindowEvent::ImeResetCompleted { .. } => EventResponse {",
    "            => EventResponse {"
  ],
  [
    "            WindowEvent::PinchGesture { delta, .. } => {",
    "            WindowEvent::ImeResetCompleted { .. } => {\n                #[cfg(target_os = \"android\")]\n                {\n                    self.vc_take_java_ack();\n                    let forwarded = self.vc_ime_reset.on_event(\n                        window.id(), self.viewport_id, event, &mut self.egui_input.events);\n                    self.vc_sync_ime_slot();\n                    EventResponse { repaint: forwarded, consumed: false }\n                }\n                #[cfg(not(target_os = \"android\"))]\n                EventResponse { repaint: false, consumed: false }\n            }\n\n            WindowEvent::PinchGesture { delta, .. } => {"
  ],
  [
    "            request_discard_reasons: _, // `egui::Context::run` handles this\n        } = platform_output;",
    "            request_discard_reasons: _, // `egui::Context::run` handles this\n            retired_ime_resets,\n        } = platform_output;\n        #[cfg(target_os = \"android\")]\n        {\n            self.vc_take_java_ack();\n            if !retired_ime_resets.is_empty() { self.egui_ctx.request_repaint(); }\n            self.vc_ime_reset.retire(retired_ime_resets);\n        }\n        #[cfg(not(target_os = \"android\"))]\n        self.egui_input.events.extend(retired_ime_resets.into_iter()\n            .map(|request_id| egui::Event::ImeResetRetired { request_id }));"
  ],
  [
    "        // VC_ANDROID10_EDITOR_RESET_FORWARD\n        // The builder's clipboard-enabled egui-winit otherwise drops the\n        // fork's request-bound IME reset (no Java vcResetIme calls at all).\n        // Only the native host confirms this opaque ID, after it actually\n        // clears the composition and rebinds its InputConnection.\n        #[cfg(target_os = \"android\")]\n        if let Some(request) = ime.as_ref().and_then(|ime| ime.reset_request) {\n            window.reset_ime_with_request(request.as_u64());\n        }\n\n",
    "        // Settled egui output is the only authority for dispatch. Never repeat\n        // an old request or report completion merely because JNI returned.\n        #[cfg(target_os = \"android\")]\n        {\n            let request = self.vc_ime_reset.prepare(\n                window.id(), self.viewport_id, ime.as_ref(), self.allow_ime);\n            self.vc_sync_ime_slot();\n            if let Some(request) = request {\n                window.reset_ime_with_request(request.as_u64());\n            }\n        }\n\n"
  ],
  [
    "    _state: &mut State,\n    actions_requested: &mut Vec<ActionRequested>,\n) {\n    for command in commands {\n        process_viewport_command(egui_ctx, window, command, info, actions_requested);",
    "    state: &mut State,\n    actions_requested: &mut Vec<ActionRequested>,\n) {\n    for command in commands {\n        #[cfg(target_os = \"android\")]\n        {\n            state.vc_take_java_ack();\n            match &command {\n                ViewportCommand::IMEAllowed(allow) => state.set_allow_ime(*allow),\n                ViewportCommand::IMEPurpose(purpose) => {\n                    state.vc_ime_reset.apply_purpose_command(&mut state.old_ime_purpose, *purpose);\n                    state.vc_sync_ime_slot();\n                }\n                _ => {}\n            }\n        }\n        #[cfg(not(target_os = \"android\"))]\n        let _ = &state;\n        process_viewport_command(egui_ctx, window, command, info, actions_requested);"
  ]
]''')

def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f"IME backend anchor: {old[:100]!r}: {s.count(old)}")
    return s.replace(old, new, 1)

def patch(root: Path):
    backend = root / "vendor/egui-winit/src/lib.rs"
    bridge = root / "adapters/vectorcraft/src/ime_bridge.rs"
    s = backend.read_text()
    for old, new in CHANGES:
        s = once(s, old, new)
    module = backend.with_name("vc_ime_reset.rs")
    if module.exists():
        raise ValueError("duplicate IME lifecycle module")
    a = bridge.read_text()
    a = once(a, "                                raw.events.push(egui::Event::ImeResetCompleted { request_id });", "                                // Backend clears its dispatched state only after the actual Java acknowledgement.\n                                let ack = egui::Id::unique((\"vc-android-ime-ack\", ctx.viewport_id()));\n                                ctx.data_mut(|data| data.insert_temp(ack, Some(request_id)));\n                                raw.events.push(egui::Event::ImeResetCompleted { request_id });")
    backend.write_text(s)
    bridge.write_text(a)
    shutil.copyfile(Path(__file__).with_name("ime_reset_v0252.rs"), module)
    assert "VC_ANDROID10_EDITOR_RESET_FORWARD" not in s
    assert s.count("window.reset_ime_with_request(request.as_u64());") == 1
    print("PASS: v0.25.2 retired/reset output and exact Java acknowledgement lifecycle staged")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("builder", type=Path)
    patch(p.parse_args().builder)
