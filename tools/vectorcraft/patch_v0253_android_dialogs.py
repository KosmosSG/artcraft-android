"""Keep Craft's save-flow types and UI, but exclude its desktop rfd backend on Android."""
from pathlib import Path
import tomllib

def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f"Android dialogs anchor drift: {old!r}")
    return s.replace(old, new, 1)

def patch(root: Path):
    dialogs = root / "source/craft-libs/crates/dialogs"
    manifest = dialogs / "Cargo.toml"
    old = manifest.read_text()
    dep = 'rfd = { version = "0.17.2", default-features = false, features = ["xdg-portal"] }'
    new = once(old, dep, """# Android supplies Files through the installed host/SAF service, not rfd.
[target.'cfg(not(target_os = "android"))'.dependencies]
""" + dep)
    parsed = tomllib.loads(new)
    assert "rfd" not in parsed["dependencies"]
    assert parsed["target"]['cfg(not(target_os = "android"))']["dependencies"]["rfd"]["version"] == "0.17.2"
    lib = dialogs / "src/lib.rs"
    code = once(lib.read_text(), "mod native;\n", """#[cfg(not(target_os = "android"))]
mod native;
#[cfg(target_os = "android")]
#[path = "native_android.rs"]
mod native;
""")
    # A legacy desktop FilePanels instance must never fabricate a picked path,
    # overwrite authorization, or cancellation. All supported document picking
    # is handled by AndroidHostFiles, installed on the actual app Host.
    fallback = """//! Android deliberately has no desktop-native dialog backend.
//! The app installs its SAF-backed Files service instead of FilePanels.
use raw_window_handle::{HasDisplayHandle, HasWindowHandle};
use crate::{Answer, Reply, Request, SaveHint};

#[derive(Default)]
pub(crate) struct Shown;

impl Shown {
    pub(crate) fn cancel_save(&mut self) {
        // There is no native desktop dialog in flight.
    }
}

pub(crate) fn show<W: HasWindowHandle + HasDisplayHandle>(
    _request: Request, _hint: SaveHint, _parent: Option<&W>, reply: Reply,
) -> Shown {
    reply.send(Answer::Unavailable(
        "Desktop file or message dialog is unavailable on Android; use the app's native file service or in-app dialog.".into()
    ));
    Shown
}
"""
    host = (root / "adapters/vectorcraft/src/lib.rs").read_text()
    files = (root / "adapters/vectorcraft/src/android_host_v0252.rs").read_text()
    assert "app.host.with_files(host_files.clone())" in host
    assert "app.host.as_ref().clone().install(ctx)" in host
    assert "self.host_files.pump(ctx);" in host
    for anchor in ("self.bridge.request_open(", "self.bridge.request_save(",
                   "self.bridge.request_save_formats(", "write_mobile(&bridge, path_str, &bytes)"):
        assert anchor in files, anchor
    assert not (dialogs / "src/native_android.rs").exists()
    manifest.write_text(new)
    lib.write_text(code)
    (dialogs / "src/native_android.rs").write_text(fallback)
    print("PASS: desktop rfd excluded on Android; shared save flow and installed genuine SAF file service retained")
