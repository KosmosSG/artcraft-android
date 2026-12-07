#!/usr/bin/env python3
"""Convert a disposable copy of the *published* DesignCraft v0.17 builder to v0.22.0.

This is only for an isolated CI workspace, never the protected repository checkout.
Fail closed if any assumed upstream metadata/patch point has changed.
"""
from pathlib import Path
import json
import sys

OLD_SHA = "16322ad54b3a20b4cd70666be7431086514d0a36"
NEW_SHA = "d1cedf0989c950dabd1204e6e343b40510f42feb"
NEW_VERSION = "0.22.0-android.3"

def exactly(src, old, new, label, count=1):
    actual = src.count(old)
    if actual != count:
        raise ValueError(f"{label}: expected {count} occurrences, got {actual}: {old!r}")
    return src.replace(old, new)

def main(root):
    manifest = root / "configs/upstream/designcraft-v017.json"
    obj = json.loads(manifest.read_text())
    if obj.get("stable_tag") != "v0.17.2" or obj.get("tag_commit") != OLD_SHA:
        raise ValueError("Published DesignCraft v0.17.2 source lock has changed")
    obj["stable_tag"] = "v0.22.0"
    obj["tag_commit"] = NEW_SHA
    obj["upstream_workspace_version"] = "0.22.0"
    obj["integration_status"] = "isolated-v0220-unverified-android-test"
    obj["test_version"] = NEW_VERSION
    obj["android_source_port_complete"] = False
    obj["android_build_verified"] = False
    obj["permanent_signing_authorized"] = False
    obj["production_release_authorized"] = False
    manifest.write_text(json.dumps(obj, indent=2) + "\n")
    builder = root / "lib/build-common.sh"
    s = builder.read_text()
    s = exactly(s, '"v0.17.2"', '"v0.22.0"', "tag in provenance checker")
    s = exactly(s, '"0.17.2"', '"0.22.0"', "workspace version in provenance checker")
    s = exactly(s, "git clone --depth 1 --branch v0.17.2", "git clone --depth 1 --branch v0.22.0", "pinned checkout")
    s = exactly(s, 'APP_VERSION="0.17.2-android.5"', f'APP_VERSION="{NEW_VERSION}"', "test APK filename")
    # Execute the wheel's guarded Android menu/JNI/canvas patch only after the
    # original DesignCraft Android overlay has finished staging.
    ending = '|| fail "Could not stage approved DesignCraft v0.17 Android UI and icon parity."'
    extended = (ending + '\n'
        + '    python3 "$ROOT/tools/designcraft/stage_v0201_wheel.py" "$ROOT" "$SRC" "$ANDROID_DIR" \\\n'
        + '        || fail "Could not stage DesignCraft v0.22.0 Stylus Wheel (test only)."')
    s = exactly(s, ending, extended, "wheel stage follows legacy Android preservation")

    # Patch only the isolated DesignCraft native input vendor, after wheel
    # Java/JNI source staging. PhotoCraft has validated the same AInputQueue fix.
    native_anchor = '|| fail "Could not stage DesignCraft v0.22.0 Stylus Wheel (test only)."'
    native_stage = (native_anchor + '\n'
        + '    python3 "$ROOT/tools/designcraft/stage_v0201_native.py" "$ROOT" \\\n'
        + '        || fail "Could not stage DesignCraft native Magic-Pencil input (test only)."')
    s = exactly(s, native_anchor, native_stage, "native pen stage after Android wheel")

    builder.write_text(s)
    overlay = root / "tools/designcraft/patch_v017_android.py"
    o = overlay.read_text()
    o = exactly(o, 'candidate_version = "0.17.2-android.5"', f'candidate_version = "{NEW_VERSION}"', "test manifest version")
    overlay.write_text(o)

    # v0.22.0 added ImportRequest.wanted for relinking named files in a folder.
    # The Android font picker accepts any valid font, so an empty list is intentional.
    # Apply only in the disposable v0.22.0 builder; leave the published overlay intact.
    font_bridge = root / "tools/designcraft/v016_android.rs"
    font_source = font_bridge.read_text()
    font_source = exactly(font_source,
        'ImportRequest { purpose: "android-font".into(), target: None }',
        'ImportRequest { purpose: "android-font".into(), target: None, wanted: Vec::new() }',
        "v0.22.0 Android font import request")
    font_bridge.write_text(font_source)

    # Owner-tested Android.1: change only default/minimum wheel size, not its design,
    # opacity, maximum, slots, rendering or input handling. Preserve saved custom sizes.
    wheel = root / "tools/designcraft/dc_stylus_wheel.rs"
    wheel_source = wheel.read_text()
    for old, new in (
        ("size: 75.0, opacity: 100.0", "size: 60.0, opacity: 100.0"),
        ("n.clamp(75.0, 125.0)", "n.clamp(60.0, 125.0)"),
        ("75.0..=125.0", "60.0..=125.0"),
        ("self.size = 75.0;", "self.size = 60.0;"),
        ("75–125% wheel size slider", "60–125% wheel size slider"),
        ("Size: 75–125%", "Size: 60–125%"),
    ):
        wheel_source = exactly(wheel_source, old, new, "Android.2 compact wheel")
    wheel.write_text(wheel_source)

    # Correct Java string escapes only in the three update-dialog lines.
    # A doubled slash prints the literal \n; a single slash renders a newline.
    updater = root / "tools/designcraft/support/update_methods.java"
    java = updater.read_text()
    for message in (
        "No newer published DesignCraft ARM64 release was found.",
        "Available: ",
        "Download and verify the APK inside DesignCraft. ",
    ):
        java = exactly(java, r'"\\n' + message, r'"\n' + message,
                       "Android.3 updater newline")
    updater.write_text(java)
    print(f"Prepared isolated, fail-closed DesignCraft v0.22.0 test builder ({NEW_VERSION}); original release unaffected")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: prepare_v0220_android3_release_builder.py ISOLATED_COPY")
    root = Path(sys.argv[1]).resolve()
    if not (root / "build-debug.sh").is_file():
        raise SystemExit("Expected a disposable copy of the Android builder")
    if root == Path.cwd().resolve():
        raise SystemExit("Refusing to rewrite the checked-out integration branch")
    main(root)
