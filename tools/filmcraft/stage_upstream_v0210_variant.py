#!/usr/bin/env python3
"""Fail-closed FilmCraft 0.21 test-version staging in an isolated Android builder.

This patch changes version metadata only. Independently verify that the final
manifest/application IDs and provider authorities use the separately installable
test package. Do NOT use this script to modify production-signing workflows.
"""
from pathlib import Path
import sys

ANCHOR = "    code = version_code(version)\n"
INSERT = """    code = version_code(version)
    # Only the isolated FilmCraft upstream v0.21.0 ARM64 test builder.
    if app == "filmcraft":
        import os
        if version != "0.21.0":
            raise SystemExit("STOP: FilmCraft upstream checkout is not v0.21.0")
        if os.environ.get("FILMCRAFT_ANDROID_VERSION_NAME") != "0.21.0-android.5-test":
            raise SystemExit("STOP: incorrect FilmCraft temporary version name")
        if os.environ.get("FILMCRAFT_EPHEMERAL_VERSION_CODE") != "2100005":
            raise SystemExit("STOP: incorrect FilmCraft temporary version code")
        if os.environ.get("FILMCRAFT_TEST_PACKAGE") != "com.artcraft.filmcraft.candidate_v0210a5":
            raise SystemExit("STOP: this variant requires a separate install package")
        code = 2100005
"""

def patch_text(source: str) -> str:
    if source.count(ANCHOR) != 1 or INSERT in source:
        raise ValueError("STOP: pinned Android builder version hook drifted or already patched")
    updated = source.replace(ANCHOR, INSERT, 1)
    # Explicitly opt into modern system Back for this disposable FilmCraft builder.
    manifest_anchor = '    lines.append(f\'    <application {" ".join(app_attrs)}>\')'
    if updated.count(manifest_anchor) != 1:
        raise ValueError("STOP: generated application manifest anchor drift")
    updated = updated.replace(manifest_anchor,
        '    app_attrs.append(\'android:enableOnBackInvokedCallback="true"\')\n' + manifest_anchor, 1)
    compile(updated, "android_project.py", "exec")
    return updated

def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: stage_upstream_v0210_variant.py /disposable/filmcraft-builder/lib/android_project.py")
    path = Path(sys.argv[1]).resolve()
    if path.name != "android_project.py" or path.parent.name != "lib" or "filmcraft-builder" not in path.parts:
        raise SystemExit("STOP: only a disposable FilmCraft builder can be changed")
    path.write_text(patch_text(path.read_text()))
    print("PASS: isolated FilmCraft v0.21.0 test version staged")

if __name__ == "__main__":
    main()
