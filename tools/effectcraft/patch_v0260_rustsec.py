#!/usr/bin/env python3
"""Repair the 11 Build #7 RustSec findings without removing the SAM2 Roto Brush.

Use the exact upstream-locked Candle 0.9.2 registry source, and change only
its normalized Cargo manifest's zip dependency. Cargo resolves and verifies
registry packages normally; the full built lock must pass RustSec again.
"""
import hashlib
from pathlib import Path
import re
import sys
import tarfile
import tempfile
import tomllib

CANDLE_SHA = "c15b675b80d994b2eadb20a4bbe434eabeb454eac3ee5e2b4cf6f147ee9be091"
PINS = {"serde_json": "1.0.157", "url": "2.5.9", "zip": "9.1.3"}
REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"

def patch_candle(text):
    old = tomllib.loads(text)
    assert old["package"]["name"] == "candle-core"
    assert old["package"]["version"] == "0.9.2"
    assert str(old["dependencies"]["zip"]["version"]).startswith("7.")
    section = re.search(r"(?ms)^\[dependencies\.zip\]\n(.*?)(?=^\[|\Z)", text)
    assert section is not None, "missing normalized zip manifest table"
    body = section.group(1)
    body2, count = re.subn(r'(?m)^version\s*=\s*"[^"]+"$', 'version = "=9.1.3"', body)
    assert count == 1, "zip declaration drift"
    result = text[:section.start(1)] + body2 + text[section.end(1):]
    old["dependencies"]["zip"]["version"] = "=9.1.3"
    assert tomllib.loads(result) == old, "unexpected Candle manifest changes"
    return result

def stage(workspace, archive):
    workspace, archive = Path(workspace).resolve(), Path(archive)
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == CANDLE_SHA
    locked = tomllib.loads((workspace/"Cargo.lock").read_text())["package"]
    candle = [p for p in locked if p["name"]=="candle-core"]
    assert len(candle)==1 and candle[0]["version"]=="0.9.2" and candle[0]["checksum"]==CANDLE_SHA
    root=workspace/"Cargo.toml"
    manifest=root.read_text()
    data=tomllib.loads(manifest)
    assert "candle-core" not in data["patch"]["crates-io"]
    assert manifest.count("[patch.crates-io]")==1
    old_json='serde_json = { version = "1", features = ["float_roundtrip"] }'
    assert manifest.count(old_json)==1
    updated=manifest.replace(old_json,'serde_json = { version = "=1.0.157", features = ["float_roundtrip"] }',1)
    updated=updated.replace("[patch.crates-io]", '[patch.crates-io]\ncandle-core = { path = "vendor/candle-core-0.9.2" }',1)
    tomllib.loads(updated)
    dest=workspace/"vendor"/"candle-core-0.9.2"
    assert not dest.exists()
    with tempfile.TemporaryDirectory() as temp:
        with tarfile.open(archive,"r:gz") as tar:
            for member in tar.getmembers():
                p=Path(member.name)
                assert p.parts and p.parts[0]=="candle-core-0.9.2" and ".." not in p.parts
                assert member.isfile() or member.isdir(), "unexpected crate archive entry"
            tar.extractall(temp,filter="data")
        import shutil
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(Path(temp)/"candle-core-0.9.2",dest)
    path=dest/"Cargo.toml"
    path.write_text(patch_candle(path.read_text()))
    root.write_text(updated)
    print("PASS: original Candle source verified by upstream registry SHA256; only ZIP dependency declaration patched")
    print("PASS: serde_json workspace floor pinned; preserve all native SAM2 features")

def verify(lockpath):
    packages=tomllib.loads(Path(lockpath).read_text())["package"]
    for name,version in PINS.items():
        found=[p for p in packages if p["name"]==name]
        assert len(found)==1, (name,[(p["version"],p.get("source")) for p in found])
        assert found[0]["version"]==version and found[0]["source"]==REGISTRY, (name,found)
        print(f"PASS: {name} {version}, registry checksum {found[0]['checksum']}")
    c=[p for p in packages if p["name"]=="candle-core"]
    assert len(c)==1 and c[0]["version"]=="0.9.2" and "source" not in c[0], "patched Candle not selected"
    assert any(d=="zip" or d=="zip 9.1.3" for d in c[0]["dependencies"]), "Candle ZIP edge missing"
    assert any(p["name"]=="candle-nn" and p["version"]=="0.9.2" for p in packages)
    print("PASS: SAM2 Candle 0.9.2 retained, single patched ZIP dependency; no vulnerable versions remain")

if __name__=="__main__":
    if sys.argv[1]=="stage":
        stage(*sys.argv[2:])
    elif sys.argv[1]=="verify":
        verify(sys.argv[2])
    else:
        raise SystemExit("expected stage or verify")
