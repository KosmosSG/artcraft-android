#!/usr/bin/env python3
"""Compile and execute the actual pure Rust cadence helper and its tests."""
from pathlib import Path
import subprocess
import tempfile

wheel = Path(__file__).with_name("filmcraft_stylus_wheel.rs").read_text()
start = wheel.index("fn hover_poll_interval(")
end = wheel.index("pub struct Wheel {", start)
unit = "use std::time::Duration;\n" + wheel[start:end]
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    src = root / "hover.rs"
    src.write_text(unit)
    exe = root / "hover-tests"
    subprocess.run(["rustc", "--edition=2021", "--test", str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
capture = wheel[wheel.index("pub fn capture("):wheel.index("fn fc_logo(")]
assert capture.count("ctx.request_repaint_after(Duration::from_millis(80));") == 1
assert capture.index("Duration::from_millis(80)") < capture.index("self.poll_java(document_epoch)")
assert "self.last_hover_motion = None;" in capture
assert "if self.pen_hover != Some(pos)" in capture
assert "self.last_hover_motion = Some(Instant::now());" in capture
assert capture.index("hover_poll_interval(self.open") < capture.index("if !self.open { self.just_isolated")
assert "if button == 1 && self.enabled && !self.settings_open" in capture
assert "raw.events = filtered;" in capture
print("PASS: adaptive hover cadence, real movement, preserved startup and input isolation")
