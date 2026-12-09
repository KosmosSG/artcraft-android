#!/usr/bin/env python3
"""Review-only evidence. Do not treat skipped tests or static review as device passes."""
import hashlib, json, os, sys, zipfile, subprocess
from pathlib import Path
out, review, native_dir = map(Path, sys.argv[1:])
apks = list(out.glob("*.apk"))
assert len(apks) == 1
apk = apks[0]
with apk.open("rb") as stream:
    digest = hashlib.file_digest(stream, "sha256").hexdigest()
size = apk.stat().st_size
baseline_size = 37354485
baseline_digest = "ee14382dd1c02713147d196f5c3e64eff687eac076c32e34eac7d14753d2760e"
checks = {k.removeprefix("CHECK_").lower(): v for k,v in os.environ.items() if k.startswith("CHECK_")}
def assessed(keys, method, pending):
    outcomes = {k: checks.get(k, "not_run") for k in keys}
    status = "failed" if "failure" in outcomes.values() else ("reviewed" if all(v == "success" for v in outcomes.values()) else "not_run")
    return {"preflight_status": status, "method": method, "checks": outcomes, "device_pending": pending}
gates = {
    "code_review": assessed(["android_scope","upstream_scope"], "Best effort: reviewed exact pinned hotfix delta and Android-only overlay changes; not exhaustive.", ["Device regression"]),
    "performance": assessed(["cadence"], "Existing optimized release profile and cadence source/host test.", ["Playback/export/startup benchmarks"]),
    "memory": assessed(["fonts"], "Existing scan boundary check; no memory profile.", ["Peak and steady RSS/PSS"]),
    "gpu": assessed(["upstream_scope"], "Upstream diff reviewed; GPU code unchanged directly.", ["GPU playback/export"]),
    "input": assessed(["keyboard","focus","wheel","back","cadence"], "Existing Android keyboard, wheel, Back and hover checks.", ["Physical stylus, touch, trackpad, D/C/S and system Back"]),
    "battery_thermal": assessed(["cadence"], "Existing adaptive idle cadence; no physical power test.", ["Battery and thermal measurement"]),
    "security": assessed(["compiled_identity","compiled_features","gradle","theme"], "Disposable package/ABI/signature and updater source checks; not comprehensive vulnerability certification.", ["SAF and updater on device"]),
    "ui_ux": assessed(["branding","wheel","theme"], "Approved artwork and dark-only theme source checks.", ["Portrait/landscape and dark/light mode"]),
    "apk_size": assessed(["compiled_identity"], "Best effort: strip, thin LTO, compressed native packaging; no size cap.", ["Installed size and startup"]),
    "regression": assessed(["legacy","compiled_features","media_review"], "Existing compiled contracts and presence of upstream regression tests; media tests not executed here.", ["Media/proxy relocation, opening and saving older projects, all existing features"]),
}
with zipfile.ZipFile(apk) as z:
    entries = sorted(z.infolist(), key=lambda x: x.compress_size, reverse=True)
    libs = [x for x in entries if x.filename.startswith("lib/") and x.filename.endswith(".so")]
    native = []
    for x in libs:
        compiled = native_dir / x.filename.removeprefix("lib/")
        with z.open(x) as stream:
            packaged_hash = hashlib.file_digest(stream, "sha256").hexdigest()
        actual_hash = None
        if compiled.is_file():
            with compiled.open("rb") as stream:
                actual_hash = hashlib.file_digest(stream, "sha256").hexdigest()
        native.append({"path":x.filename,"compressed":x.compress_type == zipfile.ZIP_DEFLATED,"matches_compiled":packaged_hash == actual_hash})
    size_review = {"baseline_apk_bytes":baseline_size,"baseline_apk_sha256":baseline_digest,"candidate_apk_bytes":size,"candidate_apk_sha256":digest,"delta_percent":round(100*(size/baseline_size-1),3),"native":native,"largest_entries":[{"name":x.filename,"compressed_bytes":x.compress_size} for x in entries[:20]]}
    if not libs or not all(x["compressed"] and x["matches_compiled"] for x in native):
        gates["apk_size"]["preflight_status"] = "failed"
        gates["apk_size"]["finding"] = "Native compression or byte identity check did not pass."
(out/"apk-size-review.json").write_text(json.dumps(size_review,indent=2)+"\n")
for p in review.glob("*.txt"):
    (out/p.name).write_bytes(p.read_bytes())
findings = [k for k,v in gates.items() if v["preflight_status"] != "reviewed"]
report = {"schema_version":1,"app":"filmcraft","source_commit":os.environ["GITHUB_SHA"],"upstream_commit":"b2853f13f27f3bafdaf96666f9c5f121bf98f7df","baseline":"filmcraft-v0.21.0-android.6 @ 732fdaa4b33a4b6feb46be6d39807c0acf57f8b4","apk_sha256":digest,"apk_size_bytes":size,"review_policy":"review-only; record failures and continue; not strict gate certification","gates":gates,"recorded_findings":findings,"device_tested":False,"eligible_for_release":False}
(out/"golden-pretest-evidence.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report,indent=2))
with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as s:
    s.write("\\n### Lightweight Golden Rules review\\n".replace("\\n","\n"))
    for k,v in gates.items():
        s.write(f"- {k}: {v['preflight_status']}\n")
    s.write(f"- APK: {size:,} bytes ({size_review['delta_percent']:+.3f}% vs Android.6)\n")
