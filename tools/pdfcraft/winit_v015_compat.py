"""PDFCraft v0.15/v0.17/v0.18/v0.19/v0.20/v0.21.1/v0.22.0/v0.23.2 candidate-only pinned winit/Android input compatibility.

The shared builder's old vendored winit lacks the IME API required by the
immutable egui-winit revision in PDFCraft v0.15/v0.17/v0.18/v0.19/v0.20/v0.21.1/v0.22.0/v0.23.2. Start with the exact official
Storytold winit commit, then retain the existing Android mouse/scroll/hover
backend with only the upstream Android IME stubs restored.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

PIN = "a517b3846ee8457d84ee4975110bfda6797c44dc"
PIN_V0232 = "0dfcec0eb62fda5904137a63a6dd0c3d83295f45"
EGUI_PIN = "6d518fc799681571963842f95b55a6b68431b15a"
REMOTE = "https://github.com/storytold/winit.git"


def with_ime_api(android_mod: str) -> str:
    if "pub fn reset_ime_with_request" in android_mod or "pub fn reset_ime(" in android_mod:
        raise ValueError("Android IME API already changed; review the overlay")
    if "MotionAction::Scroll" not in android_mod or "MotionAction::HoverMove" not in android_mod:
        raise ValueError("Mouse/hover/scroll overlay is missing")
    anchor = "    pub fn set_ime_purpose(&self, _purpose: ImePurpose) {}\n"
    if android_mod.count(anchor) != 1:
        raise ValueError("Android winit IME insertion anchor changed")
    return android_mod.replace(
        anchor,
        anchor + "\n    pub fn reset_ime(&self) {}\n\n"
        "    #[inline]\n    pub fn reset_ime_with_request(&self, _request_id: u64) {}\n",
        1,
    )


def with_passive_stylus_hover(android_mod: str) -> str:
    """Forward pen HOVER_ENTER/MOVE/EXIT as winit cursor events, never as touch.

    The existing Android pointer_class excludes styluses and erasers, which
    means a Magic-Pencil hover does not generate CursorMoved or wake egui
    before the first physical contact. Only widen the hover match arm:
    pen DOWN/UP/MOVE remains in the original touch/pressure pipeline.
    """
    anchor = (
        "                    MotionAction::HoverMove\n"
        "                    | MotionAction::HoverEnter\n"
        "                    | MotionAction::HoverExit\n"
        "                        if pointer_class =>"
    )
    if android_mod.count(anchor) != 1:
        raise ValueError("PDFCraft pen-hover insertion anchor changed or already patched")
    return android_mod.replace(
        anchor,
        anchor.replace("if pointer_class =>",
                       "if pointer_class || matches!(tool_type, ToolType::Stylus | ToolType::Eraser) =>"),
        1,
    )


def prepare(source: Path, builder_android: Path) -> None:
    raw = (source / "Cargo.toml").read_text()
    data = tomllib.loads(raw)
    if data["workspace"]["package"]["version"] not in ("0.15.0", "0.17.0", "0.18.0", "0.19.0", "0.20.0", "0.21.1", "0.22.0", "0.23.2"):
        raise ValueError("Only audited official PDFCraft v0.15.0/v0.17.0/v0.18.0/v0.19.0/v0.20.0/v0.21.1/v0.22.0/v0.23.2 are supported")
    patches = data["patch"]["crates-io"]
    pin = PIN_V0232 if data["workspace"]["package"]["version"] == "0.23.2" else PIN
    if patches["winit"].get("rev") != pin or patches["winit"].get("git") != REMOTE:
        raise ValueError("PDFCraft official winit source pin changed")
    expected_egui = ("f5025284445ea19c35f746d96fc0b75468b3f560" if data["workspace"]["package"]["version"] == "0.23.2" else "725a39fca940f77149ffbb9c58eef405a16997bc" if data["workspace"]["package"]["version"] in ("0.21.1", "0.22.0") else EGUI_PIN)
    if patches["egui"].get("rev") != expected_egui:
        raise ValueError("PDFCraft official egui source pin changed")
    vendor = source / "vendor" / "winit"
    if not vendor.is_dir():
        raise ValueError("Missing PDFCraft vendor/winit staging directory")
    overlay = with_ime_api((builder_android / "mod.rs").read_text())
    # PDFCraft-only: do not replace the shared Android keyboard/mouse backend.
    from android_input_patch import patch as patch_android_input
    overlay = patch_android_input(overlay)
    from android_onefinger_patch import patch as patch_onefinger
    from android_trackpad_patch import patch as patch_trackpad
    overlay = patch_trackpad(patch_onefinger(overlay))
    # Stylus hover must enter winit's CursorMoved stream to wake egui from
    # the very first pre-contact hover; leave contact and mouse paths intact.
    overlay = with_passive_stylus_hover(overlay)
    if pin == PIN_V0232:
        anchor = "                    Keycode::VolumeUp | Keycode::VolumeDown"
        if overlay.count(anchor) != 1:
            raise ValueError("NativeActivity system-key route changed")
        # KEY_ESC has Linux scan code 1. Some keyboard maps emit Android
        # Back directly for it. Treat that physical key as Escape, not the
        # system navigation command. Leave real Back unhandled for Activity.
        overlay = overlay.replace(anchor,
            "                    Keycode::Back if key.scan_code() != 1 => input_status = InputStatus::Unhandled,\n" + anchor)
        escape_anchor = "                    keycode => {\n                        let state = match key.action() {"
        if overlay.count(escape_anchor) != 1:
            raise ValueError("NativeActivity keyboard route changed")
        overlay = overlay.replace(escape_anchor,
            "                    keycode => {\n"
            "                        let keycode = if keycode == Keycode::Back { Keycode::Escape } else { keycode };\n"
            "                        let state = match key.action() {", 1)
    keycodes = (builder_android / "keycodes.rs").read_bytes()
    with tempfile.TemporaryDirectory(prefix=".pdfcraft-winit-", dir=vendor.parent) as temp:
        pinned = Path(temp) / "pinned"
        subprocess.run(["git", "init", "-q", str(pinned)], check=True)
        subprocess.run(
            ["git", "-C", str(pinned), "fetch", "--depth=1", REMOTE, pin], check=True
        )
        subprocess.run(
            ["git", "-C", str(pinned), "checkout", "-q", "--detach", "FETCH_HEAD"], check=True
        )
        actual = subprocess.check_output(
            ["git", "-C", str(pinned), "rev-parse", "HEAD"], text=True
        ).strip()
        if actual != pin:
            raise ValueError("Pinned Storytold winit commit did not match")
        if "ImeResetCompleted" not in (pinned / "src/event.rs").read_text():
            raise ValueError("Official winit missing IME completion event")
        if "pub fn reset_ime_with_request" not in (pinned / "src/window.rs").read_text():
            raise ValueError("Official winit missing IME reset API")
        if tomllib.loads((pinned / "Cargo.toml").read_text())["package"]["version"] != "0.30.13":
            raise ValueError("Pinned winit crate version changed")
        shutil.copyfile(Path(__file__).with_name("input_metrics.rs"), pinned / "src/pdfcraft_input.rs")
        lib = pinned / "src/lib.rs"
        lib.write_text(lib.read_text() + '\n#[cfg(target_os = "android")]\npub mod pdfcraft_input;\n')
        target = pinned / "src/platform_impl/android"
        (target / "mod.rs").write_text(overlay)
        (target / "keycodes.rs").write_bytes(keycodes)
        # Only the disposable candidate's generated source tree is replaced.
        shutil.rmtree(vendor)
        shutil.move(str(pinned), str(vendor))
    print("Pinned Android mouse/hover overlay, IME API, PDFCraft 2-finger scroll and hardware key metadata restored")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: winit_v015_compat.py SOURCE_ROOT BUILDER_ANDROID_DIR")
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
