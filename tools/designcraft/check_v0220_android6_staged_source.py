#!/usr/bin/env python3
"""Verify actual fully staged Android source immediately before invoking Cargo."""
from pathlib import Path
import sys

android = Path(sys.argv[1]).resolve()
assert android.name == "designcraft-android" and android.parents[1].name == "designcraft"
root = android.parents[1]
d = (root / "crates/ui-egui/src/dialogs.rs").read_text()
java, = (android / "java").rglob("DesignCraftActivity.java")
j = java.read_text()
for needle in [
    "dc-cad-save-as-style", "dc_save_filename::full_name",
    'let cancel = if d.id == "dcSaveAs" {',
    'ui.button(crate::rtl::widget(ui, cancel_text)).clicked()',
    'format!("{} (C)"', 'designcraft.unsaved.dcs',
    "dcFormatExpanded", "dcFormatCursor", "androidFilename",
]:
    assert needle in d, needle
assert d.count("let margin = egui::Frame::popup(ui.style()).inner_margin;") == 1
for needle in ["controller.show(WindowInsets.Type.navigationBars())", "DC_SYSTEM_EDGE_CONFIRMED",
               "dcBackgroundTask(swipe)", "dcEdgePolicy.commit()",
               "if (!confirmedEdgeSwipe)", "dcHandleEscape(event)", "dcHandleDesktopKey(event)"]:
    assert needle in j, needle
assert j.count("moveTaskToBack(true)") == 1
assert "setSystemGestureExclusionRects" not in j
assert "controller.hide(WindowInsets.Type.systemBars())" not in j
assert "0x0000_0100 | 0x0000_0002 | 0x0000_0004" not in (android / "src/lib.rs").read_text()
for path, needle in [
    ("crates/ui-egui/src/icons.rs", "dc-toolbar-hand"),
    ("crates/ui-egui/src/cursors.rs", "dc-cursor-arrow"),
    ("crates/ui-egui/src/menus/run.rs", "dc_save_filename::full_name"),
    ("vendor/android-activity/src/native_activity/mod.rs", "dc_editor_escape_capture"),
]:
    assert needle in (root / path).read_text(), path
print("PASS: fully reconstructed Android source, CAD Save As and D/C/S preservation, edge/ESC protection, filename and icon contracts verified before Cargo")
