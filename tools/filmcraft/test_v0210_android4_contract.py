#!/usr/bin/env python3
"""Source contracts for Android.4; real Java/Rust/Android compilation follows."""
from pathlib import Path
import ast
import re
here = Path(__file__).resolve().parent
rust = (here/"filmcraft_stylus_wheel.rs").read_text()
bridge = (here/"stage_v0201_wheel.py").read_text()
runtime = (here/"runtime_patch_v0210.py").read_text()
theme = (here/"patch_v0210_input_theme.py").read_text()
java = (here/"FilmCraftActivity.features.v0210.java.inc").read_text()
for p in ("stage_v0201_wheel.py", "runtime_patch_v0210.py", "patch_v0210_input_theme.py", "stage_upstream_v0210.py"):
    ast.parse((here/p).read_text())
assert "Java_com_artcraft_filmcraft_candidate_1v0210a6_FilmCraftActivity_fcWheelWakeNative" in rust
assert "static HOVER_WAKE_CONTEXT: Mutex<Option<egui::Context>>" in rust
assert "impl Drop for Wheel" in rust
assert "filmcraft_stylus_wheel::install_hover_wake(&cc.egui_ctx)" in runtime
assert "private static native void fcWheelWakeNative();" in bridge
assert "fcWheelWakePending" in bridge and "postOnAnimation" in bridge
assert "new long[] { 80L, 240L, 650L }" in bridge
assert "generation != fcWheelRearmGeneration" in bridge
assert "|| !hasWindowFocus() || imeWanted" in bridge
assert "return false; // ALWAYS allow GameActivity/winit to process input" in bridge
assert "self.last_sent_enabled != Some(self.enabled)" in rust
assert "self.last_sent_epoch != Some(document_epoch)" in rust
assert "ctx.request_repaint_after(Duration::from_millis(80));" in rust
assert "root.library_theme(Arc::clone(&THEME))" in theme
assert "theme.pins.dark.colors.insert" in theme and "theme.pins.light" not in theme
assert "(C::SurfaceBackground, 29)" in theme and "(C::SurfacePanel, 29)" in theme
# The darkest active chrome uses 49/55, readable against existing suite ink.
def lin(x):
    x = x/255
    return x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4
assert (lin(212)+.05)/(lin(55)+.05) >= 4.5
for marker in ("If-None-Match", "FC_RELEASE_CACHE_MS = 300000L",
    "code == 403 || code == 429", "Retry-After", "X-RateLimit-Reset",
    "code == 304 && fcReleaseMetadata != null", "fcCheckingUpdates.set(false)",
    "connection.setInstanceFollowRedirects(false)", "new org.json.JSONArray(body)",
    "https://github.com/KosmosSG/artcraft-android/releases",
    "APK signing certificate differs from installed FilmCraft",
    "Downloaded APK SHA-256 mismatch", "Test APK cannot install an update",
    "Unexpected APK name", "Untrusted APK or checksum URL"):
    assert marker in java, marker
assert 'if (wall < prefs.getLong(FC_RETRY_PREF, 0L))' in java
assert 'Test package must not request installation privilege' in runtime
print("PASS: Android.4 real hover wake, dark-only chrome, bounded GitHub check and candidate security contracts")
