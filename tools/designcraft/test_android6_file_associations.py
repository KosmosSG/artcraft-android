#!/usr/bin/env python3
"""Check the actual staged DesignCraft intent-filter generator before ARM64 build."""
import importlib.util
import sys
import tomllib
from pathlib import Path

root = Path(sys.argv[1]).resolve()
spec = importlib.util.spec_from_file_location("staged_associations", root / "lib/file_associations.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
filters = tomllib.loads("filters = " + m.intent_filter_toml("designcraft"))["filters"]
extensions = {"designcraft", "idml", "indd", "indt", "pdf"}
assert set(m.ASSOCIATIONS["designcraft"]) == extensions
assert "android.intent.action.MAIN" in filters[0]["actions"]
view = [f for f in filters if "android.intent.action.VIEW" in f["actions"]]
assert view and all("android.intent.category.DEFAULT" in f["categories"] for f in view)
mime_only = {d["mime_type"] for f in view for d in f.get("data", []) if set(d) == {"mime_type"}}
assert mime_only == {"application/x-designcraft", "application/vnd.adobe.indesign-idml-package", "application/x-indesign", "application/pdf"}, mime_only
for ext in extensions:
    for scheme in ("content", "file"):
        for typed in (False, True):
            candidates = [d for f in view for d in f.get("data", [])
                if d.get("scheme") == scheme and d.get("path_pattern", "").endswith("." + ext)
                and d.get("host") == "*" and (d.get("mime_type") == "*/*" if typed else "mime_type" not in d)]
            assert len(candidates) == 1, (ext, scheme, typed, candidates)
            if typed:
                assert candidates[0]["mime_type"] == "*/*"
                assert any(d.get("scheme") == scheme and d.get("path_pattern", "").endswith("." + ext) and d.get("mime_type") == "application/octet-stream" and d.get("host") == "*" for f in view for d in f.get("data", []))
for f in view:
    if any("path_pattern" in d for d in f.get("data", [])):
        assert len(f["data"]) == 1, "Keep extension and URI schemes independently resolvable"
    for d in f.get("data", []):
        if d.get("mime_type") in ("*/*", "application/octet-stream"):
            assert d.get("host") and d.get("path_pattern"), "Never claim unrelated files"
template = (root / "templates/android/SafActivity.java").read_text()
assert "Intent.ACTION_VIEW.equals(action)" in template
assert "intentPaths.offer(stage.getAbsolutePath())" in template
assert "void onNewIntent(" in template
builder = (root / "lib/build-common.sh").read_text()
assert 'launch_mode = "singleTask"' in builder
assert "self.inner.open_dropped(path)" in builder
print("PASS: launcher, Android default chooser, five extension patterns on content/file URIs, four precise MIME types, and cold/warm intent routing source contracts")
