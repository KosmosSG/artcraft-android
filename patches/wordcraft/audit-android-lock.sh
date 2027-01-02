#!/usr/bin/env bash
# Run from the generated Android launcher crate immediately before cargo-ndk.
set -euo pipefail
evidence="$GITHUB_WORKSPACE/wordcraft-dependency-evidence"
mkdir -p "$evidence"
manifest="$(cargo locate-project --workspace --message-format plain)"
lock="$(dirname "$manifest")/Cargo.lock"
# Align the UI's exact desktop dependency with the patched lock before resolving.
sed -i '/zbus/s/=5\.19\.0/=5.19.3/g' "$(dirname "$manifest")/crates/ui-egui/Cargo.toml"
cargo metadata --format-version 1 --filter-platform aarch64-linux-android > /dev/null
cargo update -p serde_json --precise 1.0.157
cargo update -p url --precise 2.5.9
cargo tree --locked --target aarch64-linux-android -e normal,features > "$evidence/android-tree.txt"
rustc --print cfg --target aarch64-linux-android > "$evidence/android-cfg.txt"
grep -Fx 'target_arch="aarch64"' "$evidence/android-cfg.txt"
grep -Fx 'target_os="android"' "$evidence/android-cfg.txt"
cp "$lock" "$evidence/Cargo.lock"
(cd "$evidence" && sha256sum Cargo.lock > lock.sha256)
audit_rc=0
cargo audit --file "$lock" --json > "$evidence/audit.json" || audit_rc=$?
python3 - "$evidence" "$audit_rc" <<'PY'
import json
import sys
import tomllib
from pathlib import Path

evidence = Path(sys.argv[1])
packages = tomllib.loads((evidence / "Cargo.lock").read_text())["package"]
for name, expected in {"serde_json": "1.0.157", "url": "2.5.9", "zip": "9.10.1", "zbus": "5.19.3"}.items():
    versions = {pkg["version"] for pkg in packages if pkg["name"] == name}
    if versions != {expected}:
        raise SystemExit(f"{name}: expected {expected}, found {versions}")

report = json.loads((evidence / "audit.json").read_text())
findings = report["vulnerabilities"]["list"]
if report["vulnerabilities"]["count"] != len(findings) or int(sys.argv[2]) != int(bool(findings)):
    raise SystemExit("Cargo audit did not complete with the expected status")
tree = (evidence / "android-tree.txt").read_text()
if "zbus v" in tree:
    raise SystemExit("Unexpected desktop D-Bus dependency in Android build")
for finding in findings:
    if finding["advisory"]["id"]=="RUSTSEC-2026-0724" and finding["package"]["name"]=="zbus":
        print("Desktop-only zbus present in cross-platform lock, verified absent from Android dependency tree")
        continue
    if (finding["advisory"]["id"] != "RUSTSEC-2026-0620"
        or finding["package"]["name"] != "curve25519-dalek"
        or finding["package"]["version"] != "4.1.3"
        or finding["affected"]["arch"] != ["x86_64"]):
        raise SystemExit(f"Unresolved generated-lock advisory {finding['advisory']['id']}")
    tree = (evidence / "android-tree.txt").read_text()
    present = "curve25519-dalek v4.1.3" in tree
    print(f"curve25519-dalek 4.1.3 in Android runtime graph: {present}. "
          "Advisory requires x86_64. Verified Android target is aarch64.")
PY
