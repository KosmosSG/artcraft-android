#!/usr/bin/env python3
"""Use the reviewed proposed lock from the completed dependency probe; no floating updates."""
import json,os,re,subprocess,sys,tomllib
from pathlib import Path
root=Path.cwd().parents[1]
assert root.name=="designcraft" and root.is_relative_to(Path(os.environ["RUNNER_TEMP"]))
evidence=Path(sys.argv[1]).resolve()
summary=json.loads((evidence/"resolution-summary.json").read_text())
assert summary["remaining_affected_versions"]==[]
for name,version in {"rustix":"1.1.6","serde_json":"1.0.157","url":"2.5.9","zip":"9.1.1"}.items():
    assert summary["resolved_target_versions"][name]==[version],name
manifest=root/"Cargo.toml"
s=manifest.read_text()
old='zip = { version = "3", default-features = false, features = ["deflate"] }'
assert s.count(old)==1
manifest.write_text(s.replace(old,'zip = { version = "9.0.5", default-features = false, features = ["deflate"] }',1))
lock=(evidence/"Cargo.proposed.lock").read_text()
pattern=r'(\[\[package\]\]\nname = "designcraft-android"\nversion = ")0\.22\.0-android\.4(")'
lock,n=re.subn(pattern,r'\g<1>0.22.0-android.6\g<2>',lock)
assert n==1,"reviewed lock does not contain expected launcher"
(root/"Cargo.lock").write_text(lock)
subprocess.run(["cargo","metadata","--locked","--format-version","1","--filter-platform","aarch64-linux-android"],cwd=root,stdout=subprocess.DEVNULL,check=True)
assert (root/"Cargo.lock").read_text()==lock
print("PASS: reviewed Android.6 dependency lock (only local launcher version changed) resolved without changes")
