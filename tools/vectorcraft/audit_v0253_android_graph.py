"""Audit the actual launcher target, with default features matching cargo ndk release.
Record complete normal/build trees and inverse paths for platform-sensitive packages.
Never treat a lockfile or workspace-wide metadata package list as the Android graph.
"""
from pathlib import Path
import subprocess
import sys
import json
import re

manifest = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
out.mkdir(parents=True, exist_ok=True)
cmd = ["cargo", "tree", "--manifest-path", str(manifest), "--target", "aarch64-linux-android"]
def tree(*args):
    return subprocess.check_output(cmd + list(args), cwd=manifest.parent, text=True)

normal = tree("--edges", "normal", "--prefix", "none", "--format", "{p}")
full = tree("--edges", "normal,build", "--format", "{p} {f}")
(out / "android-normal-packages.txt").write_text(normal)
(out / "android-normal-build-feature-tree.txt").write_text(full)
packages = sorted(set(re.findall(r"^([A-Za-z0-9_-]+) v[^\s]+", normal, re.M)))
assert packages, "Empty Android dependency tree"
# These packages implement desktop window/dialog backends. A normal target
# edge to rfd is specifically unsupported; other suspect edges are recorded
# for review, not guessed to be errors (e.g. host proc-macro dependencies).
desktop = re.compile(r"^(rfd|ashpd|gtk[0-9]*|gtk[0-9]*-sys|gdk[0-9]*|gdk[0-9]*-sys|gdk-pixbuf.*|glib.*|gio.*|atk.*|x11.*|xcb.*|wayland-.*|wl-clipboard-rs|smithay-client-toolkit|objc2.*|windows(?:-.*)?|zbus.*|libdbus.*|dbus.*|fontconfig.*|yeslogic-fontconfig-sys|arboard|webbrowser|open|notify)$")
suspects = [name for name in packages if desktop.fullmatch(name)]
for name in suspects:
    try:
        inverse = tree("--edges", "normal", "--invert", name)
    except subprocess.CalledProcessError:
        inverse = "Multiple versions or inverse-tree query failed; see complete feature tree.\n"
    (out / ("inverse-" + name + ".txt")).write_text(inverse)
report = {
    "target": "aarch64-linux-android",
    "manifest": str(manifest),
    "normal_package_count": len(packages),
    "normal_packages": packages,
    "platform_sensitive_review": suspects,
    "rfd_excluded": "rfd" not in packages,
    "scope": "actual launcher normal and build edges; platform-sensitive names require review, compile gate remains mandatory",
}
(out / "android-dependency-audit.json").write_text(json.dumps(report, indent=2) + "\n")
print(f"Android graph: {len(packages)} unique normal package names; platform-sensitive review: {suspects}", flush=True)
if "rfd" in packages:
    raise SystemExit("Android dependency audit failed: unsupported rfd still reachable")
print("PASS: actual Android launcher excludes rfd; complete dependency and feature trees recorded")
