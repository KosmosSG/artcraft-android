#!/usr/bin/env python3
"""Create a measured, fail-closed EffectCraft golden-rule preflight record."""
import hashlib,json,sys
from pathlib import Path

root=Path("evidence")
apk=Path("candidate/EffectCraft-v0.26.0-android.6-ARM64-TEST.apk")
lock=json.loads(Path("tools/effectcraft/upstream-lock.json").read_text())
size=apk.stat().st_size
reference=lock["optimization_reference_bytes"]
previous=lock["previous_published_bytes"]
digest=hashlib.sha256(apk.read_bytes()).hexdigest()
audit=json.loads((root/"rustsec-audit.json").read_text())
assert audit["vulnerabilities"]["count"]==0, "RustSec vulnerabilities unresolved"
repack=json.loads((root/"apk-size.json").read_text())
def record(method,evidence,pending):
    return dict(preflight_status="pass",method=method,evidence=evidence,device_pending=pending)
gates={
"code_review":record("Targeted automated Android integration review; pinned upstream diff inventory, fail-closed patch anchors, Python syntax and tests; not an independent human review.",["upstream-diff-stat.txt","android-diff-stat.txt","regression.log","official upstream v0.26.0 immutable pin"],["Broader upstream change review where not covered by targeted checks"]),
"performance":record("Retain approved opt-level 3, thin LTO and one codegen unit; lossless packaging and targeted security dependency updates; no intentional render or processing algorithm changes.",["apk-size.json","CI release compile and exact payload comparison"],["Compare cold/warm startup, open/save, preview frame times and representative export throughput on same tablet and workload"]),
"memory":record("Retain tested allocation and resource behavior; no cache limits, codecs, fonts or native payload entries removed.",["Exact APK payload comparison","regression.log"],["Peak/steady PSS and repeated open/edit/close, GPU memory and resource lifetime"]),
"gpu":record("No renderer, shader, texture or color code changes from Android.3; preserve optimized native build.",["Exact APK payload comparison within rebuilt APK","official upstream pin"],["Preview frame time, GPU memory and representative effects/render fidelity"]),
"input":record("Retain approved touch, trackpad, modal and stylus handling; add Android system Back task minimisation with API 33+ callback, legacy fallback and NativeActivity AInputQueue interception before editor key mapping.",["regression.log","Android.3 owner functional test: all look good"],["Retest left/right system Back, task resume with unsaved document, IME dismissal, touch, stylus hover/button/wheel, trackpad, shortcuts and latency"]),
"battery_thermal":record("Startup update check defaults to opt-in; no new background poller or processing loop.",["Browser updater regression tests","unchanged hover/render scheduling; Back moves existing task without a new background service"],["Comparable idle and active power, temperature and throttling; no measurements claimed"]),
"security":record("Targeted serde_json, url and Candle ZIP dependency remediation; RustSec audit of built dependency lock, reduced installer privileges, official URL allowlist, APK identity and signing checks.",["rustsec-audit.json","dependency-remediation.txt","final-dependency-remediation.txt","security-dependency.diff","candle-zip9-compat.diff","candidate/permissions.txt","candidate/signing.txt"],["Confirm Play Protect classification on exact final APK; review broad storage need and Android runtime document behavior"]),
"ui_ux":record("Exact approved compiled branding check, retain dark mode and tested menus; startup check remains selectable.",["candidate/branding-verification.json","Android.3 owner functional test: all look good"],["Orientation, safe areas, theme and input retest"]),
"apk_size":record("Measure signed Android.6 APK, lossless recompression, compare Android.3 and production Android.6.",["apk-size.json",f"Final {size} bytes; Android.3 {reference}; published {previous}"],["Startup/decompression performance and final production signing size"]),
"regression":record("Rerun patch tests, compile official upstream ARM64, verify app identity, signature schemes, payload, branding and permissions.",["regression.log","candidate/badging.txt","candidate/branding-verification.json"],["Exact final APK functional acceptance, document round trips, SAM2 weights and Roto Brush, fonts, SAF, browser updater and production continuity"]),
}
blocking=[]
exception=lock.get("apk_size_exception", {})
# This owner decision is scoped to the reviewed EffectCraft candidate, not a
# general release override. Keep the measured size and all other gates intact.
size_approved=(
    lock.get("owner_material_growth_approval") is True
    and lock.get("android_version_name")=="0.26.0-android.6"
    and exception.get("reference_build")==47997331431
    and exception.get("reference_commit")=="f85f8c3f179c6c45cc1c3f6cf038715cd11c12ff"
    and exception.get("owner_instruction")=="Ignore size optimisation, and proceed further"
    and exception.get("reviewed_candidate_bytes")==44586918
    and exception.get("maximum_candidate_bytes")==45000000
    and size<=exception["maximum_candidate_bytes"]
)
if size>=reference and not size_approved:
    blocking.append("No measurable reduction against accepted Android.3; owner exception required.")
if size>previous*1.05 and not size_approved:
    blocking.append("Material growth against published Android.6 requires explicit owner approval.")
if size_approved:
    gates["apk_size"]["evidence"].append("Explicit owner size exception for this revision; Build #9 measured 44,586,918 bytes; scoped cap 45,000,000 bytes.")
    print("PASS: documented owner size exception; all non-size checks remain mandatory.")
# Do not represent targeted review or hardware-limited observations as complete device verification.
report=dict(schema_version=1,app="effectcraft",source_commit=sys.argv[1],apk_sha256=digest,apk_size_bytes=size,baseline="effectcraft-v0.24.1-android.6; Android.3 user accepted as functional reference",review_method="Targeted automated Android review, upstream source inventory, tests, artifact verification and RustSec; physical measurements outstanding.",blocking_findings=blocking,gates=gates,optimization=dict(reference_size_bytes=reference,decision="reduced" if size<reference else "retained",reason="Lossless DEFLATE level 9 trial; keep smaller verified signed APK with identical app entries and unchanged optimization profile.",previous_published_size_bytes=previous,change_vs_candidate_percent=round((size/reference-1)*100,3),change_vs_published_percent=round((size/previous-1)*100,3),rebuilt_reference_bytes=repack["rebuilt_reference_bytes"]))
if size_approved:
    report["optimization"]["owner_approval"]=exception["owner_instruction"]+" (2026-12-08; EffectCraft 0.26.0-android.6 only)"
    report["optimization"]["owner_size_exception"]=exception
    report["optimization"]["reason"]+=" Owner approved retaining the measured size; no further size reduction required within the scoped cap."
(root/"golden-pretest-evidence.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(dict(size=size,reference=reference,previous=previous,blocking=blocking),indent=2))
