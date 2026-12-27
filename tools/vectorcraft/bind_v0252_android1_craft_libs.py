"""Bind pinned VectorCraft v0.27.0 dependencies to the staged craft-libs checkout.

Without this step Cargo downloads the unmodified git dependency instead of
building the reviewed local canvas overlay. Never run on a production tree.
"""
from pathlib import Path
import argparse
import fnmatch
import json
import re
import subprocess
import tomllib

UPSTREAM = "afcec8a0331eda50a9f2fd5063b6bf8b846bb099"
FRAMEWORK = "98f178f25fc331ed06c91f17f8c5dab3624b22d8"
URL = "https://github.com/storytold/craft-libs"
PATHS = {
    "craft-cfb": "crates/cfb",
    "craft-objects": "crates/objects",
    "craft-geom": "crates/geom",
    "craft-pathops": "crates/pathops",
    "craft-testkit": "crates/testkit",
    "craft-cms": "crates/cms",
    "craft-docpath": "crates/docpath",
    "craft-pdf": "crates/pdf",
    "craft-proof": "crates/proof",
    "craft-vectorcraft-format": "crates/vectorcraft-format",
    "craft-gzip": "crates/gzip",
    "craft-doc": "crates/doc",
    "craft-affinity": "crates/affinity",
    "craft-cdr": "crates/cdr",
    "craft-svg": "crates/svg",
    "craft-mime": "crates/mime",
    "craft-eps": "crates/eps",
    "craft-plotter": "crates/plotter",
    "craft-dxf": "crates/dxf",
    "craft-metafile": "crates/metafile",
    "craft-xml": "crates/xml",
    "craft-image-codecs": "crates/image-codecs",
    "craft-gif": "crates/gif",
    "craft-tiff": "crates/tiff",
    "craft-ps": "crates/ps",
    "craft-psd": "crates/psd",
    "craft-stream-codecs": "crates/stream-codecs",
    "craft-jxl": "crates/jxl",
    "craft-codepage": "crates/codepage",
    "craft-font-store": "crates/font-store",
    "craft-font-catalog": "crates/font-catalog",
    "craft-i18n": "crates/i18n",
    "craft-dwg": "crates/dwg",
    "craft-pbr": "crates/pbr",
    "craft-raster3d": "crates/raster3d",
    "craft-nightly": "crates/nightly",
    "skrifa": "vendor/skrifa",
    "craft": "crates/craft",
    "craft-color-ui": "crates/color-ui",
    "craft-theme": "crates/theme",
    "craft-fonts-build": "crates/fonts-build",
    "hayro-syntax": "vendor/hayro-syntax",
    "hayro-interpret": "vendor/hayro-interpret",
    "hayro-jbig2": "vendor/hayro-jbig2",
    "hayro-cmap": "vendor/hayro-cmap",
    "hayro-postscript": "vendor/hayro-postscript",
    "krilla": "vendor/krilla",
    "linesweeper": "vendor/linesweeper"
}

def bind(root: Path) -> None:
    vector = root / "source/vectorcraft"
    craft = root / "source/craft-libs"
    for checkout, sha in ((vector, UPSTREAM), (craft, FRAMEWORK)):
        actual = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
        if actual != sha:
            raise ValueError(f"unexpected source pin: {checkout}: {actual}")
    p = vector / "Cargo.toml"
    old = p.read_text()
    doc = tomllib.loads(old)
    framework = tomllib.loads((craft / "Cargo.toml").read_text())
    # Validate the complete pinned allowlist before changing any dependency.
    # v0.27.0's umbrella "craft" crate is a workspace member, but it is
    # no longer listed as its own workspace dependency.
    workspace = framework["workspace"]
    verified = {}
    for name, relative in PATHS.items():
        package_dir = (craft / relative).resolve()
        if not package_dir.is_relative_to(craft.resolve()):
            raise ValueError(f"framework package escapes checkout: {name}")
        entry = workspace["dependencies"].get(name, {})
        vendor = framework.get("patch", {}).get("crates-io", {}).get(name, {})
        declared = any(isinstance(e, dict) and e.get("path") == relative for e in (entry, vendor))
        member = (name == "craft" and relative == "crates/craft"
                  and any(fnmatch.fnmatchcase(relative, pattern) for pattern in workspace.get("members", []))
                  and not any(fnmatch.fnmatchcase(relative, pattern) for pattern in workspace.get("exclude", [])))
        if not declared and not member:
            raise ValueError(f"unexpected framework package path: {name}: {relative}")
        package = tomllib.loads((package_dir / "Cargo.toml").read_text())["package"]
        if package["name"] != name:
            raise ValueError(f"package identity mismatch: {name}: {package['name']}")
        verified[name] = {"path": relative, "identity": package["name"],
                          "provenance": "declared-path" if declared else "workspace-member"}
    print(f"PASS: {len(verified)}/{len(PATHS)} pinned framework package manifests and paths verified", flush=True)
    updates = []
    for section in (doc["workspace"]["dependencies"], doc["patch"]["crates-io"]):
        for name, spec in section.items():
            if not isinstance(spec, dict) or spec.get("git") != URL:
                continue
            if name not in PATHS or spec.get("rev") != FRAMEWORK:
                raise ValueError(f"unreviewed dependency: {name}: {spec}")
            relative = PATHS[name]
            assert verified[name]["path"] == relative
            candidates = [line for line in old.splitlines()
                          if line.startswith(name + " = {") and f'git = "{URL}", rev = "{FRAMEWORK}"' in line]
            if len(candidates) != 1:
                raise ValueError(f"expected exactly one root dependency anchor: {name}")
            before = candidates[0]
            after = before.replace(f'git = "{URL}", rev = "{FRAMEWORK}"',
                                   f'path = "../craft-libs/{relative}"', 1)
            updates.append((name, before, after))
    if len(updates) != len(PATHS) or {name for name, _, _ in updates} != set(PATHS):
        raise ValueError("framework dependency set drift, duplicate entry or already bound")
    new = old
    for _, before, after in updates:
        new = new.replace(before, after, 1)
    parsed = tomllib.loads(new)
    if f'git = "{URL}"' in new:
        raise ValueError("remote framework reference remains")
    for section in (parsed["workspace"]["dependencies"], parsed["patch"]["crates-io"]):
        for name, spec in section.items():
            if name in PATHS and isinstance(spec, dict) and "path" in spec:
                assert spec["path"] == "../craft-libs/" + PATHS[name]
    p.write_text(new)
    report = root.parent / "candidate-build-diagnostics" / "craft-binding-verification.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({"upstream": UPSTREAM, "framework": FRAMEWORK,
                                  "count": len(verified), "packages": verified}, indent=2) + "\n")
    print(f"PASS: {len(updates)} pinned framework dependencies use local staged sources")


def verify_metadata(root: Path, metadata: dict) -> None:
    """Use after actual cargo metadata (not --no-deps); reject remote UI crates."""
    craft = (root / "source/craft-libs").resolve()
    packages = metadata["packages"]
    for name in ("craft", "craft-ui-contract", "craft-ui-canvas"):
        found = [pkg for pkg in packages if pkg["name"] == name]
        if len(found) != 1:
            raise ValueError(f"expected one resolved package: {name}: {len(found)}")
        pkg = found[0]
        if pkg.get("source") is not None or not Path(pkg["manifest_path"]).resolve().is_relative_to(craft):
            raise ValueError(f"unpatched or nonlocal package: {name}: {pkg}")
    print("PASS: Cargo resolved the patched local Canvas and wheel runtime")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("builder", type=Path)
    parser.add_argument("--metadata", type=Path)
    args = parser.parse_args()
    if args.metadata:
        verify_metadata(args.builder, json.loads(args.metadata.read_text()))
    else:
        bind(args.builder)
