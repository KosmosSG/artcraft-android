#!/usr/bin/env python3
"""Fail-closed FilmCraft 0.21 test-version staging in an isolated Android builder.

This patch changes isolated version metadata, system Back opt-in and native packaging only. Independently verify that the final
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
        if os.environ.get("FILMCRAFT_ANDROID_VERSION_NAME") != "0.21.0-android.6-test":
            raise SystemExit("STOP: incorrect FilmCraft temporary version name")
        if os.environ.get("FILMCRAFT_EPHEMERAL_VERSION_CODE") != "2100006":
            raise SystemExit("STOP: incorrect FilmCraft temporary version code")
        if os.environ.get("FILMCRAFT_TEST_PACKAGE") != "com.artcraft.filmcraft.candidate_v0210a6":
            raise SystemExit("STOP: this variant requires a separate install package")
        code = 2100006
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
    # Packaging only: use Android's supported native library compression.
    # Retain the actual compiled ELF payload, release opt-level and codecs.
    packaging_anchor = "            useLegacyPackaging = false"
    if updated.count(packaging_anchor) != 1:
        raise ValueError("STOP: native packaging anchor drift")
    updated = updated.replace(packaging_anchor, "            useLegacyPackaging = true", 1)
    updated = updated.replace(
        "            // cargo-ndk links the libraries uncompressed and page-aligned; load them\n"
        "            // straight out of the APK instead of extracting and re-compressing.",
        "            // Compress native libraries for this APK; Android extracts them at install.\n"
        "            // Verify the extracted ELF bytes against cargo-ndk output before handoff.", 1)
    # Gradle can select the other canonical Maven Central HTTPS endpoint
    # only on the final bounded network attempt. Google/Plugin Portal stay pinned.
    central = "        mavenCentral()"
    if updated.count(central) != 2:
        raise ValueError("STOP: Maven Central repository anchors drifted")
    updated = updated.replace(central,
        '        maven {{ url = uri(System.getenv("FILMCRAFT_CENTRAL_ALTERNATE") == "1" ? '
        '"https://repo1.maven.org/maven2/" : "https://repo.maven.apache.org/maven2/") }}')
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
