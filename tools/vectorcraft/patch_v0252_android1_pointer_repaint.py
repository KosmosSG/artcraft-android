"""Restore upstream mouse-motion repaint API in the Android clipboard fork.
Keep CursorMoved and touch repaint behavior conservative, as in the protected
Android.16 backend. The new raw device-motion API uses the upstream gate.
"""
from pathlib import Path
import argparse
import json
import shutil

CHANGES = json.loads(r'''[
  [
    "mod vc_ime_reset;",
    "mod vc_ime_reset;\nmod vc_pointer_repaint;\nuse vc_pointer_repaint::{HeldMouseButtons, pointer_move_needs_repaint};"
  ],
  [
    "    any_pointer_button_down: bool,",
    "    any_pointer_button_down: bool,\n    held_mouse_buttons: HeldMouseButtons,"
  ],
  [
    "            any_pointer_button_down: false,",
    "            any_pointer_button_down: false,\n            held_mouse_buttons: HeldMouseButtons::default(),"
  ],
  [
    "                    self.modifiers = egui::Modifiers::default();\n                }",
    "                    self.modifiers = egui::Modifiers::default();\n                    self.held_mouse_buttons.clear();\n                }"
  ],
  [
    "            WindowEvent::Destroyed => {\n                #[cfg(target_os = \"android\")]",
    "            WindowEvent::Destroyed => {\n                self.held_mouse_buttons.clear();\n                #[cfg(target_os = \"android\")]"
  ],
  [
    "    /// Returns `true` when the pointer is currently inside the window.\n    pub fn is_pointer_in_window",
    "    /// Upstream eframe's device-motion path consults this after queuing MouseMoved.\n    /// Retain redraws for held mouse buttons, touch simulation and outside-window\n    /// motion; ask egui's registered gate only for ordinary unpressed motion.\n    pub fn mouse_motion_needs_repaint(&self) -> bool {\n        self.pointer_pos_in_points.is_none_or(|pos| pointer_move_needs_repaint(\n            &self.egui_ctx, self.viewport_id,\n            self.held_mouse_buttons.any() || self.any_pointer_button_down || self.simulate_touch_screen,\n            Some(pos), pos))\n    }\n\n    /// Returns `true` when the pointer is currently inside the window.\n    pub fn is_pointer_in_window"
  ],
  [
    "    fn on_mouse_button_input(\n        &mut self,\n        state: winit::event::ElementState,\n        button: winit::event::MouseButton,\n    ) {\n",
    "    fn on_mouse_button_input(\n        &mut self,\n        state: winit::event::ElementState,\n        button: winit::event::MouseButton,\n    ) {\n        self.held_mouse_buttons.set(button, state == winit::event::ElementState::Pressed);\n"
  ],
  [
    "if !self.is_pointer_in_window() && !self.any_pointer_button_down {",
    "if !self.is_pointer_in_window() && !self.any_pointer_button_down && !self.held_mouse_buttons.any() {"
  ]
]''')

def patch(root: Path):
    path = root / "vendor/egui-winit/src/lib.rs"
    module = path.with_name("vc_pointer_repaint.rs")
    source = path.read_text()
    if module.exists():
        raise ValueError("duplicate pointer repaint helper")
    for old, new in CHANGES:
        if source.count(old) != 1:
            raise ValueError(f"pointer repaint API anchor drift: {old[:100]!r}")
        source = source.replace(old, new, 1)
    assert source.count("pub fn mouse_motion_needs_repaint(") == 1
    path.write_text(source)
    shutil.copyfile(Path(__file__).with_name("pointer_repaint_v0252.rs"), module)
    print("PASS: eframe raw mouse-motion repaint API and held-button bypass staged")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("builder", type=Path)
    patch(p.parse_args().builder)
