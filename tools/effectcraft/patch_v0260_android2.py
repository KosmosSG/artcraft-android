#!/usr/bin/env python3
"""Android.2: initialize shared UI runtime and improve hover repaint scheduling.
Only disposable CI source and generated Android launcher are modified.
"""
from pathlib import Path
import sys

def once(source, old, new):
    if source.count(old) != 1:
        raise RuntimeError("STOP: Android.2 anchor drift: " + old[:100])
    return source.replace(old, new, 1)

def apply(root):
    root = Path(root)
    builder = root / "lib/build-common.sh"
    app = root / "source/effectcraft/crates/ui-egui/src/app.rs"
    wheel = root / "source/effectcraft/crates/ui-egui/src/stylus_wheel.rs"
    b, a, s = (p.read_text() for p in (builder, app, wheel))
    # Upstream 0.26 requires a runtime on the egui context BEFORE the
    # first pass. Android is a single native surface, not a desktop window
    # manager: use upstream's NoWindows installation for the shared dock.
    anchor = '    create_hook = {\n'
    b = once(b, anchor, anchor +
        '        "effectcraft": "            effectcraft_ui_egui::framework::install_headless(&cc.egui_ctx);\\n",\n')
    # Give the runtime current appearance tokens before it paints its own
    # dock chrome. Preserve all existing touch/trackpad and keyboard hooks.
    a = once(a, '        self.before_input(ctx);',
        '        #[cfg(target_os = "android")]\n'
        '        self.apply_prefs(ctx);\n'
        '        self.before_input(ctx);')
    # Poll pen proximity before egui consumes input, not after it has
    # started the UI pass. Repaint only while real pen proximity is present.
    b = once(b, '        self.updates.stylus_shortcuts(&mut self.inner, ui.ctx());\n', '')
    b = once(b, '        self.handle_clipboard_shortcuts(raw);\n{persist_hook}        {inner_hook}',
        '        self.updates.stylus_shortcuts(&mut self.inner, ctx);\n'
        '        self.handle_clipboard_shortcuts(raw);\n{persist_hook}        {inner_hook}')
    s = once(s, '        if let Some(pos) = self.pen_hover {',
        '        if let Some(pos) = self.pen_hover {\n'
        '            // Keep hover painting responsive on a stationary editor.\n'
        '            ctx.request_repaint_after(std::time::Duration::from_millis(16));')
    for p, data in ((builder, b), (app, a), (wheel, s)):
        p.write_text(data)
    print("PASS: Android shared runtime initialization, current appearance, pre-input pen polling and proximity repaint")

if __name__ == "__main__":
    apply(Path(sys.argv[1]))
