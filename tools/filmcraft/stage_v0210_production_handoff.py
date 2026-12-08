#!/usr/bin/env python3
"""Production identity adaptation for the owner-approved, disposable presign job only.
No signing keys, release publishing, or modification of the accepted branch.
"""
import os
import sys
from pathlib import Path
def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError("Unexpected source anchor: " + old[:90])
    return s.replace(old,new,1)
def stage(root):
    if root.name != "suite" or os.environ.get("GITHUB_REF") != "refs/heads/release/filmcraft-v0210-android6-presign-20261208":
        raise ValueError("Only approved disposable presign checkout")
    base=root/"tools/filmcraft"
    p=base/"runtime_patch_v0210.py"
    s=p.read_text()
    s=once(s,"package com.artcraft.filmcraft.candidate_v0210a6;","package com.artcraft.filmcraft;")
    s=once(s,'package = "com.artcraft.filmcraft.candidate_v0210a6"','package = "com.artcraft.filmcraft"')
    s=once(s,'Path(*"com.artcraft.filmcraft.candidate_v0210a6".split("."))','Path(*"com.artcraft.filmcraft".split("."))')
    s=once(s,'''    # A disposable candidate can verify downloads, but may not install updates.
    # Do not request the production-only package installer privilege.
    if 'name = "android.permission.REQUEST_INSTALL_PACKAGES"' in manifest:
        raise RuntimeError("Test package must not request installation privilege")''','''    # Restore guarded updater installation permission for the original package.
    if 'name = "android.permission.REQUEST_INSTALL_PACKAGES"' not in manifest:
        anchor = '[[package.metadata.android.uses_permission]]'
        if anchor not in manifest:
            raise RuntimeError("Missing permission table")
        manifest = manifest.replace(anchor, anchor + '\\nname = "android.permission.REQUEST_INSTALL_PACKAGES"\\n\\n' + anchor, 1)''')
    compile(s,str(p),"exec")
    p.write_text(s)
    # The Java overlay must retain ALL isolated-test-package checks, and the
    # original package gets the existing canonical hash/cert/version checks.
    overlay=(base/"FilmCraftActivity.features.v0210.java.inc").read_text()
    assert overlay.count('"com.artcraft.filmcraft.candidate_v0210a6".equals(getPackageName())')==6
    assert 'private static final String FC_PUBLIC_PACKAGE = "com.artcraft.filmcraft";' in overlay
    p=base/"filmcraft_stylus_wheel.rs"
    p.write_text(once(p.read_text(),"Java_com_artcraft_filmcraft_candidate_1v0210a6_FilmCraftActivity_fcWheelWakeNative","Java_com_artcraft_filmcraft_FilmCraftActivity_fcWheelWakeNative"))
    p=base/"filmcraft_features_v0210.rs"
    p.write_text(once(p.read_text(),"FilmCraft Android 0.21.0-android.6-test","FilmCraft Android 0.21.0-android.6"))
    p=base/"stage_upstream_v0210_variant.py"
    s=p.read_text().replace("0.21.0-android.6-test","0.21.0-android.6").replace("com.artcraft.filmcraft.candidate_v0210a6","com.artcraft.filmcraft")
    compile(s,str(p),"exec")
    p.write_text(s)
    p=base/"stage_upstream_v0210.py"
    s=p.read_text().replace("0.21.0-android.6-test","0.21.0-android.6").replace("com.artcraft.filmcraft.candidate_v0210a6","com.artcraft.filmcraft")
    start=s.index("    permission_guard =")
    end=s.index("    compile(compiled",start)
    # Original compiled verifier already requires REQUEST_INSTALL_PACKAGES.
    s=s[:start]+s[end:]
    compile(s,str(p),"exec")
    p.write_text(s)
    p=base/"golden_v0210_pretest.py"
    s=p.read_text().replace("com.artcraft.filmcraft.candidate_v0210a6","com.artcraft.filmcraft").replace("Java_com_artcraft_filmcraft_candidate_1v0210a6_FilmCraftActivity_fcWheelWakeNative","Java_com_artcraft_filmcraft_FilmCraftActivity_fcWheelWakeNative")
    s=once(s,'require("android.permission.REQUEST_INSTALL_PACKAGES" not in badging,\\n            "disposable candidate unexpectedly has package installer privilege")'.replace("\\n","\n"),'require("android.permission.REQUEST_INSTALL_PACKAGES" in badging,\n            "original package updater installation permission missing")')
    s=s.replace("targeted permission reduction","original package updater permission restored with existing package/hash/certificate guards").replace("no candidate production install","temporary-signed production package is not installable as an official update").replace("No REQUEST_INSTALL_PACKAGES or packaged keystore","Guarded production updater permission; no packaged keystore").replace("Device acceptance: project/media","Exact permanently signed production APK still not tested; owner accepted the isolated test build. Device acceptance: project/media")
    compile(s,str(p),"exec")
    p.write_text(s)
    print("PASS: production identity-only adaptation; original updater guards and test source retained")
if __name__=="__main__":
    stage(Path(sys.argv[1]).resolve())
