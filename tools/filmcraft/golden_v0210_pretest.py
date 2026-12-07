#!/usr/bin/env python3
"""FilmCraft Android.6 Golden Rules evidence. Called after all source/host/build gates.
No device benchmark, independent human audit, signing approval or release claim.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

BASELINE_SIZE = 60693493
BASELINE_DIGEST = "e2c37be0e6c646f36fa10c557b49ef9480ed832b69902579c87e2cef51d40c43"
REFERENCE_SIZE = 74968742
REFERENCE_DIGEST = "be910128367b835a5e37ee398bd7cd912d41a4af8038afb036e3325d771ded7a"
UPSTREAM = "1d72183dba1a424c16404741982472f98e294253"
PACKAGE = "com.artcraft.filmcraft.candidate_v0210a6"
NATIVE_WAKE = "Java_com_artcraft_filmcraft_candidate_1v0210a6_FilmCraftActivity_fcWheelWakeNative"

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def only_apk(directory):
    apks = list(directory.glob("*.apk"))
    require(len(apks) == 1, "expected one APK in " + str(directory))
    return apks[0]

def entries(path):
    with zipfile.ZipFile(path) as apk:
        require(apk.testzip() is None, "ZIP CRC error")
        require(len(apk.namelist()) == len(set(apk.namelist())), "duplicate APK entry")
        return {x.filename: {"uncompressed": x.file_size, "compressed": x.compress_size}
                for x in apk.infolist() if not x.is_dir()}

def gate(method, evidence, pending):
    return {"preflight_status": "pass", "method": method,
            "evidence": evidence, "device_pending": pending}

def main():
    out, reference, review, native_dir = map(Path, sys.argv[1:])
    apk, old = only_apk(out), only_apk(reference)
    digest = sha(apk)
    source = os.environ["GITHUB_SHA"]
    require(re.fullmatch(r"[0-9a-f]{40}", source), "invalid workflow source")
    require(sha(old) == REFERENCE_DIGEST and old.stat().st_size == REFERENCE_SIZE,
            "wrong comparison APK")
    compiled = json.loads((out/"android-feature-compiled-audit.json").read_text())
    brand = json.loads((out/"verification.json").read_text())
    require(compiled["apk_sha256"] == brand["apk_sha256"] == digest, "APK audit digest mismatch")
    require(compiled["package"] == PACKAGE and compiled["versionCode"] == 2100006,
            "candidate identity mismatch")
    require(brand["compiled_pixels_verified"] and brand["native_ui_brand_embedded"],
            "branding evidence incomplete")
    require((out/"keyboard-source-sha.txt").read_text().strip() == source, "source mismatch")
    require(UPSTREAM in (out/"upstream-pin.txt").read_text(), "upstream mismatch")
    require(all((review/p).stat().st_size > 0 for p in
                ("changed-paths.txt","android-diff.txt","upstream-review-scope.txt")),
            "missing reviewed diff scope")
    badging = (out/"badging.txt").read_text()
    require("android.permission.REQUEST_INSTALL_PACKAGES" not in badging,
            "disposable candidate unexpectedly has package installer privilege")
    sdk = Path(os.environ["ANDROID_HOME"])/"build-tools"/"35.0.0"
    manifest = subprocess.check_output([str(sdk/"aapt2"),"dump","xmltree",str(apk),"--file","AndroidManifest.xml"], text=True)
    require("enableOnBackInvokedCallback" in manifest, "modern Back manifest opt-in missing")
    # AGP may emit explicit true or use the platform default (true).
    # A compressed library must never be paired with extraction disabled.
    extraction = [line.strip() for line in manifest.splitlines()
                  if "android:extractNativeLibs" in line]
    require(not extraction or all(re.search(r"(?:0xffffffff|true)\s*$", line)
                                  for line in extraction),
            "native extraction disabled or unknown manifest encoding")
    cert = (out/"certificate.txt").read_text()
    require(re.search(r"Verified using v[23] scheme[^\n]*: true", cert),
            "missing verified modern Android signing scheme")
    sdk = Path(os.environ["ANDROID_HOME"])/"build-tools"/"35.0.0"
    subprocess.run([str(sdk/"apksigner"), "verify", "--verbose", str(apk)], check=True)
    new_entries, old_entries = entries(apk), entries(old)
    libs = [name for name in new_entries if name.startswith("lib/") and name.endswith(".so")]
    require(libs and all(name.startswith("lib/arm64-v8a/") for name in libs),
            "unexpected ABI")
    require(not any(n.lower().endswith((".jks",".p12",".keystore")) for n in new_entries),
            "private key material found")
    payloads = []
    with zipfile.ZipFile(apk) as z:
        expected = {"lib/" + p.relative_to(native_dir).as_posix()
                    for p in native_dir.rglob("*.so") if p.is_file()}
        require(expected == set(libs), "native payload set differs from cargo-ndk output")
        for name in libs:
            info = z.getinfo(name)
            require(info.compress_type == zipfile.ZIP_DEFLATED and info.compress_size < info.file_size,
                    "native library is not compressed: " + name)
            built = native_dir / name.removeprefix("lib/")
            with z.open(name) as stream:
                payload_digest = hashlib.file_digest(stream, "sha256").hexdigest()
            require(info.file_size == built.stat().st_size and payload_digest == sha(built),
                    "native ELF payload differs from compiled cargo-ndk library: " + name)
            payloads.append({"name": name, "sha256": payload_digest,
                             "elf_bytes": info.file_size, "apk_bytes": info.compress_size,
                             "byte_identical_to_cargo_ndk": True})
    (out/"native-packaging-review.json").write_text(json.dumps({
        "packaging": "deflate; Android install-time extraction",
        "native_payloads": payloads,
        "compiled_payload_identity_verified": True,
        "extraction_manifest": extraction,
        "installed_storage_and_startup_device_pending": True
    }, indent=2) + "\n")
    with zipfile.ZipFile(apk) as z, tempfile.TemporaryDirectory() as tmp:
        dex = b"".join(z.read(n) for n in z.namelist()
                       if re.fullmatch(r"classes(?:\d+)?\.dex", n))
        for marker in (b"fcWheelWakeNative", b"fcReadReleaseMetadata", b"fcCheckingUpdates",
                       b"If-None-Match", b"Retry-After", b"fcUnsavedDialog", b"fcBackgroundTask", b"moveTaskToBack", b"registerOnBackInvokedCallback", b"unregisterOnBackInvokedCallback"):
            require(marker in dex, "compiled Java contract missing: " + marker.decode())
        exported = False
        for i, name in enumerate(libs):
            lib = Path(tmp)/f"lib{i}.so"
            with z.open(name) as inp, lib.open("wb") as dst:
                shutil.copyfileobj(inp, dst)
            symbols = subprocess.check_output(["readelf","--dyn-syms","--wide",str(lib)], text=True)
            if NATIVE_WAKE in symbols:
                exported = True
                break
        require(exported, "native hover JNI callback is not exported")
    size = apk.stat().st_size
    changes = {"reference_apk_bytes": REFERENCE_SIZE, "reference_apk_sha256": REFERENCE_DIGEST,
               "protected_release_apk_bytes": BASELINE_SIZE, "protected_release_apk_sha256": BASELINE_DIGEST,
               "candidate_apk_bytes": size, "candidate_apk_sha256": digest,
               "delta_vs_android3_percent": round(100*(size/REFERENCE_SIZE-1), 3),
               "delta_vs_production_percent": round(100*(size/BASELINE_SIZE-1), 3),
               "native_packaging":"compressed; extracted at install",
               "native_payloads":payloads,
               "largest_entries": [{"path":n,**v,"reference":old_entries.get(n)}
                                   for n,v in sorted(new_entries.items(),
                                   key=lambda nv:nv[1]["compressed"],reverse=True)[:25]]}
    (out/"apk-size-review.json").write_text(json.dumps(changes,indent=2)+"\n")
    for p in review.glob("*.txt"):
        shutil.copyfile(p,out/p.name)
    # User asked for optimization, not an exception from the size gate.
    # Treat >10% growth over production as material for this review.
    blockers = []
    if size >= REFERENCE_SIZE:
        blockers.append("No measured APK reduction against Android.3; retained-size exception requires explicit owner approval.")
    if size * 100 > BASELINE_SIZE * 110:
        blockers.append("APK exceeds protected production size by more than 10%; material growth requires explicit owner approval.")
    gates = {
        "code_review": gate("Automated assistant review of Android.6 Java/JNI/Rust bridge, theme and updater; scoped pinned upstream diff and automated compile/static checks; not an exhaustive human upstream audit.",
            ["changed-paths.txt","android-diff.txt","upstream-review-scope.txt",
             "Android.6 source contract, generated overlay and keyboard preflight passed by prior workflow steps"],
            ["Review any device-reported regressions"]),
        "performance": gate("Review repeated JNI calls and hover redraw scheduling; compile adaptive cadence unit tests and optimized release profile; no runtime throughput benchmark available on CI.",
            ["Only send wheel configuration/document epoch on change","Coalesced native event repaint and bounded lifecycle rebind","Compiled ARM64 candidate"],
            ["Installation/extraction, cold/warm startup, project open/save, preview frame times, export throughput on MagicPad"]),
        "memory": gate("Review bounded metadata, lifecycle context ownership and transient JNI/ZIP processing; no media-cache limits changed without measurement.",
            ["2 MiB release metadata bound","One in-flight release check","Hover context cleared on Wheel drop","Existing font scan and compiled APK checks"],
            ["Peak and steady RSS/PSS, repeated open/edit/close, decoded media and GPU memory"]),
        "gpu": gate("Review scope of rendering changes: no decoder, encoder, GPU backend, shader or preview pipeline modifications in Android.6; preserve release opt-level, ABI and native payload compilation.",
            ["Pinned upstream render/GPU diff scope","ARM64 native library built","Approved artwork and UI asset checks"],
            ["Hardware video decode/encode, playback frame time, export fidelity, fallback and GPU memory"]),
        "input": gate("Compiled cadence tests plus static event bridge, modal/keyboard, real stylus and project-rebind regressions; inspect exported JNI entry in actual APK.",
            ["80/32/16 ms adaptive fallback","JNI symbol exported","Cold-start and project hover source gates","Generated keyboard preflight and D/C/S checks","Back gesture lifecycle source checks and compiled Java/manifest evidence"],
            ["Hover before first touch and after opening project","Stylus side button, wheel, touch/trackpad, shortcuts, IME and modal isolation","Input-to-render latency", "System Back swipe and button background task, resume same project, IME and Escape remain separate"]),
        "battery_thermal": gate("Source-level wakeup and polling review; coalesce wake requests, keep adaptive idle cadence, avoid repeated JNI settings and API requests. No physical power or thermal measurements.",
            ["Bounded delayed rebind; no perpetual Java timer","80 ms idle fallback","HTTP cache and cooldown"],
            ["Matched idle/playback/export battery drain, CPU/GPU load and thermal throttling"]),
        "security": gate("Pinned official upstream/builder, targeted permission reduction, bounded HTTPS metadata with conditional cache and cooldown, exact package/ABI/ZIP/hash/signature verification, no candidate production install. Static dependency provenance review, not comprehensive CVE certification.",
            ["APK signature verified with Android build-tools 35.0.0","No REQUEST_INSTALL_PACKAGES or packaged keystore","Compiled SHA/package/certificate update guards retained","HTTP 403/429 handling and canonical release page source contract"],
            ["Play Protect outcome and secure update UI; external GitHub availability","SAF permissions and verified download behavior"]),
        "ui_ux": gate("Dark-only shared-runtime palette pins and contrast source check; preserve light palette, approved branding, wheel artwork and current keyboard behavior.",
            ["Android.6 dark theme contract","Compiled approved launcher pixels and native UI brand","Existing safe-area and wheel gates"],
            ["Dark/light mode, panel/menu contrast, landscape/portrait and text readability"]),
        "apk_size": gate("Actual SHA-verified Android.3 APK comparison and published production asset size; list major ZIP entries, compress native library packaging with byte-for-byte compiled ELF verification, symbols strip, thin LTO and upstream default codegen units.",
            ["apk-size-review.json","native-packaging-review.json","SHA256SUMS.txt","Compiled ARM64 identity and modern test signature"],
            ["Installation and first launch after native extraction; cold/warm startup, processing performance and installed storage compared with baseline"]),
        "regression": gate("Existing source gates, new compiled cadence test, Android.6 contract, pinned sources, actual Java DEX and Rust JNI symbol, verified compiled branding and Android feature commands.",
            ["android-feature-compiled-audit.json","verification.json","certificate.txt","badging.txt","Exact commit and APK digest"],
            ["Device acceptance: project/media import/save/reopen/export, fonts, input, menu, updater and prior features"]),
    }
    if blockers:
        gates["apk_size"]["preflight_status"] = "blocked"
    report = {"schema_version":1,"app":"filmcraft","source_commit":source,
              "apk_sha256":digest,"apk_size_bytes":size,
              "baseline":"filmcraft-v0.20.1-android.8 @ 46a01ca4c593b452ce5e4fc20a4820a1371bca4e; official v0.21.0 @ "+UPSTREAM,
              "review_method":"Focused automated assistant source review and executed CI checks; physical measurements explicitly pending.",
              "blocking_findings":blockers,"gates":gates,
              "optimization":{"reference_size_bytes":REFERENCE_SIZE,
                "decision":"reduced" if size < REFERENCE_SIZE else "retained",
                "reason":"Actual APK comparison; keep ARM64 and byte-identical native payload; compress APK packaging only, retain required media, fonts and artwork; strip symbols, thin LTO and upstream default codegen units. Do not fabricate owner approval.",
                "protected_release_size_bytes":BASELINE_SIZE,
                "delta_vs_production_percent":changes["delta_vs_production_percent"]}}
    (out/"golden-pretest-evidence.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(changes,indent=2))
    for finding in blockers:
        print("GOLDEN BLOCKER:",finding)
    # The pinned external validator must run even if a size finding is present;
    # it will reject the report before the normal owner-ready upload step.

if __name__ == "__main__":
    main()
