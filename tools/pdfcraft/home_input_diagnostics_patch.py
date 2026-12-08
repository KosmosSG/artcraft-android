#!/usr/bin/env python3
"""Instrument the PDFCraft v0.23.2 home-tile activation path on Android only."""
from pathlib import Path
import sys
import tomllib

src = Path(sys.argv[1])
version = tomllib.loads((src / "Cargo.toml").read_text())["workspace"]["package"]["version"]
if version != "0.23.2":
    raise SystemExit(f"Expected PDFCraft 0.23.2, found {version}")

path = src / "crates/ui-egui/src/home.rs"
text = path.read_text()
marker = "PDFCRAFT_ANDROID_HOME_INPUT_DIAGNOSTICS"
if marker in text:
    for required in ("android_home_input_snapshot", "PDFCRAFT_HOME_TILE_ACTIVATIONS",
                     "PDFCRAFT_HOME_OPEN_TILE_ACTIVATIONS", "PDFCRAFT_HOME_OPEN_DISPATCHES",
                     "pub fn android_home_input_snapshot"):
        if required not in text:
            raise SystemExit("Incomplete PDFCraft home input diagnostics patch")
    print("PASS: PDFCraft home activation diagnostics already applied")
    raise SystemExit(0)

anchor = 'const RECOMMENDED: [&str; 5] = ["organize", "comment", "form", "edit", "protect"];'
addition = """// PDFCRAFT_ANDROID_HOME_INPUT_DIAGNOSTICS: count the actual home collection events,
// not merely native/egui input delivery. Android-only and privacy-safe.
#[cfg(target_os = "android")]
static PDFCRAFT_HOME_TILE_ACTIVATIONS: std::sync::atomic::AtomicU64 =
    std::sync::atomic::AtomicU64::new(0);
#[cfg(target_os = "android")]
static PDFCRAFT_HOME_OPEN_TILE_ACTIVATIONS: std::sync::atomic::AtomicU64 =
    std::sync::atomic::AtomicU64::new(0);
#[cfg(target_os = "android")]
static PDFCRAFT_HOME_OPEN_DISPATCHES: std::sync::atomic::AtomicU64 =
    std::sync::atomic::AtomicU64::new(0);
#[cfg(target_os = "android")]
pub(crate) fn android_home_input_snapshot() -> (u64, u64, u64) {
    use std::sync::atomic::Ordering::Relaxed;
    (PDFCRAFT_HOME_TILE_ACTIVATIONS.load(Relaxed),
     PDFCRAFT_HOME_OPEN_TILE_ACTIVATIONS.load(Relaxed),
     PDFCRAFT_HOME_OPEN_DISPATCHES.load(Relaxed))
}

""" + anchor
if text.count(anchor) != 1:
    raise SystemExit("PDFCraft home RECOMMENDED anchor changed")
text = text.replace(anchor, addition, 1)

event_anchor = "        if let CollectionEvent::Activate(key) = event {"
if text.count(event_anchor) != 1:
    raise SystemExit("PDFCraft home activation event anchor changed")
text = text.replace(event_anchor, event_anchor + """
            #[cfg(target_os = "android")]
            PDFCRAFT_HOME_TILE_ACTIVATIONS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);""", 1)

open_anchor = """            } else if key == groups.len() {
                asked.borrow_mut().push(Asked::Open);"""
if text.count(open_anchor) != 1:
    raise SystemExit("PDFCraft home Open tile anchor changed")
text = text.replace(open_anchor, """            } else if key == groups.len() {
                #[cfg(target_os = "android")]
                PDFCRAFT_HOME_OPEN_TILE_ACTIVATIONS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                asked.borrow_mut().push(Asked::Open);""", 1)

dispatch_anchor = "            Asked::Open => app.open_dialog(),"
if text.count(dispatch_anchor) != 1:
    raise SystemExit("PDFCraft home Open dispatch anchor changed")
text = text.replace(dispatch_anchor, """            Asked::Open => {
                #[cfg(target_os = "android")]
                PDFCRAFT_HOME_OPEN_DISPATCHES.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                app.open_dialog();
            }""", 1)

path.write_text(text)

# Export the counters through PdfCraftApp; the Android launcher owns the diagnostic panel.
export_anchor = "pub mod folders_ui;"
if text.count(export_anchor) != 1:
    raise SystemExit("PDFCraft home module export anchor changed")
export_impl = """
#[cfg(target_os = "android")]
impl PdfCraftApp {
    pub fn android_home_input_snapshot(&self) -> (u64, u64, u64) {
        android_home_input_snapshot()
    }
}
"""
text = text.replace(export_anchor, export_anchor + "\n" + export_impl, 1)
path.write_text(text)
print("PASS: PDFCraft Android home tile counters and PdfCraftApp snapshot API installed")
