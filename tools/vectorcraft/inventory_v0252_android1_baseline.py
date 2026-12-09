"""Compare the complete protected Android.16 overlay with official v0.25.2.

Never copy obsolete source over upstream. Report a three-way merge per file,
and leave conflicted/removed sources unapplied. This step is a migration
inventory, not permission to build a candidate with omitted features.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])

def inventory(baseline: Path, upstream: Path, output: Path):
    output.mkdir(parents=True, exist_ok=True)
    files = git(baseline, "diff", "--name-only", "-z").decode().split("\0")
    untracked = git(baseline, "ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")
    rows = []
    for filename in sorted(set(files + untracked) - {""}):
        if filename.startswith(("target/", "vendor/")):
            continue
        old_path, new_path = baseline / filename, upstream / filename
        if not old_path.is_file():
            rows.append({"path": filename, "status": "baseline-deleted"})
            continue
        base = subprocess.run(["git", "-C", str(baseline), "show", f"HEAD:{filename}"],
                              capture_output=True)
        if base.returncode:
            rows.append({"path": filename, "status": "baseline-added"})
            continue
        if not new_path.is_file():
            rows.append({"path": filename, "status": "upstream-removed"})
            continue
        with tempfile.TemporaryDirectory() as tmp:
            original = Path(tmp) / "base"
            original.write_bytes(base.stdout)
            result = subprocess.run(["git", "merge-file", "-p", str(new_path),
                                     str(original), str(old_path)], capture_output=True)
        status = "clean" if result.returncode == 0 else "conflict" if result.returncode > 0 else "error"
        rows.append({"path": filename, "status": status, "merge_exit": result.returncode})
        # Store result as reference only; no writes to the official checkout.
        if result.stdout:
            dst = output / "merges" / filename
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(result.stdout)
    (output / "inventory.json").write_text(json.dumps(rows, indent=2) + "\n")
    for row in rows:
        print(f"{row['status']:18} {row['path']}")
    print(f"INVENTORY: {len(rows)} legacy upstream changes, no source silently omitted")
    return rows

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("baseline", type=Path)
    p.add_argument("upstream", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    inventory(a.baseline, a.upstream, a.output)
