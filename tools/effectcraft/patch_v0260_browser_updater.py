#!/usr/bin/env python3
"""Reduce Android update privileges while preserving release discovery and user choice.

Run INSTEAD OF the APK downloader and direct installer overlays. The Android
application never downloads or installs another APK. Keep the existing official
release allowlist, notes, channel selection and skip/later actions.
"""
from pathlib import Path
import sys
from patch_updater_photocraft_dialog import PHOTOCRAFT_DIALOG, once

def rewrite(original):
    for forbidden in ("ecBeginDownload", "ecTrustedReleaseAsset", "ecInstallDownloadedApk",
                      "android.content.pm.PackageInstaller", "canRequestPackageInstalls",
                      "ACTION_MANAGE_UNKNOWN_APP_SOURCES"):
        if forbidden in original:
            raise RuntimeError("STOP: unexpected direct APK installer code: " + forbidden)
    current = once(original, "                String selectedDownload = null;",
        "                String selectedDownload = null;\n"
        "                String selectedNotes = null;\n"
        "                String selectedTag = null;", "release metadata")
    current = once(current, "                        selectedDownload = requiredUrl;",
        '                        selectedDownload = requiredUrl;\n'
        '                        selectedNotes = release.optString("body", "");\n'
        '                        selectedTag = tag;', "release selection")
    current = once(current, '                    result.put("latest_version", selectedVersion);',
        '                    result.put("latest_version", selectedVersion);\n'
        '                    result.put("tag_name", selectedTag);\n'
        '                    result.put("release_notes", selectedNotes);', "release result")
    if current.count('getBoolean("startup", false)') != 2:
        raise RuntimeError("STOP: startup preference drift")
    # The suite requires startup network checks to be opt-in; retain the stored setting.
    # The default false in the original approved bridge is intentional.
    dialog = once(PHOTOCRAFT_DIALOG,
        'if (ecVersion(version) == null || !tag.equals(EC_TAG_PREFIX + version)) {',
        'String link = result.optString("release_url", "");\n'
        '            String expected = "https://github.com/KosmosSG/artcraft-android/releases/tag/" + tag;\n'
        '            if (ecVersion(version) == null || !tag.equals(EC_TAG_PREFIX + version) || !expected.equals(link)) {',
        "exact official HTTPS release URL")
    dialog = once(dialog,
        r'                + "\n\nDownload and install it now? Save your work first: "' + '\n'
        '                + "EffectCraft closes to update.";',

        r'                + "\n\nView the official release in your browser? Review the release notes and published checksum before installing through Android.";',

        "browser handoff wording")
    dialog = once(dialog, '                .setPositiveButton("Install", (dialog, which) ->\n'
        '                    ecBeginDownload(result))',
        '                .setPositiveButton("View Release", (dialog, which) -> {\n'
        '                    try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(link))); }\n'
        '                    catch (Exception e) { ecFontMessage("No browser available"); }\n'
        '                })', "explicit user browser action")
    dialog = dialog.replace("Install/Later/Skip", "View Release/Later/Skip")
    start = current.index("    private void ecPresentUpdate(org.json.JSONObject result, boolean manual) {")
    boundary = "        });\n    }\n"
    end = current.index(boundary, start) + len(boundary)
    if current.count("    private void ecPresentUpdate(") != 1 or "ecWheelDeviceIds" not in current[end:]:
        raise RuntimeError("STOP: updater/stylus bridge boundary drift")
    return current[:start] + dialog + current[end:]

def apply(root):
    root = Path(root)
    activity = root / "templates/android/SafActivity.java"
    builder = root / "lib/build-common.sh"
    if "android.permission.REQUEST_INSTALL_PACKAGES" in builder.read_text():
        raise RuntimeError("STOP: package install permission already staged")
    source = rewrite(activity.read_text(encoding="utf-8"))
    activity.write_text(source, encoding="utf-8")
    print("PASS: release notes/checks and explicit official HTTPS browser handoff; no direct APK installer")

if __name__ == "__main__":
    apply(Path(sys.argv[1]))
