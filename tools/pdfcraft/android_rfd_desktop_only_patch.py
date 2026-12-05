#!/usr/bin/env python3
"""Keep PDFCraft's startup error dialog on desktop only; Android reports through its launcher/logs.

PDFCraft v0.23.2 calls rfd::MessageDialog from the desktop executable's
nightly-profile refusal path. Android uses the builder's SAF bridge and has no
native rfd message-dialog backend. This narrowly cfg-gates only that dialog;
desktop behavior and the underlying error handling remain unchanged.
"""
from pathlib import Path
import sys
import tomllib

src = Path(sys.argv[1])
version = tomllib.loads((src / "Cargo.toml").read_text())["workspace"]["package"]["version"]
if version != "0.23.2":
    raise SystemExit(f"Expected PDFCraft 0.23.2, found {version}; review the rfd dialog port")

main = src / "apps/pdfcraft/src/main.rs"
content = main.read_text()
old = """        let _ = rfd::MessageDialog::new()
            .set_title("PdfCraft Nightly")
            .set_description(error)
            .set_level(rfd::MessageLevel::Error)
            .set_buttons(rfd::MessageButtons::Ok)
            .show();
"""
new = """        // Android reports launch errors through its host/log path; rfd has no native
        // Android message-dialog backend. Keep the native dialog on desktop targets.
        #[cfg(not(target_os = "android"))]
        {
            let _ = rfd::MessageDialog::new()
                .set_title("PdfCraft Nightly")
                .set_description(error)
                .set_level(rfd::MessageLevel::Error)
                .set_buttons(rfd::MessageButtons::Ok)
                .show();
        }
"""
if new not in content:
    count = content.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one desktop rfd error dialog anchor; found {count}")
    content = content.replace(old, new, 1)
    main.write_text(content)

check = main.read_text()
if check.count("#[cfg(not(target_os = \"android\"))]") != 1 or "rfd::MessageDialog::new()" not in check:
    raise SystemExit("Android-only rfd dialog guard did not verify")
print("PASS: rfd startup error dialog is desktop-only; Android SAF path remains unchanged")
