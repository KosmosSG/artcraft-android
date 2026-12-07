#!/usr/bin/env python3
"""Exact staged-source parity and host Rust scheduling boundary tests."""
from pathlib import Path
import subprocess,sys,tempfile
from prepare_v0220_android4_golden_builder import FUNCTION,patch_feedback
original=Path("tools/designcraft/dc_stylus_wheel.rs").read_text()
for old,new in (
    ("size: 75.0, opacity: 100.0","size: 60.0, opacity: 100.0"),
    ("n.clamp(75.0, 125.0)","n.clamp(60.0, 125.0)"),
    ("75.0..=125.0","60.0..=125.0"),
    ("self.size = 75.0;","self.size = 60.0;"),
    ("75–125% wheel size slider","60–125% wheel size slider"),
    ("Size: 75–125%","Size: 60–125%"),
):
    assert original.count(old)==1,old
    original=original.replace(old,new)
staged=Path(sys.argv[1]).read_text()
assert staged==patch_feedback(original)
for literal in ("const FEEDBACK_HOLD: Duration = Duration::from_millis(1900);",
    "const FEEDBACK_FADE: Duration = Duration::from_millis(500);",
    "if enabled { ctx.request_repaint_after(Duration::from_millis(100)); }",
    "ctx.request_repaint_after(Duration::from_millis(80));"):
    assert literal in staged,literal
rust="""use std::time::Duration;
const FEEDBACK_HOLD: Duration = Duration::from_millis(1900);
const FEEDBACK_FADE: Duration = Duration::from_millis(500);
"""+FUNCTION+"""
#[test] fn hold() {
    assert_eq!(feedback_repaint_delay(Duration::ZERO),Some(Duration::from_millis(1900)));
    assert_eq!(feedback_repaint_delay(Duration::from_millis(1899)),Some(Duration::from_millis(1)));
}
#[test] fn fade() {
    assert_eq!(feedback_repaint_delay(Duration::from_millis(1900)),Some(Duration::from_millis(50)));
    assert_eq!(feedback_repaint_delay(Duration::from_millis(2399)),Some(Duration::from_millis(1)));
    assert_eq!(feedback_repaint_delay(Duration::from_millis(2400)),None);
}
"""
with tempfile.TemporaryDirectory() as t:
    p=Path(t)/"feedback.rs"; p.write_text(rust)
    exe=Path(t)/"test"
    subprocess.run(["rustc","--edition","2024","--test",str(p),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print("PASS: protected wheel parity and feedback timing")
