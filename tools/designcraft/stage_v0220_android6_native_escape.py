#!/usr/bin/env python3
"""DesignCraft Android.6 build 3: consume hardware Escape before native fallback."""
from pathlib import Path
import sys

def once(path, old, new):
    s = path.read_text()
    assert s.count(old) == 1, (str(path), old, s.count(old))
    path.write_text(s.replace(old, new, 1))

def main(android):
    root = android.parents[1]
    assert root.name == "designcraft"
    vendor = root / "vendor/android-activity"
    lib = vendor / "src/lib.rs"
    native = vendor / "src/native_activity/mod.rs"
    policy = Path(__file__).with_name("dc_editor_escape_policy.rs")
    (vendor / "src/dc_editor_escape_policy.rs").write_bytes(policy.read_bytes())
    with lib.open("a") as f:
        f.write("""
#[cfg(feature = "native-activity")]
mod dc_editor_escape_policy;
#[cfg(feature = "native-activity")]
static DC_EDITOR_ESCAPE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
#[cfg(feature = "native-activity")]
pub fn dc_editor_escape_capture(code: i32, source: i32, device: i32, scan: i32, flags: i32, action: i32, repeat: i32) -> bool {
    if !dc_editor_escape_policy::dc_is_editor_escape(code, source, device, scan, flags) { return false; }
    if action == 0 && repeat == 0 {
        DC_EDITOR_ESCAPE.store(true, std::sync::atomic::Ordering::Release);
        log::info!("DesignCraft editor Escape consumed in NativeActivity code={code} scan={scan}");
    }
    true
}
#[cfg(feature = "native-activity")]
pub fn dc_editor_escape_take() -> bool {
    DC_EDITOR_ESCAPE.swap(false, std::sync::atomic::Ordering::AcqRel)
}
""")
    once(native, "            if let Some(ndk_event) = queue.pre_dispatch(ndk_event) {", """            // Consume Escape before IME pre-dispatch and before unhandled-key fallback.
            if let ndk::event::InputEvent::KeyEvent(ref key) = ndk_event {
                let raw = key.ptr().as_ptr();
                if crate::dc_editor_escape_capture(
                    unsafe { ndk_sys::AKeyEvent_getKeyCode(raw) },
                    unsafe { ndk_sys::AInputEvent_getSource(raw) },
                    unsafe { ndk_sys::AInputEvent_getDeviceId(raw) },
                    unsafe { ndk_sys::AKeyEvent_getScanCode(raw) },
                    unsafe { ndk_sys::AKeyEvent_getFlags(raw) },
                    unsafe { ndk_sys::AKeyEvent_getAction(raw) },
                    unsafe { ndk_sys::AKeyEvent_getRepeatCount(raw) }
                ) {
                    queue.finish_event(ndk_event, true);
                    return true;
                }
            }
            if let Some(ndk_event) = queue.pre_dispatch(ndk_event) {""")
    java, = (android / "java").rglob("DesignCraftActivity.java")
    once(java, "        if (event == null || event.getKeyCode() != KeyEvent.KEYCODE_ESCAPE) return false;", """        if (event == null) return false;
        boolean keyboardBackFallback = event.getKeyCode() == KeyEvent.KEYCODE_BACK
            && event.getDeviceId() > 0
            && event.isFromSource(android.view.InputDevice.SOURCE_KEYBOARD)
            && (event.getScanCode() == 1 || (event.getFlags() & 0x400) != 0);
        if (event.getKeyCode() != KeyEvent.KEYCODE_ESCAPE && !keyboardBackFallback) return false;""")
    wrapper = android / "src/v016_android.rs"
    once(wrapper, "    let mut escape = bridge.dc_escape_action().is_ok_and(|value| value != 0);", """    let native_escape = android_activity::dc_editor_escape_take();
    let java_escape = bridge.dc_escape_action().is_ok_and(|value| value != 0);
    let mut escape = native_escape || java_escape;""")
    assert "queue.finish_event(ndk_event, true)" in native.read_text()
    assert "moveTaskToBack(true)" in java.read_text()
    print("PASS: native Escape handled before pre-dispatch, Java keyboard fallback guarded, system Back preserved")

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
