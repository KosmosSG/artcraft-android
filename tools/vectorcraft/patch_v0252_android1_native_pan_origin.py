"""Tag actual native pan callbacks without relying on frame-wide packet counts.

Apply AFTER the reviewed Android.1 native-trackpad patch in a disposable winit
tree. This stages a provenance transport only; it does not change callback
payloads, gesture math, signs, cursor movement, pen handling, or touch events.
The egui-winit consumer must read the tag synchronously during the callback.
"""
from pathlib import Path
import argparse

GLASS = '''                            GestureStep::Pan(delta) => {
                                trace!("Two-finger scroll {device_id:?} {delta:?}");'''
GLASS_TAGGED = '''                            GestureStep::Pan(delta) => {
                                let _vc_pan_origin = crate::platform::android::vc_pan_scope(
                                    crate::platform::android::VcPanOrigin::Glass);
                                trace!("Two-finger scroll {device_id:?} {delta:?}");'''
PAD = '''                                crate::platform::android::vc_pad_note(route);
                                callback(event::Event::WindowEvent {
                                    window_id,
                                    event: event::WindowEvent::MouseWheel {'''
PAD_TAGGED = '''                                crate::platform::android::vc_pad_note(route);
                                let _vc_pan_origin = crate::platform::android::vc_pan_scope(
                                    crate::platform::android::VcPanOrigin::Trackpad);
                                callback(event::Event::WindowEvent {
                                    window_id,
                                    event: event::WindowEvent::MouseWheel {'''
API = """
// VectorCraft v0.25.2 per-callback source identity.
mod vc_pan_origin;
pub use vc_pan_origin::{VcPanOrigin, vc_pan_origin, vc_pan_gain, vc_glass_pan_total, vc_glass_canvas_applied_total};
pub(crate) use vc_pan_origin::vc_pan_scope;
"""


def patch(winit: Path) -> None:
    native = winit / "src/platform_impl/android/mod.rs"
    platform = winit / "src/platform/android.rs"
    module = winit / "src/platform/android/vc_pan_origin.rs"
    source, api = native.read_text(), platform.read_text()
    if module.exists() or "vc_pan_scope" in source or "mod vc_pan_origin;" in api:
        raise ValueError("packet provenance already present")
    if "vc_glass_pan_note();" in source:
        raise ValueError("legacy frame counter already installed; do not combine")
    for before in (GLASS, PAD):
        if source.count(before) != 1:
            raise ValueError(f"native pan anchor mismatch: {before[:80]}")
    generated = source.replace(GLASS, GLASS_TAGGED, 1).replace(PAD, PAD_TAGGED, 1)
    # Removing exactly our tags restores the original source byte-for-byte.
    assert generated.replace(GLASS_TAGGED, GLASS, 1).replace(PAD_TAGGED, PAD, 1) == source
    helper = Path(__file__).with_name("native_pan_origin_v0252.rs").read_text()
    module.parent.mkdir(parents=True, exist_ok=True)
    module.write_text(helper)
    native.write_text(generated)
    platform.write_text(api + API)
    print("PASS: glass and trackpad pan callbacks have independent scoped provenance")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("winit", type=Path)
    patch(parser.parse_args().winit)
