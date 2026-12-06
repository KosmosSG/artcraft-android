#!/usr/bin/env python3
"""Exclude WordCraft's desktop-only nightly error dialog from Android builds."""
from pathlib import Path
import sys
import tomllib

root = Path(sys.argv[1]).resolve()
manifest = root / "apps/wordcraft/Cargo.toml"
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
print("PASS: WordCraft rfd remains available on desktop; Android uses SAF and stderr only")
