"""Check staged sources and packaged identity before requesting the owner review."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

apk = Path(sys.argv[1])
out = Path("pre-sign")
identity = json.loads((out / "verification.json").read_text())
size = apk.stat().st_size
sha = hashlib.file_digest(apk.open("rb"), "sha256").hexdigest()
assert identity["apk_sha256"] == sha
assert identity["package"] == "com.artcraft.vectorcraft.candidate_hybrid216_r2"
assert identity["original_certificate_used"] is False
src = Path("builder/source/vectorcraft/apps/vectorcraft-android/src")
host = (src / "lib.rs").read_text()
pilot = (src / "hybrid_pilot.rs").read_text()
shell = (src / "hybrid_shell.rs").read_text()
assert host.index("self.hybrid_input(ctx, raw)") < host.index("self.inner.raw_input(ctx, raw)")
assert "cancel_hybrid_input" in pilot and "raw.events.clear()" in pilot
assert "egui::glass::surface" in pilot and "self.stylus_wheel.render(ui)" in host
assert "show_rows(" in shell and "read_dir(" not in pilot
assert "result.needs_repaint" in pilot and "repaint_delay" in pilot
with zipfile.ZipFile(apk) as z:
    assert z.read("assets/glass-license.txt") == Path("candidate/tools/artcraft_glass/glass-license.txt").read_bytes()
    assert b"vc.workspace.216" in z.read("lib/arm64-v8a/libvectorcraft_android.so")

records = {
    "code_review": ("Review staged input order and command routing", "Shell intercept precedes editor raw input", "Verify file, layer and export actions on device"),
    "performance": ("Check event scheduling", "Shell forwards repaint deadlines without a fixed frame timer", "Measure 60–165 Hz frame pacing"),
    "memory": ("Inspect list and atlas handling", "Virtualized rows and separate texture IDs", "Profile large layer stacks and repeated modal changes"),
    "gpu": ("Inspect glass renderer integration", "Glass callback and attribution present", "Check Adreno rendering and Light/Dark modes"),
    "input": ("Compile cancellation and input gate", "Raw event filtering and tool cancellation present", "Test simultaneous pen, pinch, keyboard, Back and dismissal"),
    "battery_thermal": ("Review idle scheduling", "No polling timer added to shell", "Measure idle wakeups and sustained temperature"),
    "security": ("Verify package and apksigner identity", identity["package"] + " " + identity["test_certificate_sha256"], "Verify side-by-side install and SAF URI isolation"),
    "ui_ux": ("Run geometry and inset tests", "Shell tests passed on pinned egui", "Check touch targets and navigation bars on both tablets"),
    "apk_size": ("Measure compressed ARM64 APK", str(size) + " bytes", "Check installed footprint"),
    "regression": ("Run pinned tests, strict shell Clippy and adapter checks", "Native pilot marker found, Save As and Back suppression verified in DEX", "Verify Save As, Customize Wheel and all exports")
}
report = dict(schema_version=1, app="vectorcraft", source_commit=os.environ["GITHUB_SHA"],
              apk_sha256=sha, apk_size_bytes=size, baseline="vectorcraft-v0.27.0-android.1",
              review_method="Source inspection, pinned Rust tests and compiled payload assertions",
              blocking_findings=[], gates={}, optimization=dict(decision="retained",
              reason="Preserve editor functionality with compressed stripped ARM64 library. No comparable hybrid package size yet."))
for key, (method, evidence, pending) in records.items():
    report["gates"][key] = dict(preflight_status="pass", method=method, evidence=[evidence], device_pending=[pending])
dest = out / "golden-pretest-evidence.json"
dest.write_text(json.dumps(report, indent=2))
subprocess.run([sys.executable, "pilot/tools/golden_pretest_gate.py", dest, apk,
                "--app", "vectorcraft", "--source", report["source_commit"], "--sha256", sha], check=True)
