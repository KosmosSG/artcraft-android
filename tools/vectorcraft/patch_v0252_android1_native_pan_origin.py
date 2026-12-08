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
    # NativeActivity may deliver pen packets only to its native input queue.
    # Observe genuine stylus hover and barrel-button edges there, independently
    # of the Java SurfaceView listener. Do not classify fingers or mice as pens.
    pen_anchor = "                let device = device_kind::classify("
    assert generated.count(pen_anchor) == 1
    generated = generated.replace(pen_anchor, """                let vc_pen = matches!(tool_type, ToolType::Stylus | ToolType::Eraser);
                let vc_action = motion_event.action();
                let vc_pen_button = vc_pen && matches!(motion_event.action_button(),
                    Button::StylusPrimary | Button::StylusSecondary);
                if vc_pen {
                    let buttons = motion_event.button_state();
                    let held = buttons.stylus_primary() || buttons.stylus_secondary();
                    let hover = matches!(vc_action, MotionAction::HoverEnter | MotionAction::HoverMove);
                    let edge = matches!(vc_action, MotionAction::ButtonPress | MotionAction::ButtonRelease);
                    if hover || edge {
                        crate::platform::android::vc_pen_observe(hover, held || (vc_pen_button && vc_action == MotionAction::ButtonPress));
                    } else if matches!(vc_action, MotionAction::HoverExit | MotionAction::Down | MotionAction::Cancel) {
                        crate::platform::android::vc_pen_clear();
                    }
                } else {
                    crate::platform::android::vc_pen_clear();
                }
""" + pen_anchor, 1)
    button_anchor = "                    MotionAction::ButtonPress | MotionAction::ButtonRelease if pointer_class => {"
    assert generated.count(button_anchor) == 1
    generated = generated.replace(button_anchor, """                    MotionAction::ButtonPress | MotionAction::ButtonRelease
                        if vc_pen_button && crate::platform::android::vc_pen_hovering() && crate::platform::android::vc_pen_wheel_enabled() => {}
""" + button_anchor, 1)
    pen_api = """
// VectorCraft: native hover and side-button state (no synthetic key or click).
static VC_PEN_ENABLED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
pub fn vc_pen_set_enabled(enabled: bool) {
    VC_PEN_ENABLED.store(enabled, std::sync::atomic::Ordering::Release);
    if !enabled { let _ = vc_pen_motion_take(); }
}
pub fn vc_pen_wheel_enabled() -> bool {
    VC_PEN_ENABLED.load(std::sync::atomic::Ordering::Acquire)
}
static VC_PEN: std::sync::Mutex<(bool, bool, bool)> = std::sync::Mutex::new((false, false, false));
pub(crate) fn vc_pen_observe(hover: bool, held: bool) {
    if let Ok(mut state) = VC_PEN.lock() {
        state.0 |= hover;
        if state.0 && held && !state.1 && vc_pen_wheel_enabled() { state.2 = true; }
        state.1 = held;
    }
}
pub(crate) fn vc_pen_clear() {
    if let Ok(mut state) = VC_PEN.lock() {
        state.0 = false;
        state.1 = false;
    }
}
pub fn vc_pen_hovering() -> bool {
    VC_PEN.lock().map(|state| state.0).unwrap_or(false)
}
pub fn vc_pen_motion_take() -> bool {
    VC_PEN.lock().map(|mut state| std::mem::take(&mut state.2)).unwrap_or(false)
}
"""
    native.write_text(generated)
    platform.write_text(api + API + pen_api)
    print("PASS: glass and trackpad pan callbacks have independent scoped provenance")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("winit", type=Path)
    patch(parser.parse_args().winit)
