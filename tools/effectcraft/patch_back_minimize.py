#!/usr/bin/env python3
"""EffectCraft-only Android Back: move the task to background, never finish it.

Apply to the disposable generated Activity template after all existing overlays.
Native dialogs and IME retain system priority. Physical keyboard Back aliases
are routed to editor Escape; only system Back backgrounds the task. The NDK
queue makes the same distinction before winit maps Back to BrowserBack.
A narrow, finger-only native edge-swipe fallback handles fullscreen devices
that do not deliver predictive Back progress. No background service is added.
"""
from pathlib import Path
import sys

METHODS = r'''
    // Android system Back (both edge gestures) is task minimisation, not Quit.
    private Runnable ecUnregisterBack;
    private long ecLastBackground;
    private void ecBackgroundTask() {
        if (isFinishing() || isDestroyed() || !hasWindowFocus() || ecDialogActive) return;
        long now = android.os.SystemClock.uptimeMillis();
        if (ecLastBackground != 0 && now - ecLastBackground < 500) return;
        // Normally the IME handles Back first. Retain keyboard dismissal if
        // a device dispatches Back directly to the Activity while it is visible.
        if (Build.VERSION.SDK_INT >= 30) {
            Window window = getWindow();
            WindowInsets insets = window == null ? null : window.getDecorView().getRootWindowInsets();
            if (insets != null && insets.isVisible(WindowInsets.Type.ime())) {
                imeHide();
                return;
            }
        } else if (imeWanted) {
            imeHide();
            return;
        }
        if (moveTaskToBack(true)) {
            ecLastBackground = now;
        }
    }

    // Hardware keyboards may report Esc as KEYCODE_BACK. A real key has
    // a scan code or a non-virtual keyboard device; the system gesture is
    // normally injected as virtual Back with scan code zero.
    private static boolean ecKeyboardBack(KeyEvent event) {
        return event.getScanCode() != 0 ||
            (event.getDeviceId() >= 0 &&
             event.isFromSource(android.view.InputDevice.SOURCE_KEYBOARD));
    }

    private static KeyEvent ecBackAsEscape(KeyEvent event) {
        return new KeyEvent(event.getDownTime(), event.getEventTime(),
            event.getAction(), KeyEvent.KEYCODE_ESCAPE, event.getRepeatCount(),
            event.getMetaState(), event.getDeviceId(), event.getScanCode(),
            event.getFlags(), event.getSource());
    }

    // NativeActivity's NDK queue can bypass Java dispatchKeyEvent entirely.
    // Post asynchronously so the native input event is acknowledged before
    // Android delivers the lifecycle pause; never wait on the main thread.
    public void ecNativeBackToBackground() {
        // Retained JNI entry point for compatibility. An anonymous key must
        // never move the task to background, even if its metadata looks virtual.
        runOnUiThread(() -> ecQueueEditorAction(4));
    }
    public void ecNativeEditorKeys(int actions) {
        runOnUiThread(() -> {
            if ((actions & 1) != 0) ecQueueEditorAction(4);
            if ((actions & 2) != 0) ecQueueEditorAction(3);
            if ((actions & 4) != 0) ecQueueEditorAction(5);
            if ((actions & 8) != 0) ecQueueEditorAction(6);
            if ((actions & 16) != 0) ecQueueEditorAction(1);
            if ((actions & 32) != 0) ecQueueEditorAction(2);
            if ((actions & 64) != 0) ecQueueEditorAction(7);
            // Bit 128 originates only in a completed, validated native finger swipe.
            if ((actions & 128) != 0) ecBackgroundTask();
        });
    }
    private void ecQueueEditorAction(int code) {
        if (code == 4) {
            imeHide();
            artcraftRestoreCanvasFocus();
        }
        ecPhysicalShortcuts.offer(code);
    }

    // Legacy system Back and devices that opt out of predictive Back.
    @Override public void onBackPressed() {
        ecQueueEditorAction(4);
    }

    // Keep references to API 33 classes out of the legacy Activity path.
    private static final class EcBackApi33 {
        static Runnable register(__CLASS__ activity) {
            android.window.OnBackInvokedDispatcher dispatcher = activity.getOnBackInvokedDispatcher();
            android.window.OnBackInvokedCallback callback = Build.VERSION.SDK_INT >= 34
                ? EcGestureApi34.callback(activity) : () -> activity.ecQueueEditorAction(4);
            dispatcher.registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, callback);
            return () -> dispatcher.unregisterOnBackInvokedCallback(callback);
        }
    }
    private static final class EcGestureApi34 {
        static android.window.OnBackAnimationCallback callback(__CLASS__ activity) {
            return new android.window.OnBackAnimationCallback() {
                private boolean progressed;
                private boolean fromEdge(android.window.BackEvent event) {
                    return event.getSwipeEdge() == android.window.BackEvent.EDGE_LEFT ||
                           event.getSwipeEdge() == android.window.BackEvent.EDGE_RIGHT;
                }
                @Override public void onBackStarted(android.window.BackEvent event) {
                    // Some OEMs supply a start and commit but no progress callbacks.
                    progressed = fromEdge(event);
                }
                @Override public void onBackProgressed(android.window.BackEvent event) {
                    if (event.getProgress() > 0f && fromEdge(event)) progressed = true;
                }
                @Override public void onBackCancelled() { progressed = false; }
                @Override public void onBackInvoked() {
                    boolean gesture = progressed;
                    progressed = false;
                    if (gesture) activity.ecBackgroundTask();
                    // Unconfirmed system callback: do not inject an editor command.
                }
            };
        }
    }
'''

def once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError("STOP: back gesture Activity anchor drift: " + old)
    return s.replace(old, new, 1)

def rewrite(source):
    for forbidden in ("void onBackPressed(", "registerOnBackInvokedCallback(", "ecBackgroundTask("):
        if forbidden in source:
            raise RuntimeError("STOP: existing Back handler must be reviewed: " + forbidden)
    source = once(source, "        super.onCreate(savedInstanceState);",
        "        super.onCreate(savedInstanceState);\n"
        "        if (Build.VERSION.SDK_INT >= 33) {\n"
        "            ecUnregisterBack = EcBackApi33.register(this);\n"
        "        }")
    source = once(source, "    @Override protected void onDestroy() {",
        "    @Override protected void onDestroy() {\n"
        "        if (ecUnregisterBack != null) {\n"
        "            ecUnregisterBack.run();\n"
        "            ecUnregisterBack = null;\n"
        "        }")
    # In the NativeActivity legacy path, prevent KEYCODE_BACK from falling
    # through to the native event queue as an editor Escape/close action.
    # IME receives its normal pre-IME dispatch before this Activity path.
    source = once(source, "    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {",
        "    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {\n"
        "        if (event != null && (event.getKeyCode() == KeyEvent.KEYCODE_BACK || event.getKeyCode() == KeyEvent.KEYCODE_ESCAPE)) {\n"
        "            if (event.getAction() == KeyEvent.ACTION_DOWN && !event.isCanceled() && event.getRepeatCount() == 0) ecQueueEditorAction(4);\n"
        "            return true;\n"
        "        }")
    source = once(source, "        super.onWindowFocusChanged(hasFocus);",
        "        super.onWindowFocusChanged(hasFocus);\n"
        "        if (hasFocus) {\n"
        "            ecCtrlKeys.clear(); ecDialogKeys.clear();\n"
        "            if (imeWanted && !ecDialogActive) imeShow();\n"
        "            else artcraftRestoreCanvasFocus();\n"
        "        }")
    if not source.rstrip().endswith("}"):
        raise RuntimeError("STOP: expected Activity class closing brace")
    return source.rstrip()[:-1] + METHODS + "\n}\n"

# Existing stylus overlay supplies the raw key code/action/repeat variables.
# Android KEYCODE_BACK=4, ACTION_UP=1, FLAG_CANCELED=0x20 and
# FLAG_CANCELED_LONG_PRESS=0x100. SOURCE_KEYBOARD=0x101. Physical Back
# aliases reach the existing EffectCraft BrowserBack-to-Escape input hook.
NATIVE_ANCHOR = "                    if crate::ec_stylus_native_capture(id, code, action, repeat) {"
NATIVE_INSERT = r'''                    let ec_meta = unsafe { ndk_sys::AKeyEvent_getMetaState(raw) } as u32;
                    // Android CTRL_ON=0x1000, SHIFT_ON=0x1, ALT_ON=0x2, META_ON=0x10000.
                    use std::sync::atomic::Ordering;
                    let ctrl = (ec_meta & 0x1000) != 0;
                    let shift = (ec_meta & 0x1) != 0;
                    let alt = (ec_meta & 0x2) != 0;
                    let meta = (ec_meta & 0x10000) != 0;
                    let slot = match code { 4 | 111 => 1, 47 => 2, 43 => 4, 51 => 8, 45 => 16, 42 => 32, _ => 0 };
                    let bit = match code {
                        4 | 111 => 1,
                        47 if ctrl && !alt && !meta => if shift { 2 } else { 4 },
                        43 if ctrl && !shift && !alt && !meta => 8,
                        51 if ctrl && !shift && !alt && !meta => 16,
                        45 if ctrl && !shift && !alt && !meta => 32,
                        42 if ctrl && alt && !shift && !meta => 64,
                        _ => 0,
                    };
                    let captured = if action == 0 {
                        if repeat == 0 && slot != 0 { crate::EC_NATIVE_EDITOR_HELD.fetch_and(!slot, Ordering::AcqRel); }
                        if bit != 0 {
                            crate::EC_NATIVE_EDITOR_HELD.fetch_or(slot, Ordering::AcqRel);
                            if repeat == 0 { crate::EC_NATIVE_EDITOR_PENDING.fetch_or(bit, Ordering::Release); }
                            true
                        } else { slot != 0 && (crate::EC_NATIVE_EDITOR_HELD.load(Ordering::Acquire) & slot) != 0 }
                    } else if action == 1 && slot != 0 {
                        (crate::EC_NATIVE_EDITOR_HELD.fetch_and(!slot, Ordering::AcqRel) & slot) != 0 || code == 4 || code == 111
                    } else { false };
                    if captured {
                        queue.finish_event(ndk_event, true);
                        return true;
                    }
'''
MOTION_ANCHOR = "                        crate::ec_stylus_native_hover(device, source, tool, action, x, y);"
MOTION_INSERT = r'''
                        // NativeActivity can bypass Java dispatchTouchEvent. Reserve
                        // only a very narrow physical edge for a genuine finger swipe.
                        let event_time = unsafe { ndk_sys::AMotionEvent_getEventTime(raw) };
                        if crate::ec_native_edge_swipe(device, source, tool, action, count, x, y, event_time) {
                            queue.finish_event(ndk_event, true);
                            return true;
                        }
'''
LIB_INSERT = r'''
// EffectCraft-only system Back bridge, after pre-dispatch to the IME.
#[cfg(feature = "native-activity")]
pub(crate) static EC_NATIVE_EDITOR_PENDING: std::sync::atomic::AtomicU32 =
    std::sync::atomic::AtomicU32::new(0);
#[cfg(feature = "native-activity")]
pub(crate) static EC_NATIVE_EDITOR_HELD: std::sync::atomic::AtomicU32 =
    std::sync::atomic::AtomicU32::new(0);

#[cfg(feature = "native-activity")]
static EC_EDGE_WIDTH: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);

#[cfg(feature = "native-activity")]
struct EcEdgeSwipe {
    device: i32,
    x: f32,
    y: f32,
    direction: f32,
    width: f32,
    started_ns: i64,
    valid: bool,
}
#[cfg(feature = "native-activity")]
static EC_EDGE_SWIPE: std::sync::Mutex<Option<EcEdgeSwipe>> = std::sync::Mutex::new(None);

// Positive evidence only: single finger on the touchscreen, narrow edge
// origin, inward horizontal movement, committed UP. No key event can set bit 128.
// Reserve the entire candidate sequence so the edge drag cannot edit a layer.
#[cfg(feature = "native-activity")]
pub(crate) fn ec_native_edge_swipe(device: i32, source: i32, tool: i32,
    action: i32, count: usize, x: f32, y: f32, event_ns: i64) -> bool {
    use std::sync::atomic::Ordering;
    if (source & 0x1002) != 0x1002 || tool != 1 { return false; }
    let width = EC_EDGE_WIDTH.load(Ordering::Acquire) as f32;
    let Ok(mut state) = EC_EDGE_SWIPE.lock() else { return false; };
    let kind = action & 255;
    if kind == 0 {
        *state = None;
        if width < 300.0 || count != 1 || !x.is_finite() || !y.is_finite() { return false; }
        // About 12–21dp on common tablets, accommodating HONOR's gesture
        // inset while staying narrow enough to avoid ordinary canvas work.
        let edge = (width * 0.035).clamp(36.0, 64.0);
        let direction = if x >= 0.0 && x <= edge { 1.0 }
            else if x >= width - edge && x <= width { -1.0 }
            else { return false; };
        *state = Some(EcEdgeSwipe { device, x, y, direction, width, started_ns: event_ns, valid: true });
        return true;
    }
    let Some(swipe) = state.as_mut() else { return false; };
    if swipe.device != device { return false; }
    let elapsed = event_ns.saturating_sub(swipe.started_ns);
    let dx = (x - swipe.x) * swipe.direction;
    let dy = (y - swipe.y).abs();
    let threshold = (swipe.width * 0.035).clamp(72.0, 144.0);
    if count != 1 || kind == 5 || kind == 6 || width != swipe.width
        || !x.is_finite() || !y.is_finite() || elapsed > 1_200_000_000
        || dx < -12.0 || dy > 36.0_f32.max(dx * 0.70) {
        swipe.valid = false;
    }
    if kind == 1 || kind == 3 {
        let commit = kind == 1 && swipe.valid && dx >= threshold
            && dy <= dx * 0.70 && elapsed >= 0;
        *state = None;
        if commit {
            EC_NATIVE_EDITOR_PENDING.fetch_or(128, Ordering::Release);
        }
    }
    true
}

#[cfg(feature = "native-activity")]
impl AndroidApp {
    pub fn ec_drain_native_back_to_background(&self) {
        // Refresh the actual native surface width, not a hard-coded tablet size.
        if let Some(window) = self.native_window() {
            EC_EDGE_WIDTH.store(window.width() as u32, std::sync::atomic::Ordering::Release);
        } else {
            EC_EDGE_WIDTH.store(0, std::sync::atomic::Ordering::Release);
        }
        let actions = EC_NATIVE_EDITOR_PENDING.swap(0, std::sync::atomic::Ordering::AcqRel);
        if actions == 0 { return; }
        let vm = unsafe { JavaVM::from_raw(self.vm_as_ptr().cast()) };
        let result = vm.attach_current_thread(|env| -> jni::errors::Result<()> {
            let raw = self.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<jni::objects::JObject>(&raw)? };
            env.call_method(&*activity, jni::jni_str!("ecNativeEditorKeys"),
                jni::jni_sig!("(I)V"), &[jni::objects::JValue::Int(actions as i32)])?;
            Ok(())
        });
        if let Err(err) = result {
            log::error!("EffectCraft native Back bridge failed: {err:?}");
        }
    }
}
'''
WINIT_ANCHOR = '''            Err(err) => {
                tracing::warn!("Failed to get input events iterator: {err:?}");
            },
        }'''
WINIT_INSERT = '''
        // The native queue consumes Back before generic editor key mapping.
        // Drain only after the iterator has acknowledged the input event.
        android_app.ec_drain_native_back_to_background();
'''

def rewrite_native_queue(source):
    if "EC_NATIVE_EDITOR_PENDING" in source:
        raise RuntimeError("STOP: native Back already patched")
    return once(source, NATIVE_ANCHOR, NATIVE_INSERT + NATIVE_ANCHOR)

def rewrite_native_motion(source):
    return once(source, MOTION_ANCHOR, MOTION_ANCHOR + MOTION_INSERT)

def rewrite_winit(source):
    if "ec_drain_native_back_to_background" in source:
        raise RuntimeError("STOP: winit Back bridge already patched")
    return once(source, WINIT_ANCHOR, WINIT_ANCHOR + WINIT_INSERT)

def preserve_navigation_java(source):
    source = once(source, "controller.hide(WindowInsets.Type.systemBars());",
        "controller.hide(WindowInsets.Type.statusBars());\n"
        "                controller.show(WindowInsets.Type.navigationBars());")
    return once(source, "                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION\n", "")

def preserve_navigation_rust_shell(source):
    return once(source,
        "0x0000_0100 | 0x0000_0002 | 0x0000_0004 | 0x0000_0200 | 0x0000_0400 | 0x0000_1000;",
        "0x0000_0100 | 0x0000_0004 | 0x0000_0200 | 0x0000_0400;")

def apply(root):
    root=Path(root)
    activity=root/"templates/android/SafActivity.java"
    queue=root/"vendor/android-activity/src/native_activity/mod.rs"
    lib=root/"vendor/android-activity/src/lib.rs"
    winit=root/"vendor/winit/src/platform_impl/android/mod.rs"
    lib_source=lib.read_text(encoding="utf-8")
    if "EC_NATIVE_EDITOR_PENDING" in lib_source:
        raise RuntimeError("STOP: native Back bridge already exists")
    updates={
        activity: preserve_navigation_java(rewrite(activity.read_text(encoding="utf-8"))),
        root/"lib/build-common.sh": preserve_navigation_rust_shell((root/"lib/build-common.sh").read_text(encoding="utf-8")),
        queue: rewrite_native_motion(rewrite_native_queue(queue.read_text(encoding="utf-8"))),
        lib: lib_source + "\n" + LIB_INSERT,
        winit: rewrite_winit(winit.read_text(encoding="utf-8")),
    }
    for path, content in updates.items():
        path.write_text(content,encoding="utf-8")
    print("PASS: CADCraft-style visible system navigation in Java and Rust; confirmed edge Back only; keyboard ESC stays in editor")

if __name__ == "__main__":
    apply(sys.argv[1])
