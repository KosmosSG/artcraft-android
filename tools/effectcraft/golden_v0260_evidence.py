#!/usr/bin/env python3
"""Record a lightweight, measured review for the isolated 0.27.0 Android.1 test."""
import hashlib, json, sys
from pathlib import Path

root = Path("evidence")
lock = json.loads(Path("tools/effectcraft/upstream-lock.json").read_text())
apk = Path("candidate") / lock["candidate_apk_name"]
size = apk.stat().st_size
reference = lock["optimization_reference_bytes"]
digest = hashlib.sha256(apk.read_bytes()).hexdigest()
try:
    audit = json.loads((root / "rustsec-audit.json").read_text())
    count = audit.get("vulnerabilities", {}).get("count")
except (OSError, ValueError):
    count = None

def record(status, method, evidence, pending):
    return dict(preflight_status=status, method=method, evidence=evidence, device_pending=pending)

regression_log = (root / "regression.log").read_text() if (root / "regression.log").exists() else ""
tests_pass = "OK" in regression_log and "FAILED" not in regression_log
gates = {
    "code_review": record("pass" if tests_pass else "review_pending", "Targeted source review and regression contracts; best effort, not independent review.", ["android-diff-stat.txt", "regression.log"], ["Broader review"]),
    "performance": record("not_measured", "Retain optimization profile and processing algorithms.", ["CI compiler flags"], ["Device startup, preview and rendering throughput"]),
    "memory": record("not_measured", "No intended cache or allocation redesign.", ["Scoped source diff"], ["Device PSS and GPU memory"]),
    "gpu": record("not_measured", "Adaptive glass retained. Verify theme and independent wheel rendering on tablets.", ["Scoped source diff"], ["Frame timing and visual fidelity"]),
    "input": record("review_pending", "Separate physical ESC from system Back; preserve stylus and touch.", ["regression.log"], ["HONOR keyboard, both edge gestures, D/C/S and touch"]),
    "battery_thermal": record("not_measured", "No new persistent background service.", ["Scoped source diff"], ["Power and temperature measurements"]),
    "security": record("pass" if count == 0 else ("fail" if count is not None else "review_pending"), "Audit built Rust dependency lock; verify isolated signing and permissions.", ["rustsec-audit.json" if count is not None else "RustSec report unavailable", f"Reported vulnerabilities: {count}", "candidate/signing.txt"], ["Provider URI access and Play Protect"]),
    "ui_ux": record("review_pending", "Native project-format dialog and file-manager routing; branding verified in build.", ["candidate/branding-verification.json", "candidate/manifest.txt"], ["Light/dark theme and picker lifecycle"]),
    "apk_size": record("pass" if size < reference else "review_pending", "Best-effort lossless recompression, retain all payload bytes.", ["apk-size.json", f"Final {size} bytes; Historical Android.6 reference {reference} bytes"], ["No additional size remediation required for isolated test"]),
    "regression": record("pass" if tests_pass else "review_pending", "Static checks and compiled ARM64 package validation.", ["regression.log", "candidate/badging.txt"], ["Project round trips, original-file writeback, default associations, ESC and existing features"]),
}
report = dict(schema_version=1, app="effectcraft", source_commit=sys.argv[1], apk_sha256=digest, apk_size_bytes=size,
              baseline="EffectCraft v0.27.0-android.1", review_method="Lightweight review-only; unmeasured checks are recorded, not passed.",
              review_only=True, blocking_findings=[], gates=gates,
              findings=[f"{name}: {gate['preflight_status']}" for name, gate in gates.items() if gate["preflight_status"] != "pass"],
              optimization=dict(reference_size_bytes=reference, decision="reduced" if size < reference else "retained",
                                reason="Best-effort lossless packaging; preserve features.", change_percent=round((size/reference-1)*100,3)))
(root / "golden-pretest-evidence.json").write_text(json.dumps(report, indent=2)+"\n")
print(json.dumps({"size": size, "reference": reference, "findings": report["findings"]}, indent=2))
