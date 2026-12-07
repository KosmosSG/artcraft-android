"""Compile actual upstream ResetBridge against the pinned egui types.

Only the winit event enum is mocked; no JNI/device behavior is claimed.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

here = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(prefix="vc-ime-reset-tests-") as tmp:
    root = Path(tmp)
    (root / "src").mkdir()
    shutil.copyfile(here / "ime_reset_v0252.rs", root / "src/vc_ime_reset.rs")
    shutil.copyfile(here / "pointer_repaint_v0252.rs", root / "src/vc_pointer_repaint.rs")
    (root / "Cargo.toml").write_text('''[package]
name = "vc-ime-reset-tests"
version = "0.1.0"
edition = "2024"
[dependencies]
egui = { git = "https://github.com/storytold/egui.git", rev = "8358d9ab9e0313462ffdb5bdc6980014c65d2a10" }
''')
    (root / "src/lib.rs").write_text('''extern crate self as winit;
pub mod event {
    pub enum WindowEvent { ImeResetCompleted { request_id: u64 }, Ime(Ime) }
    pub enum Ime { Enabled, Disabled }
    #[derive(Clone, Copy)]
    pub enum MouseButton { Left, Right, Middle, Back, Forward, Other(u16) }
}
mod vc_ime_reset;
mod vc_pointer_repaint;
''')
    subprocess.run(["cargo", "test", "--manifest-path", str(root / "Cargo.toml")], check=True)
