#!/usr/bin/env python3
"""Offline EffectCraft upstream lock consistency guard.

The CI workflow independently checks out the official tag by immutable commit SHA
and validates the Cargo manifest. Avoid unauthenticated GitHub API calls here:
GitHub Actions runners can hit shared unauthenticated API rate limits.
"""
import json
from pathlib import Path

lock = json.loads((Path(__file__).resolve().parent / "upstream-lock.json").read_text())
expected = {
    "app": "effectcraft",
    "upstream_repository": "storytold/effectcraft",
    "official_tag": "v0.26.0",
    "official_commit": "c9339144c4ed1c5fc58292273b1c2c81c6116b58",
    "official_release_url": "https://github.com/storytold/effectcraft/releases/tag/v0.26.0",
    "android_revision": 7,
    "android_version_name": "0.26.0-android.7",
    "candidate_apk_name": "EffectCraft-v0.26.0-android.7-ARM64-TEST.apk",
    "expected_abi": "arm64-v8a",
    "proposed_package": "com.artcraft.effectcraft.candidate_v0260a7",
    "version_code": 16870007,
    "signing_certificate_sha256": None,
    "permanent_signing_ready": False,
    "public_release_enabled": False,
    "uploaded_icon_sha256": "7b964522df335124bffa56213819951187c7fdb2e4fce3a337176cfab88c33ef",
    "icon_in_apk_verified": False,
}
for key, value in expected.items():
    assert lock.get(key) == value, (key, lock.get(key), value)
print("PASS: immutable EffectCraft v0.26.0 lock and 0.26.0-android.7 test metadata")
print("HOLD: permanent signing and public release remain disabled.")
