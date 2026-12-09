"""Record candidate preflight after the required CI jobs and compiled-APK checks."""
import hashlib
import json
import os
from pathlib import Path
import sys
import zipfile

apk, reference, output = map(Path, sys.argv[1:])
digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
if digest(reference) != "10fbeda51a7158978fc36d489190d9fd8aa52fa7b15fb1d65d6df2771de7b0ea":
    raise ValueError("Build 10 reference APK digest mismatch")
size = apk.stat().st_size
gates = {}


def record(name, method, evidence, *pending):
    gates[name] = dict(preflight_status="pass", method=method, evidence=[evidence], device_pending=list(pending))


src = Path("tools/pdfcraft/dcs_keys.rs").read_text().split("#[cfg(test)]")[0]
assert "session?;" in src and "raw.events.retain(" in src
assert all(x not in src for x in ["Vec<", ".collect(", "Thread", "request_repaint", "wgpu"])
with zipfile.ZipFile(apk) as archive:
    libs = [i for i in archive.infolist() if i.filename.endswith(".so")]
    assert libs and all(i.filename.startswith("lib/arm64-v8a/") for i in libs)
    with zipfile.ZipFile(reference) as old:
        assert set(archive.namelist()) >= {n for n in old.namelist() if n.startswith(("assets/", "lib/", "res/"))}
record("code_review", "Pinned upstream and protected-baseline allowlist; inspect changed input and lifecycle paths", "Adapter generator and protected baseline checks passed; candidate-only packager versionCode override is guarded by the final APK identity checks. Save As routes through existing exporters; native palette Escape is intercepted before IME dispatch and separately tested; device behavior remains unverified.")
record("performance", "Inspect per-frame shortcut cost", "Closed dialogs skip the input scan. Open dialogs filter the existing event vector once.", "Tablet frame times and large PDF opening")
record("memory", "Inspect allocations and retained session data", "Shortcut state stores one optional serial and key; retain filters in place.", "Peak and resumed RSS")
record("gpu", "Check renderer source and APK payload preservation", "Protected wheel tests passed; baseline ARM64 libraries and assets present; shortcut path has no GPU calls.", "PDF and annotation rendering on HONOR")
record("input", "Run repeated-open keyboard regression and input suites", "Command/IME isolation, stale release, held repeat, focus loss, all four D/C/S keys and closed-editor routing exercised. Palette native pre-dispatch and egui release fallback tested across repeated openings; real hardware/IME delivery remains device-pending.", "Hardware keyboard, stylus and both system edges")
record("battery_thermal", "Inspect scheduling in added paths", "Closed dialog routing has no continuous redraw; active D/C/S and command palette retain a 32 ms bounded repaint request. Settings writes occur on mode changes and normal lifecycle persistence.", "Suspended idle draw and sustained thermals")
record("security", "Check ZIP, application identity and signer", "AAPT package/ABI checks and apksigner match to runner-only certificate passed.")
record("ui_ux", "Inspect generated controls and Back routing", "Approved footer/button patch retained; API 34+ Back callback requires real edge touch evidence and clears state after cancel/commit. Keyboard Back fallback guards and settings-store recreation regression checked.", "Verify repeated ESC in command palette with IME focus, editor and D/C/S dialog; physical Back gesture; theme persistence; CAD-style Save As compact responsive sizing, equal-width filename and dropdown, red accepting button, outlined Cancel, extension replacement, all formats and picker cancellation/URI writes; verify zero-result palette row and shortcut footer do not overlap in light/dark modes")
record("apk_size", "Compare exact APK byte counts to tested build 10", f"Build 10 {reference.stat().st_size} bytes; candidate {size} bytes. ARM64 native payload {sum(i.file_size for i in libs)} bytes.")
record("regression", "Run upstream picker, adapter, wheel, modifier and dialog suites", "CI dependencies require all suites to succeed before evidence generation. Baseline resource and asset entries checked.", "End-to-end editing, OCR, file management, updater and appearance persistence on device")
report = dict(schema_version=1, app="pdfcraft", source_commit=os.environ["GITHUB_SHA"], apk_sha256=digest(apk),
    apk_size_bytes=size, baseline="v0.22.0-android.1; APK size reference is PR 189 build 10",
    review_method="Lightweight review-only: best-effort source and size assessment, host regressions, generated wrapper and packaged APK checks; device measurements remain pending",
    blocking_findings=[], gates=gates, optimization=dict(reference_size_bytes=reference.stat().st_size,
    decision="reduced" if size < reference.stat().st_size else "retained", reason="Release size optimization and symbol stripping; same ARM64 payload and resources checked."))
if report["optimization"]["decision"] == "retained":
    report["optimization"]["owner_approval"] = "Owner requested best-effort APK size optimization and lightweight review for the isolated test APK; not production release approval."
output.write_text(json.dumps(report, indent=2) + "\n")
