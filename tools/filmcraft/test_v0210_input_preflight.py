#!/usr/bin/env python3
"""Preflight Android.2 generated keyboard patch: parse real source and inspect injected Java."""
import ast
from pathlib import Path

source = Path(__file__).with_name("runtime_patch_v0210.py").read_text()
tree = ast.parse(source)
compile(tree, "runtime_patch_v0210.py", "exec")
replacements = {}
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "require_once" and len(node.args) == 4:
        try:
            label = ast.literal_eval(node.args[3])
            code = ast.literal_eval(node.args[2])
        except (ValueError, TypeError):
            continue
        replacements[label] = code
dispatch = replacements["Escape release Android IME focus"]
for marker in (
    "|| event.getKeyCode() == android.view.KeyEvent.KEYCODE_CTRL_LEFT",
    "|| event.getKeyCode() == android.view.KeyEvent.KEYCODE_CTRL_RIGHT",
    "|| event.isCtrlPressed()",
    "|| (!imeWanted && !event.isSystem()))) {",
):
    assert sum(marker in line for line in dispatch.splitlines()) == 1, marker
assert "\\n" not in dispatch, "literal newline escape leaked into generated Java"
assert "fcCtrlKeys.remove(key)" in dispatch and "super.onKeyUp(key, event)" in dispatch
modal = replacements["FilmCraft modal dispatch"]
assert "fcDialogActive && !event.isSystem()" in modal
assert "fcDialogKeys.add(code)" in modal
assert "event.hasNoModifiers() && event.getRepeatCount() == 0" in modal
assert "fcCtrlKeys" in modal
raw = replacements["Isolate unsaved modal raw keyboard input"]
assert "egui::Event::Text(_) | egui::Event::Ime(_)" in raw
assert raw.index("raw.events.retain") < raw.index("self.inner.raw_input_hook(ctx, raw)")
assert "framework::install_headless(&cc.egui_ctx)" in replacements["Initialize FilmCraft shared runtime"]
print("PASS: Android.2 runtime syntax and generated keyboard/modal/host patch contract")
