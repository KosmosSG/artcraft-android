#!/usr/bin/env python3
"""Exclude WordCraft's desktop-only nightly error dialog from Android builds."""
from pathlib import Path
import sys
import tomllib

root = Path(sys.argv[1]).resolve()
builder = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
manifest = root / "apps/wordcraft/Cargo.toml"
workspace_manifest = root / "Cargo.toml"
vendor_source = (builder / "vendor/rfd") if builder else None
vendor_target = root / "vendor/rfd"
if builder is None or not (vendor_source / "src/backend/android.rs").is_file():
    raise SystemExit("Pinned builder Android SAF rfd backend is missing; refusing registry fallback")
if not workspace_manifest.is_file():
    raise SystemExit("WordCraft workspace Cargo.toml missing; cannot patch rfd resolver")
import shutil
vendor_target.parent.mkdir(parents=True, exist_ok=True)
if vendor_target.exists():
    shutil.rmtree(vendor_target)
shutil.copytree(vendor_source, vendor_target)
main = root / "apps/wordcraft/src/main.rs"
if not manifest.is_file() or not main.is_file():
    raise SystemExit("WordCraft app manifest/main layout changed; refusing Android rfd patch")

toml = manifest.read_text(encoding="utf-8")
old_dep = 'rfd = { workspace = true }'
new_dep = """[target.'cfg(not(target_os = "android"))'.dependencies]
# rfd 0.17.2 has no Android backend; Android file operations use WordCraft's SAF services.
rfd = { workspace = true }
"""
if toml.count(old_dep) == 1:
    toml = toml.replace(old_dep, new_dep, 1)
elif new_dep not in toml:
    raise SystemExit("Expected one unconditional WordCraft rfd dependency; review upstream manifest")
tomllib.loads(toml)

source = main.read_text(encoding="utf-8")
old_block = """    if refusal_dialog(build_flavor::COMPILED, desktop_session, cfg!(target_os = "macos")) {
        if let Err(identity) = initialize_nightly_process_identity() {
            complain(format_args!("launch profile: {identity}"));
            return;
        }
        let _ = rfd::MessageDialog::new()
            .set_title("WordCraft Nightly")
            .set_description(error)
            .set_level(rfd::MessageLevel::Error)
            .set_buttons(rfd::MessageButtons::Ok)
            .show();
    }"""
new_block = """    #[cfg(not(target_os = "android"))]
    if refusal_dialog(build_flavor::COMPILED, desktop_session, cfg!(target_os = "macos")) {
        if let Err(identity) = initialize_nightly_process_identity() {
            complain(format_args!("launch profile: {identity}"));
            return;
        }
        let _ = rfd::MessageDialog::new()
            .set_title("WordCraft Nightly")
            .set_description(error)
            .set_level(rfd::MessageLevel::Error)
            .set_buttons(rfd::MessageButtons::Ok)
            .show();
    }"""
if source.count(old_block) == 1:
    source = source.replace(old_block, new_block, 1)
elif new_block not in source:
    raise SystemExit("WordCraft nightly native dialog changed; review before applying Android cfg")

manifest.write_text(toml, encoding="utf-8")
main.write_text(source, encoding="utf-8")

# WordCraft's dependency graph pulls rfd transitively from shared workspace crates.
# The builder's generic hook only scans crates/*/src and therefore misses this app's
# direct use under apps/wordcraft/src. Force the exact builder-provided Android SAF
# implementation for the whole Cargo workspace, not just the app manifest.
workspace = workspace_manifest.read_text(encoding="utf-8")
import re
patch_header = "[patch.crates-io]"
rfd_entry = 'rfd = { path = "vendor/rfd" }'
if rfd_entry not in workspace:
    if patch_header in workspace:
        workspace = workspace.replace(patch_header, patch_header + "\\n" + rfd_entry, 1)
    else:
        workspace = workspace.rstrip() + "\\n\\n" + patch_header + "\\n" + rfd_entry + "\\n"
parsed = tomllib.loads(workspace)
assert parsed.get("patch", {}).get("crates-io", {}).get("rfd", {}).get("path") == "vendor/rfd"
workspace_manifest.write_text(workspace, encoding="utf-8")
assert (vendor_target / "src/backend/android.rs").is_file()
assert "artcraft_saf::pick" in (vendor_target / "src/backend/android.rs").read_text(encoding="utf-8")
print("PASS: workspace rfd resolves to pinned builder Android SAF backend; desktop nightly dialog is cfg-gated")
