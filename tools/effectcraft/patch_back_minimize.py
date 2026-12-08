#!/usr/bin/env python3
"""EffectCraft-only Android Back: move the task to background, never finish it.

Apply to the disposable generated Activity template after all existing overlays.
Native dialogs and IME retain system priority. Physical keyboard Back aliases
are routed to editor Escape; only system Back backgrounds the task. The NDK
queue makes the same distinction before winit maps Back to BrowserBack.
No swipe recognizer or background service is added.
"""
from pathlib import Path
import sys

METHODS = r'''
    // Android system Back (both edge gestures) is task minimisation, not Quit.
    private Runnable ecUnregisterBack;
    private void ecBackgroundTask() {
        if (isFinishing() || isDestroyed() || !hasWindowFocus()) return;
        Log.i(TAG, "EffectCraft system Back received");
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
        if (!moveTaskToBack(true)) {
            Log.w(TAG, "Back: task could not move to background; editor kept open");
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
        runOnUiThread(this::ecBackgroundTask);
    }

    // Legacy system Back and devices that opt out of predictive Back.
    @Override public void onBackPressed() {
        ecBackgroundTask();
    }

    // Keep references to API 33 classes out of the legacy Activity path.
    private static final class EcBackApi33 {
        static Runnable register(__CLASS__ activity) {
            android.window.OnBackInvokedDispatcher dispatcher = activity.getOnBackInvokedDispatcher();
            android.window.OnBackInvokedCallback callback = activity::ecBackgroundTask;
            dispatcher.registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, callback);
            return () -> dispatcher.unregisterOnBackInvokedCallback(callback);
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
        "        if (event != null && event.getKeyCode() == KeyEvent.KEYCODE_BACK) {\n"
        "            if (ecKeyboardBack(event)) {\n"
        "                event = ecBackAsEscape(event);\n"
        "            } else {\n"
        "                if (event.getAction() == KeyEvent.ACTION_UP && !event.isCanceled()) ecBackgroundTask();\n"
        "                return true;\n"
        "            }\n"
        "        }")
    if not source.rstrip().endswith("}"):
        raise RuntimeError("STOP: expected Activity class closing brace")
    return source.rstrip()[:-1] + METHODS + "\n}\n"

# Existing stylus overlay supplies the raw key code/action/repeat variables.
# Android KEYCODE_BACK=4, ACTION_UP=1, FLAG_CANCELED=0x20 and
# FLAG_CANCELED_LONG_PRESS=0x100. SOURCE_KEYBOARD=0x101. Physical Back
# aliases reach the existing EffectCraft BrowserBack-to-Escape input hook.
NATIVE_ANCHOR = "                    if crate::ec_stylus_native_capture(id, code, action, repeat) {"
NATIVE_INSERT = r'''                    let ec_scan = unsafe { ndk_sys::AKeyEvent_getScanCode(raw) };
                    let ec_source = unsafe { ndk_sys::AInputEvent_getSource(raw) } as u32;
                    let ec_keyboard_back = ec_scan != 0 || (id >= 0 && (ec_source & 0x101) == 0x101);
                    if code == 4 && !ec_keyboard_back {
                        let flags = unsafe { ndk_sys::AKeyEvent_getFlags(raw) } as u32;
                        if action == 1 && repeat == 0 && (flags & (0x20 | 0x100)) == 0 {
                            crate::EC_NATIVE_BACK_PENDING.store(true, std::sync::atomic::Ordering::Release);
                        }
                        queue.finish_event(ndk_event, true);
                        return true;
                    }
'''
LIB_INSERT = r'''
// EffectCraft-only system Back bridge, after pre-dispatch to the IME.
#[cfg(feature = "native-activity")]
pub(crate) static EC_NATIVE_BACK_PENDING: std::sync::atomic::AtomicBool =
    std::sync::atomic::AtomicBool::new(false);

#[cfg(feature = "native-activity")]
impl AndroidApp {
    pub fn ec_drain_native_back_to_background(&self) {
        if !EC_NATIVE_BACK_PENDING.swap(false, std::sync::atomic::Ordering::AcqRel) {
            return;
        }
        let vm = unsafe { JavaVM::from_raw(self.vm_as_ptr().cast()) };
        let result = vm.attach_current_thread(|env| -> jni::errors::Result<()> {
            let raw = self.activity_as_ptr() as jni::sys::jobject;
            let activity = unsafe { env.as_cast_raw::<jni::objects::JObject>(&raw)? };
            env.call_method(&*activity, jni::jni_str!("ecNativeBackToBackground"),
                jni::jni_sig!("()V"), &[])?;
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
    if "EC_NATIVE_BACK_PENDING" in source:
        raise RuntimeError("STOP: native Back already patched")
    return once(source, NATIVE_ANCHOR, NATIVE_INSERT + NATIVE_ANCHOR)

def rewrite_winit(source):
    if "ec_drain_native_back_to_background" in source:
        raise RuntimeError("STOP: winit Back bridge already patched")
    return once(source, WINIT_ANCHOR, WINIT_ANCHOR + WINIT_INSERT)

def apply(root):
    root=Path(root)
    activity=root/"templates/android/SafActivity.java"
    queue=root/"vendor/android-activity/src/native_activity/mod.rs"
    lib=root/"vendor/android-activity/src/lib.rs"
    winit=root/"vendor/winit/src/platform_impl/android/mod.rs"
    lib_source=lib.read_text(encoding="utf-8")
    if "EC_NATIVE_BACK_PENDING" in lib_source:
        raise RuntimeError("STOP: native Back bridge already exists")
    updates={
        activity: rewrite(activity.read_text(encoding="utf-8")),
        queue: rewrite_native_queue(queue.read_text(encoding="utf-8")),
        lib: lib_source + "\n" + LIB_INSERT,
        winit: rewrite_winit(winit.read_text(encoding="utf-8")),
    }
    for path, content in updates.items():
        path.write_text(content,encoding="utf-8")
    print("PASS: virtual system Back backgrounds task; physical keyboard Back aliases follow editor Escape; pen and touch unchanged")

if __name__ == "__main__":
    apply(sys.argv[1])
