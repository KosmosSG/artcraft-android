#!/usr/bin/env python3
"""Targeted CADCraft v0.21.0 Android-only UI compatibility overlay.

Apply only to a separately checked-out official Storytold CADCraft release.
Fail closed on upstream code changes; never modify other Craft apps.
"""
from pathlib import Path
import argparse
import shutil


def apply(source: Path) -> None:
    menu = source / "crates/ui-egui/src/menus.rs"
    original = menu.read_text(encoding="utf-8")
    anchor = "                // Titles first, so a hovered title can take over before any menu is drawn."
    if original.count(anchor) != 1:
        raise SystemExit("CADCraft menu_bar changed upstream: refusing unreviewed patch")
    if "CADCRAFT_ANDROID_CC_MENU_V2" in original:
        raise SystemExit("CADCraft Cc menu already patched: refusing duplicate")

    # The extra menu is Android-only. It does not change CADCraft's desktop menus,
    # native keyboard shortcuts, CAD command registry or reference menu tree.
    # Every menu action reuses an existing CADCraft command, rather than a fake row.
    injected = """                // CADCRAFT_ANDROID_CC_MENU_V2: native-icon compact menu.
                #[cfg(target_os = "android")]
                crate::cadcraft_android_wheel::cc_menu(app, ui, &mut clicked);
"""

    revised = original.replace(anchor, injected + anchor, 1)
    menu.write_text(revised, encoding="utf-8")
    assert revised.count("CADCRAFT_ANDROID_CC_MENU_V2") == 1
    assert "cadcraft_android_wheel::cc_menu" in revised
    print("PASS: native-Cc PhotoCraft-style compact CADCraft Android menu injected.")


def install_cadcraft_updater(reference: Path) -> None:
    """Replace reference-builder updater with a CADCraft-only in-app downloader.

    This affects solely the disposable CADCraft Actions checkout. The reference
    builder's unrelated versions must never be promoted to CADCraft users.
    """
    root = Path(__file__).resolve().parent
    java_source = root / "CadCraftUpdateCheck.java"
    if not java_source.is_file():
        raise SystemExit("Missing reviewed CADCraft Android updater")
    target = reference / "templates/android/UpdateCheck.java"
    original = target.read_text(encoding="utf-8")
    if 'private static final String BUILDER_VERSION = "__BUILDER_VERSION__"' not in original:
        raise SystemExit("Pinned Android builder updater changed; refusing unsafe replacement")
    reviewed = java_source.read_text(encoding="utf-8")
    if ("public static void checkNow(final Activity activity)" not in reviewed
            or "KosmosSG/artcraft-android/releases?" not in reviewed):
        raise SystemExit("CADCraft-only updater code validation failed")
    target.write_text(reviewed, encoding="utf-8")
    builder = reference / "lib/build-common.sh"
    source = builder.read_text(encoding="utf-8")
    needle = 'name = "android.permission.INTERNET"\n'
    if source.count(needle) != 1:
        raise SystemExit("Builder Android permission manifest anchor changed")
    source = source.replace(needle, needle + """
# Allow explicit user-approved APK installation from CADCraft's in-app downloader.
[[package.metadata.android.uses_permission]]
name = "android.permission.REQUEST_INSTALL_PACKAGES"
""", 1)
    builder.write_text(source, encoding="utf-8")
    print("PASS: CADCraft-only GitHub release checker and in-app APK download/installer staged.")



def install_pen_button(reference: Path) -> None:
    """Native-only HONOR pen DPAD routing, guarded by Java-validated device IDs.

    No physical keyboard arrow keys, touch gestures or unrelated Craft apps are
    intercepted. This edits only the CI reference checkout.
    """
    java = reference / "templates/android/SafActivity.java"
    source = java.read_text(encoding="utf-8")
    anchor = "public final class __CLASS__ extends NativeActivity {"
    if source.count(anchor) != 1:
        raise SystemExit("CADCraft pen Activity anchor changed")
    inject = """public final class __CLASS__ extends NativeActivity {
    // Java Activity is the safe classloader boundary for the CAD updater.
    public void cadCheckUpdates() {
        runOnUiThread(() -> {
            try {
                com.artcraft.updater.UpdateCheck.checkNow(this);
            } catch (Throwable failure) {
                Log.e(TAG, "CADCraft updater error", failure);
                try {
                    new android.app.AlertDialog.Builder(this)
                        .setTitle("CADCraft updates")
                        .setMessage("Unable to check for updates. Please try again later.")
                        .setPositiveButton("OK", null).show();
                } catch (Throwable ignored) { }
            }
        });
    }
    // PhotoCraft parity: Java Activity + NativeActivity can receive different
    // routes for the SAME HONOR pen key, depending on IME focus on MagicOS.
    // Only a physically named Magic-Pencil device may enter this queue.
    private volatile boolean cadWheelEnabled = true;
    // The Java Activity name is fixed by the isolated test package.
    // A direct JNI callback bridges the pen's verified release even when
    // querying Java from the Rust render thread is temporarily unavailable.
    private native void cadWheelButtonNative(int code);
    private native void cadStylusHoverNative(float x, float y, int action, int deviceId);
    private final java.util.concurrent.ConcurrentLinkedQueue<Integer> cadWheelKeys =
        new java.util.concurrent.ConcurrentLinkedQueue<>();
    private long cadWheelLastButtonMs = 0L;
    private boolean cadHadHover = false;
    public void cadStylusSetEnabled(boolean enabled) {
        cadWheelEnabled = enabled;
        if (!enabled) cadWheelKeys.clear();
    }
    public int cadStylusPoll() {
        Integer code = cadWheelKeys.poll();
        return code == null ? 0 : code;
    }
    // Polled by an in-app egui diagnostics window; no AlertDialog/UI-thread
    // lifecycle dependency, so the TEST window always opens even if JNI fails.
    public String cadStylusSnapshot() {
        return "Wheel enabled: " + cadWheelEnabled
            + "|Java pen key events: " + cadKeyEvents
            + "|Java pen mouse-button events: " + cadMouseEvents
            + "|Last Java route: " + cadLastButtonRoute
            + "|Java raw DPAD 19/20 candidates: " + cadRawDpadCandidates
            + "|Last raw DPAD route/device: " + cadLastRawDpad
            + "|Named pen non-DPAD keys: " + cadNamedPenOtherKeys
            + "|Last pen non-DPAD key: " + cadLastNamedPenKey
            + "|Magic-Pencil device IDs: " + cadStylusDeviceIds();
    }
    // Diagnostics are disposable-test-only and are removed before production.
    private int cadKeyEvents = 0, cadMouseEvents = 0;
    private int cadRawDpadCandidates = 0, cadNamedPenOtherKeys = 0;
    private String cadLastRawDpad = "None";
    private String cadLastNamedPenKey = "None";
    private String cadLastButtonRoute = "No button detected";
    public void cadStylusShowInputStatus() {
        runOnUiThread(() -> new android.app.AlertDialog.Builder(this)
            .setTitle("CADCraft Pen Input - TEST")
            .setMessage("Wheel enabled: " + cadWheelEnabled
                + "\\nJava pen key events: " + cadKeyEvents
                + "\\nJava pen mouse events: " + cadMouseEvents
                + "\\nLast: " + cadLastButtonRoute
                + "\\nPen device IDs: " + cadStylusDeviceIds()
                + "\\nNative AInputQueue input logged separately."
                + "\\nHover and press pen button; reopen this window.")
            .setPositiveButton("OK", null).show());
    }
    private static boolean cadIsMagicPencil(InputDevice device) {
        if (device == null || device.getName() == null) return false;
        String name = device.getName().toLowerCase(java.util.Locale.ROOT);
        return name.contains("magic-pencil") || name.contains("magic pencil");
    }
    private void cadWheelSignal(int code, String route, int deviceId) {
        long now = android.os.SystemClock.uptimeMillis();
        if (now - cadWheelLastButtonMs < 550L || cadWheelKeys.size() >= 12) return;
        cadWheelLastButtonMs = now;
        cadLastButtonRoute = route + " code=" + code + " device=" + deviceId;
        cadWheelKeys.offer(code);
        try { cadWheelButtonNative(code); }
        catch (UnsatisfiedLinkError error) { Log.w(TAG, "CADCraft pen JNI unavailable", error); }
        wakeNativeLoop();
        Log.i(TAG, "CADCraft pen button accepted: " + cadLastButtonRoute);
    }
    private boolean cadStylusIntercept(KeyEvent event, String route) {
        if (!cadWheelEnabled || event == null) return false;
        int code = event.getKeyCode();
        InputDevice device = event.getDevice() != null
            ? event.getDevice() : InputDevice.getDevice(event.getDeviceId());
        boolean isPen = cadIsMagicPencil(device);
        if (event.getRepeatCount() == 0 &&
                (event.getAction() == KeyEvent.ACTION_DOWN ||
                 event.getAction() == KeyEvent.ACTION_UP)) {
            if (code == KeyEvent.KEYCODE_DPAD_DOWN || code == KeyEvent.KEYCODE_DPAD_UP) {
                // Observe without consuming unknown devices or physical keyboard keys.
                cadRawDpadCandidates++;
                cadLastRawDpad = route + " id=" + event.getDeviceId()
                    + " name=" + (device == null ? "(null)" : device.getName())
                    + " action=" + event.getAction();
            } else if (isPen) {
                cadNamedPenOtherKeys++;
                cadLastNamedPenKey = route + " code=" + code
                    + " action=" + event.getAction();
            }
        }
        if (code != KeyEvent.KEYCODE_DPAD_DOWN && code != KeyEvent.KEYCODE_DPAD_UP) return false;
        if (!isPen) return false;
        if ((event.getAction() == KeyEvent.ACTION_DOWN || event.getAction() == KeyEvent.ACTION_UP)
                && event.getRepeatCount() == 0) {
            cadKeyEvents++;
            cadWheelSignal(code, route + " action=" + event.getAction(), event.getDeviceId());
        }
        return true;
    }
    private boolean cadStylusIntercept(KeyEvent event) {
        return cadStylusIntercept(event, "InputConnection");
    }
    private boolean cadStylusMouseButton(MotionEvent event, String route) {
        if (!cadWheelEnabled || event == null || !cadIsMagicPencil(event.getDevice())) return false;
        int action = event.getActionMasked();
        if (action != MotionEvent.ACTION_BUTTON_PRESS &&
                action != MotionEvent.ACTION_BUTTON_RELEASE) return false;
        int button = event.getActionButton();
        int mask = MotionEvent.BUTTON_STYLUS_PRIMARY
            | MotionEvent.BUTTON_STYLUS_SECONDARY | MotionEvent.BUTTON_SECONDARY;
        if ((button & mask) == 0) return false;
        if (action == MotionEvent.ACTION_BUTTON_PRESS) {
            cadMouseEvents++;
            cadWheelSignal(KeyEvent.KEYCODE_DPAD_DOWN,
                route + " mouseButton=" + button, event.getDeviceId());
        }
        return true; // consume only validated pen side-button action
    }
    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (cadStylusIntercept(event, "Activity.dispatchKeyEvent")) return true;
        return super.dispatchKeyEvent(event);
    }
    @Override
    public boolean dispatchKeyShortcutEvent(KeyEvent event) {
        if (cadStylusIntercept(event, "Activity.dispatchKeyShortcutEvent")) return true;
        return super.dispatchKeyShortcutEvent(event);
    }
    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (cadStylusIntercept(event, "Activity.onKeyDown")) return true;
        return super.onKeyDown(keyCode, event);
    }
    @Override
    public boolean onKeyUp(int keyCode, KeyEvent event) {
        if (cadStylusIntercept(event, "Activity.onKeyUp")) return true;
        return super.onKeyUp(keyCode, event);
    }
    // Separate hover stream: only STYLUS tool events, never mouse or finger.
    private void cadStylusHover(MotionEvent event) {
        if (event == null || event.getPointerCount() == 0
                || event.getToolType(0) != MotionEvent.TOOL_TYPE_STYLUS) return;
        final int action = event.getActionMasked();
        if (action == MotionEvent.ACTION_HOVER_MOVE || action == MotionEvent.ACTION_HOVER_ENTER
                || action == MotionEvent.ACTION_HOVER_EXIT || action == MotionEvent.ACTION_DOWN
                || action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
            try {
                cadStylusHoverNative(event.getX(), event.getY(), action, event.getDeviceId());
                boolean inRange = action == MotionEvent.ACTION_HOVER_MOVE
                    || action == MotionEvent.ACTION_HOVER_ENTER;
                if (inRange != cadHadHover) {
                    cadHadHover = inRange;
                    wakeNativeLoop();
                    Log.i(TAG, "CADCraft pen hover " + (inRange ? "entered" : "exited"));
                }
            } catch (UnsatisfiedLinkError error) {
                Log.w(TAG, "CADCraft hover JNI not yet loaded", error);
            }
        }
    }
    // Match real HONOR Magic-Pencil hardware IDs before consuming DPAD events.
    public String cadStylusDeviceIds() {
        StringBuilder names = new StringBuilder();
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice device = InputDevice.getDevice(id);
            if (device == null || device.getName() == null) continue;
            String name = device.getName().toLowerCase(java.util.Locale.ROOT);
            if (name.contains("magic-pencil") || name.contains("magic pencil")) {
                if (names.length() > 0) names.append(',');
                names.append(id);
            }
        }
        return names.toString();
    }
"""
    source = source.replace(anchor, inject, 1)
    # The hidden IME's InputConnection may see a key without Activity dispatch;
    # mirror the same verified-pen guard before the inherited editor route.
    ime_anchor = """                public boolean sendKeyEvent(KeyEvent event) {
                    if (event != null && !isFromSoftKeyboard(event)) {"""
    if source.count(ime_anchor) != 1:
        raise SystemExit("CADCraft IME key routing changed; refusing unsafe fallback")
    source = source.replace(ime_anchor,
        """                public boolean sendKeyEvent(KeyEvent event) {
                    if (cadStylusIntercept(event)) return true;
                    if (event != null && !isFromSoftKeyboard(event)) {""", 1)
    # Java Activity receives hover events on some MagicOS routes where the
    # NativeActivity input queue does not. Both paths forward the event.
    motion_anchor = """    @Override
    public boolean dispatchGenericMotionEvent(MotionEvent event) {"""
    if source.count(motion_anchor) != 1:
        raise SystemExit("CADCraft generic motion anchor changed")
    source = source.replace(motion_anchor, """    @Override
    public boolean dispatchTouchEvent(MotionEvent event) {
        if (cadStylusMouseButton(event, "Activity.touch")) return true;
        cadStylusHover(event);
        return super.dispatchTouchEvent(event);
    }
    @Override
    public boolean dispatchGenericMotionEvent(MotionEvent event) {
        if (cadStylusMouseButton(event, "Activity.genericMotion")) return true;
        cadStylusHover(event);""", 1)
    # Match PhotoCraft's working focused-view PRE_IME and key listener routing.
    view_anchor = """        @Override
        public InputConnection onCreateInputConnection(EditorInfo outAttrs) {"""
    if source.count(view_anchor) != 1:
        raise SystemExit("CADCraft focused-view IME anchor changed")
    source = source.replace(view_anchor, """        @Override
        public boolean onKeyPreIme(int keyCode, KeyEvent event) {
            if (cadStylusIntercept(event, "InputView.onKeyPreIme")) return true;
            return super.onKeyPreIme(keyCode, event);
        }
        @Override
        public boolean onKeyDown(int keyCode, KeyEvent event) {
            if (cadStylusIntercept(event, "InputView.onKeyDown")) return true;
            return super.onKeyDown(keyCode, event);
        }
        @Override
        public boolean onKeyUp(int keyCode, KeyEvent event) {
            if (cadStylusIntercept(event, "InputView.onKeyUp")) return true;
            return super.onKeyUp(keyCode, event);
        }
""" + view_anchor, 1)
    # CADCraft system Back minimizes the task; keyboard Escape stays native.
    back_anchor = "    protected void onCreate(Bundle savedInstanceState) {"
    back_create = "        super.onCreate(savedInstanceState);"
    if (source.count(back_anchor) != 1 or source.count(back_create) != 1
            or "void onBackPressed(" in source):
        raise SystemExit("CADCraft Back lifecycle anchor changed")
    source = source.replace(back_create, back_create + """
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,
                this::cadConsumeEdgeBack);
        }""", 1)
    source = source.replace("    @Override\n" + back_anchor, """    // CADCRAFT_ANDROID_BACK_CONSUME: no finish or native Escape synthesis.
    private void cadConsumeEdgeBack() {
        // Consume system Back without minimising or sending Escape to the drawing.
    }

    @Override
    public void onBackPressed() {
        cadConsumeEdgeBack();
    }

    @Override
""" + back_anchor, 1)
    if source.count("CADCRAFT_ANDROID_BACK_CONSUME") != 1:
        raise SystemExit("CADCraft Back override not installed")
    # Opt in explicitly on target SDK 35; older Android ignores the attribute.
    generator = reference / "lib/android_project.py"
    manifest_source = generator.read_text(encoding="utf-8")
    manifest_anchor = '    lines.append(f\'    <application {" ".join(app_attrs)}>\')'
    if manifest_source.count(manifest_anchor) != 1:
        raise SystemExit("CADCraft Back manifest anchor changed")
    manifest_source = manifest_source.replace(manifest_anchor,
        '    app_attrs.append(\'android:enableOnBackInvokedCallback="true"\')'
        + chr(10) + manifest_anchor, 1)
    # Check generated Python now, before expensive Rust/Gradle build.
    compile(manifest_source, str(generator), "exec")
    generator.write_text(manifest_source, encoding="utf-8")
    java.write_text(source, encoding="utf-8")

    # Vendor crate is copied into the CADCraft source during the builder step.
    vendor = reference / "vendor/android-activity"
    root = vendor / "src/lib.rs"
    original = root.read_text(encoding="utf-8")
    if "cad_stylus_native_take" in original:
        raise SystemExit("CADCraft pen queue already exists")
    original += r'''
// CADCRAFT_ISOLATED_PEN_KEY_QUEUE: only an explicit, verified Magic-Pencil ID.
#[cfg(feature = "native-activity")]
struct CadStylusKeys {
    enabled: bool,
    allowed_ids: Vec<i32>,
    events: Vec<u8>,
    last: Option<std::time::Instant>,
    candidate_count: u32,
    accepted_count: u32,
    last_candidate: Option<(i32, i32, i32)>,
    candidate_seen: Option<std::time::Instant>,
    last_key_source: Option<(i32, i32)>,
    // Explicit user-triggered calibration, per running Activity session.
    // Numeric Android device IDs are ephemeral: do not persist across restart.
    paired_id: Option<i32>,
    // Native or Java motion confirms this very device produced stylus hover.
    hover_attested: Option<(i32, std::time::Instant)>,
    auto_paired_id: Option<i32>,
    pairing_until: Option<std::time::Instant>,
    raw_mouse_button_count: u32,
    last_mouse_button: Option<(i32, i32, i32)>,
}
#[cfg(feature = "native-activity")]
static CAD_STYLUS_KEYS: std::sync::Mutex<CadStylusKeys> =
    std::sync::Mutex::new(CadStylusKeys {
        enabled: false, allowed_ids: Vec::new(), events: Vec::new(), last: None,
        candidate_count: 0, accepted_count: 0, last_candidate: None,
        candidate_seen: None, last_key_source: None,
        paired_id: None, hover_attested: None, auto_paired_id: None,
        pairing_until: None,
        raw_mouse_button_count: 0, last_mouse_button: None
    });

#[cfg(feature = "native-activity")]
pub fn cad_stylus_configure(enabled: bool, ids: &[i32]) {
    if let Ok(mut state) = CAD_STYLUS_KEYS.lock() {
        let new_ids: Vec<i32> = ids.iter().copied().take(16).filter(|id| *id > 0).collect();
        if state.enabled != enabled || state.allowed_ids != new_ids {
            state.events.clear();
            state.last = None;
        }
        if !enabled {
            state.paired_id = None;
            state.auto_paired_id = None;
            state.hover_attested = None;
            state.pairing_until = None;
        }
        state.enabled = enabled;
        state.allowed_ids = new_ids;
    }
}
// Arm only following a tap on "Pair Pen Button (TEST)". The next pen
// DPAD_DOWN release within 15 seconds authorizes that one device ID for
// this Activity session; unrelated arrow keys are never intercepted otherwise.
#[cfg(feature = "native-activity")]
pub fn cad_stylus_arm_pairing() {
    if let Ok(mut state) = CAD_STYLUS_KEYS.lock() {
        if !state.enabled { return; }
        state.pairing_until = Some(std::time::Instant::now()
            + std::time::Duration::from_secs(15));
    }
}
#[cfg(feature = "native-activity")]
pub fn cad_stylus_pairing_id() -> Option<i32> {
    CAD_STYLUS_KEYS.lock().ok().and_then(|state| state.paired_id)
}
// Automatic session-only authorization from a verified stylus HOVER source.
// Never trust an observed DPAD device ID by itself; no persisted/hardcoded IDs.
#[cfg(feature = "native-activity")]
pub fn cad_stylus_observe_hover_device(device: i32, action: i32) {
    if device <= 0 { return; }
    if let Ok(mut state) = CAD_STYLUS_KEYS.lock() {
        match action {
            7 | 9 => state.hover_attested = Some((device, std::time::Instant::now())),
            10 | 3 => {
                if state.hover_attested.is_some_and(|(id, _)| id == device) {
                    state.hover_attested = None;
                }
            }
            _ => {}
        }
    }
}
// The Android event SOURCE is stronger than the device's capabilities list.
// This accepts a pen release only when the *event itself* says STYLUS or
// BLUETOOTH_STYLUS. A keyboard DPAD source never matches.
#[cfg(feature = "native-activity")]
pub fn cad_stylus_note_key_source(device: i32, code: i32, action: i32, repeat: i32, source: i32) {
    if let Ok(mut state) = CAD_STYLUS_KEYS.lock() {
        state.last_key_source = Some((device, source));
        if state.enabled && device > 0 && code == 20 && action == 1 && repeat == 0
            && (source & 0x0000c000) != 0
        {
            state.auto_paired_id = Some(device);
            state.last = None;
            log::info!("CADCraft: source-verified stylus key device={device} source={source:#x}");
        }
    }
}
// UI-side JNI validation is allowed only when Android's InputDevice metadata
// explicitly identifies the same candidate as a pen (not a generic keyboard).
#[cfg(feature = "native-activity")]
pub fn cad_stylus_candidate_snapshot() -> Option<(u32, i32, i32, i32)> {
    CAD_STYLUS_KEYS.lock().ok().and_then(|state|
        state.last_candidate.map(|(device, code, action)|
            (state.candidate_count, device, code, action)))
}
#[cfg(feature = "native-activity")]
pub fn cad_stylus_metadata_authorize(device: i32) -> bool {
    let Ok(mut state) = CAD_STYLUS_KEYS.lock() else { return false };
    if !state.enabled || device <= 0 { return false; }
    if state.last_candidate != Some((device, 20, 1))
        || !state.candidate_seen.is_some_and(|at| at.elapsed() < std::time::Duration::from_secs(3))
    { return false; }
    if state.auto_paired_id == Some(device) { return false; }
    state.auto_paired_id = Some(device);
    if state.events.len() < 16 && state.last.is_none_or(|at| at.elapsed() >= std::time::Duration::from_millis(550)) {
        state.events.push(20);
        state.accepted_count = state.accepted_count.saturating_add(1);
        state.last = Some(std::time::Instant::now());
    }
    log::info!("CADCraft: Android InputDevice metadata verified pen device {device}");
    true
}
#[cfg(feature = "native-activity")]
pub fn cad_stylus_capture(device: i32, code: i32, action: i32, repeat: i32) -> bool {
    let Ok(mut state) = CAD_STYLUS_KEYS.lock() else { return false };
    // Count possible DPAD events without consuming unrelated physical keyboards.
    // Device ID + action let us diagnose mismatched HONOR naming/IME routing.
    if code == 19 || code == 20 {
        state.candidate_count = state.candidate_count.saturating_add(1);
        state.last_candidate = Some((device, code, action));
        state.candidate_seen = Some(std::time::Instant::now());
    }
    if !state.enabled || (code != 19 && code != 20) { return false; }
    // Device ID 11 was observed on HONOR hardware, but IDs are not stable
    // or trusted by themselves. Authorize only a freshly captured candidate
    // following an explicit tap of Pair Pen Button, never by hardcoded ID.
    let now = std::time::Instant::now();
    if state.pairing_until.is_some_and(|until| now <= until)
        && device > 0 && code == 20 && action == 1 && repeat == 0 {
        state.paired_id = Some(device);
        state.pairing_until = None;
        state.last = None;
        log::info!("CADCraft: user paired pen input device {device}");
    }
    // Auto-recognize only an exact same-device pen button RELEASE observed
    // within 8 seconds of a real TOOL_TYPE_STYLUS hover. This excludes
    // generic keyboard DPAD and avoids authorizing device IDs by number alone.
    if device > 0 && code == 20 && action == 1 && repeat == 0
        && state.hover_attested.is_some_and(|(id, when)|
            id == device && now.duration_since(when) <= std::time::Duration::from_secs(8))
    {
        if state.auto_paired_id != Some(device) {
            state.auto_paired_id = Some(device);
            state.last = None;
            log::info!("CADCraft: hover-attested pen input device {device} auto-paired for session");
        }
    }
    if !state.allowed_ids.contains(&device)
        && state.paired_id != Some(device)
        && state.auto_paired_id != Some(device)
    {
        return false;
    }
    // Accept first press/release edge from the named pen, even if the paired
    // edge is lost by MagicOS. Never swallow physical keyboard arrows.
    if (action == 0 || action == 1) && repeat == 0 {
        let now = std::time::Instant::now();
        if state.last.is_none_or(|t| now.duration_since(t) >= std::time::Duration::from_millis(550))
            && state.events.len() < 16 {
            state.events.push(code as u8);
            state.accepted_count = state.accepted_count.saturating_add(1);
            state.last = Some(now);
            log::info!("CADCraft: verified Magic-Pencil button code={code} device={device}");
        }
    }
    true
}
#[cfg(feature = "native-activity")]
pub fn cad_stylus_observe_mouse(device: i32, action: i32, buttons: i32) {
    if action != 11 && action != 12 { return; }
    if let Ok(mut state) = CAD_STYLUS_KEYS.lock() {
        state.raw_mouse_button_count = state.raw_mouse_button_count.saturating_add(1);
        state.last_mouse_button = Some((device, action, buttons));
    }
}
#[cfg(feature = "native-activity")]
pub fn cad_stylus_native_status() -> String {
    if let Ok(state) = CAD_STYLUS_KEYS.lock() {
        format!(
            "Native enabled: {} | Verified IDs: {:?} | Paired input ID (this session): {:?} | Auto-paired ID (this session): {:?} | Recent stylus hover ID: {:?} | Last key input source (device, hex): {:?} | Pairing armed: {} | Candidate DPAD: {} | Accepted pen buttons: {} | Last candidate (device, key, action): {:?} | Raw mouse-button candidates: {} | Last mouse (device, action, buttons): {:?}",
            state.enabled, state.allowed_ids, state.paired_id,
            state.auto_paired_id, state.hover_attested.map(|(id, _)| id),
            state.last_key_source.map(|(id, src)| format!("{id}, {src:#x}")),
            state.pairing_until.is_some_and(|deadline| deadline >= std::time::Instant::now()),
            state.candidate_count, state.accepted_count, state.last_candidate,
            state.raw_mouse_button_count, state.last_mouse_button
        )
    } else { "Native input state lock unavailable".to_owned() }
}
#[cfg(feature = "native-activity")]
pub fn cad_stylus_native_take() -> Vec<u8> {
    if let Ok(mut state) = CAD_STYLUS_KEYS.lock() {
        std::mem::take(&mut state.events)
    } else { Vec::new() }
}
'''
    original += r'''
// CADCRAFT_STYLUS_HOVER: native motion coordinates (physical pixels).
#[cfg(feature = "native-activity")]
static CAD_HOVER_POINT: std::sync::Mutex<Option<(f32, f32)>> =
    std::sync::Mutex::new(None);
#[cfg(feature = "native-activity")]
pub fn cad_stylus_hover_capture(x: f32, y: f32, action: i32) {
    if let Ok(mut point) = CAD_HOVER_POINT.lock() {
        match action {
            7 | 9 if x.is_finite() && y.is_finite() => *point = Some((x, y)),
            0 | 1 | 3 | 10 => *point = None,
            _ => {}
        }
    }
}
#[cfg(feature = "native-activity")]
pub fn cad_stylus_hover_current() -> Option<(f32, f32)> {
    CAD_HOVER_POINT.lock().ok().and_then(|p| *p)
}
'''
    root.write_text(original, encoding="utf-8")

    native = vendor / "src/native_activity/mod.rs"
    original = native.read_text(encoding="utf-8")
    # The previous implementation intercepted AFTER pre_dispatch; some
    # MagicOS pen releases are consumed by that IME pre-dispatch stage.
    # Always identify the verified device and key BEFORE it runs.
    anchor = "        if let Ok(Some(ndk_event)) = queue.event() {"
    if original.count(anchor) != 1:
        raise SystemExit("NativeActivity input queue changed; refuse pen interception")
    injected = """        if let Ok(Some(ndk_event)) = queue.event() {
            // CADCraft: intercept a named HONOR Magic-Pencil 4s keyboard event
            // BEFORE pre_dispatch can consume its orphan key-release.
            // All non-pen keys still follow the stock Android/winit path.
            if let ndk::event::InputEvent::KeyEvent(ref key) = ndk_event {
                let ptr = key.ptr().as_ptr();
                let device = unsafe { ndk_sys::AInputEvent_getDeviceId(ptr) };
                let code = unsafe { ndk_sys::AKeyEvent_getKeyCode(ptr) };
                let action = unsafe { ndk_sys::AKeyEvent_getAction(ptr) };
                let repeat = unsafe { ndk_sys::AKeyEvent_getRepeatCount(ptr) };
                let source = unsafe { ndk_sys::AInputEvent_getSource(ptr) } as i32;
                crate::cad_stylus_note_key_source(device, code, action, repeat, source);
                if crate::cad_stylus_capture(device, code, action, repeat) {
                    queue.finish_event(ndk_event, true);
                    return true;
                }
            }
            // MagicOS can emit pen side buttons as mouse actions instead of keys.
            // Never intercept input from an unrecognized touchpad or mouse.
            if let ndk::event::InputEvent::MotionEvent(ref motion) = ndk_event {
                let ptr = motion.ptr().as_ptr();
                let device = unsafe { ndk_sys::AInputEvent_getDeviceId(ptr) };
                let action = unsafe { ndk_sys::AMotionEvent_getAction(ptr) } & 0xff;
                let buttons = unsafe { ndk_sys::AMotionEvent_getButtonState(ptr) } as i32;
                crate::cad_stylus_observe_mouse(device, action, buttons);
                if action == 11 && buttons & (2 | 32 | 64) != 0 &&
                    crate::cad_stylus_capture(device, 20, 0, 0) {
                    queue.finish_event(ndk_event, true);
                    return true;
                }
            }
            // Hover events remain in the stock winit queue; this is a copy
            // for the CAD-only visual pointer, not an input interception.
            if let ndk::event::InputEvent::MotionEvent(ref motion) = ndk_event {
                let ptr = motion.ptr().as_ptr();
                let action = unsafe { ndk_sys::AMotionEvent_getAction(ptr) } & 0xff;
                if unsafe { ndk_sys::AMotionEvent_getToolType(ptr, 0) } == 2 {
                    let device = unsafe { ndk_sys::AInputEvent_getDeviceId(ptr) };
                    let x = unsafe { ndk_sys::AMotionEvent_getX(ptr, 0) };
                    let y = unsafe { ndk_sys::AMotionEvent_getY(ptr, 0) };
                    crate::cad_stylus_hover_capture(x, y, action);
                    crate::cad_stylus_observe_hover_device(device, action);
                }
            }
"""
    native.write_text(original.replace(anchor, injected, 1), encoding="utf-8")
    print("PASS: native stylus-only capture plus safe updater Activity method")



def patch_cadcraft_ui(source: Path) -> None:
    """Persist wheel customization through native prefs without changing desktop behavior."""
    lib = source / "crates/ui-egui/src/lib.rs"
    src = lib.read_text(encoding="utf-8")

    def replace_once(text: str, needle: str, replacement: str) -> str:
        if text.count(needle) != 1:
            raise SystemExit("CADCraft v0.21.0 UI anchor changed; refusing unreviewed patch: " + needle[:70])
        return text.replace(needle, replacement, 1)

    src = replace_once(src, "pub mod menus;\n",
        'pub mod menus;\n#[cfg(target_os = "android")]\npub mod cadcraft_android_wheel;\n')
    src = replace_once(src, "    pub last_pgp_dir: Option<String>,\n",
        """    pub last_pgp_dir: Option<String>,
    /// Android-only PhotoCraft-style CAD stylus wheel controls.
    pub cad_wheel_open: bool,
    pub cad_wheel_enabled: bool,
    pub cad_wheel_customize: bool,
    pub cad_wheel_actions: Vec<String>,
    pub cad_wheel_size: f32,
    pub cad_wheel_opacity: f32,
""")
    src = replace_once(src, "            last_pgp_dir: None,\n",
        """            last_pgp_dir: None,
            cad_wheel_open: false,
            cad_wheel_enabled: true,
            cad_wheel_customize: false,
            cad_wheel_actions: vec![
                "select", "line", "circle", "ui.panel.layers", "pan", "trim", "redo", "undo",
            ].into_iter().map(str::to_string).collect(),
            cad_wheel_size: 0.75,
            cad_wheel_opacity: 0.85,
""")
    src = replace_once(src, "        prefs.to_string()\n",
        """        #[cfg(target_os = "android")]
        {
            prefs["cadWheelPresetVersion"] = json!(2);
            prefs["cadWheelEnabled"] = json!(self.ui.cad_wheel_enabled);
            prefs["cadWheelActions"] = json!(self.ui.cad_wheel_actions);
            prefs["cadWheelSize"] = json!(self.ui.cad_wheel_size);
            prefs["cadWheelOpacity"] = json!(self.ui.cad_wheel_opacity);
        }
        prefs.to_string()
""")
    src = replace_once(src, '        if let Some(keys) = v.get("shortcuts").filter(|k| k.is_object()) {\n',
        """        #[cfg(target_os = "android")]
        {
            if let Some(enabled) = v.get("cadWheelEnabled").and_then(Value::as_bool) {
                self.ui.cad_wheel_enabled = enabled;
            }
            if let Some(actions) = v.get("cadWheelActions").and_then(Value::as_array) {
                if actions.len() == 8
                    && actions.iter().all(|v| v.as_str().is_some_and(crate::cadcraft_android_wheel::valid_action))
                {
                    self.ui.cad_wheel_actions = actions.iter()
                        .filter_map(Value::as_str).map(str::to_string).collect();
                }
            }
            if let Some(size) = v.get("cadWheelSize").and_then(Value::as_f64) {
                if size.is_finite() {
                    // Previous Android.4 stored 100% as the untouched default.
                    // Upgrade that default to 75%, preserve other user choices.
                    let old_preset = v.get("cadWheelPresetVersion").and_then(Value::as_u64)
                        .unwrap_or(1) < 2;
                    self.ui.cad_wheel_size =
                        if old_preset && (size - 1.0).abs() < 0.0001 { 0.75 }
                        else { (size as f32).clamp(0.75, 1.25) };
                }
            }
            if let Some(opacity) = v.get("cadWheelOpacity").and_then(Value::as_f64) {
                if opacity.is_finite() { self.ui.cad_wheel_opacity = (opacity as f32).clamp(0.60, 1.0); }
            }
        }
        if let Some(keys) = v.get("shortcuts").filter(|k| k.is_object()) {
""")
    src = replace_once(src, "        if let Some(had_keyboard) = self.opening.show(ui.ctx()) {\n",
        """        #[cfg(target_os = "android")]
        crate::cadcraft_android_wheel::show(self, ui.ctx(), ui.max_rect());
        if let Some(had_keyboard) = self.opening.show(ui.ctx()) {
""")
    lib.write_text(src, encoding="utf-8")

    template = Path(__file__).with_name("cadcraft_android_wheel.rs")
    if not template.is_file():
        raise SystemExit("Missing reviewed Android wheel module")
    dest = source / "crates/ui-egui/src/cadcraft_android_wheel.rs"
    if dest.exists():
        raise SystemExit("CADCraft wheel module exists upstream; refusing overwrite")
    dest.write_bytes(template.read_bytes())
    # Android-only Save Changes D/S/C shortcuts. Preserve desktop upstream.
    close_path = source / "crates/ui-egui/src/closing.rs"
    close_src = close_path.read_text(encoding="utf-8")
    close_src = replace_once(close_src, 'RichText::new(crate::tl!("Save")).color(t.text)',
        'RichText::new(format!("{}  [S]", crate::tl!("Save"))).color(t.text)')
    close_src = replace_once(close_src, 'egui::Button::new(crate::tl!("Cancel")).min_size(size)',
        'egui::Button::new(format!("{}  [C]", crate::tl!("Cancel"))).min_size(size)')
    close_src = replace_once(close_src, 'egui::Button::new(crate::tl!("Don\'t Save")).min_size(size)',
        'egui::Button::new(format!("{}  [D]", crate::tl!("Don\'t Save"))).min_size(size)')
    close_src = replace_once(close_src, """        if crate::framework::escape_pressed(ui.ctx()) {
            choice = Some(Choice::Cancel);
        }
""", """        // Android tablet's physical keyboard: match other ArtCraft Save
        // dialogs. Only while this modal is visible, and never with Ctrl/Alt.
        #[cfg(target_os = "android")]
        {
            let picked = ui.input_mut(|i| {
                if i.modifiers.ctrl || i.modifiers.alt || i.modifiers.command {
                    return None;
                }
                if i.consume_key(egui::Modifiers::NONE, egui::Key::D) {
                    Some(Choice::Discard)
                } else if i.consume_key(egui::Modifiers::NONE, egui::Key::S) {
                    Some(Choice::Save)
                } else if i.consume_key(egui::Modifiers::NONE, egui::Key::C) {
                    Some(Choice::Cancel)
                } else { None }
            });
            if picked.is_some() { choice = picked; }
        }
        if crate::framework::escape_pressed(ui.ctx()) {
            choice = Some(Choice::Cancel);
        }
""")
    close_src = replace_once(close_src, 'ui.set_width(360.0);', 'ui.set_width((ctx.content_rect().width()-48.0).clamp(210.0,400.0));')
    i=close_src.index('            let size = vec2(84.0, 22.0);',close_src.index('"cc_close_prompt"'))
    j=close_src.index('        });',i)
    close_src=close_src[:i]+"""            ui.spacing_mut().item_spacing.x=8.0;
            let dark=ui.visuals().dark_mode;
            let edge=if dark {egui::Color32::from_white_alpha(160)}else{egui::Color32::from_black_alpha(112)};
            let wash=if dark {egui::Color32::from_white_alpha(20)}else{egui::Color32::from_black_alpha(12)};
            let width=(ui.available_width()-16.0)/3.0;
            let action=|label:String,primary:bool|{
                egui::Button::new(RichText::new(label).color(if primary {egui::Color32::WHITE}else{t.text}))
                    .min_size(vec2(width,36.0)).corner_radius(16)
                    .fill(if primary {egui::Color32::from_rgb(184,37,70)}else{wash})
                    .stroke(egui::Stroke::new(1.0,if primary {egui::Color32::from_rgb(235,108,134)}else{edge}))
            };
            if ui.add(action(format!("(S) {}",crate::tl!("Save")),true)).clicked(){choice=Some(Choice::Save);}
            if ui.add(action(format!("(C) {}",crate::tl!("Cancel")),false)).clicked(){choice=Some(Choice::Cancel);}
            if ui.add(action(format!("(D) {}",crate::tl!("Don't Save")),false)).clicked(){choice=Some(Choice::Discard);}
"""+close_src[j:]
    close_path.write_text(close_src, encoding="utf-8")
    print("PASS: Android-only Save Changes D/S/C hints and modal-scoped input shortcuts.")

    # JNI bridge is compiled only for the Android UI target; no desktop graph changes.
    cargo = source / "crates/ui-egui/Cargo.toml"
    manifest = cargo.read_text(encoding="utf-8")
    dep_section = """\n[target.'cfg(target_os = "android")'.dependencies]\ncadcraft-android-updater-bridge = { path = "../cadcraft-android-updater-bridge" }
android-activity = { version = "0.6", default-features = false, features = ["native-activity"] }\n"""
    if "cadcraft-android-updater-bridge" in manifest or "[target.'cfg(target_os = \"android\")'.dependencies]" in manifest:
        raise SystemExit("CADCraft Android JNI dependencies changed; inspect manifest")
    cargo.write_text(manifest + dep_section, encoding="utf-8")
    # JNI unsafe boundary is in a tiny Android-only crate, outside the
    # upstream UI crate which forbids unsafe code.
    bridge = source / "crates/cadcraft-android-updater-bridge"
    bridge_src = bridge / "src"
    bridge_src.mkdir(parents=True, exist_ok=True)
    (bridge / "Cargo.toml").write_text(
        '[package]\nname = "cadcraft-android-updater-bridge"\nversion = "0.1.0"\nedition = "2021"\n'
        '[dependencies]\njni = "0.21"\nndk-context = "0.1"\nandroid-activity = { version = "0.6", default-features = false, features = ["native-activity"] }\n', encoding="utf-8")
    (bridge_src / "lib.rs").write_text(
        Path(__file__).with_name("cadcraft_android_updater_bridge.rs").read_text(encoding="utf-8"),
        encoding="utf-8")
    print("PASS: 8 CAD actions, live size/opacity preview, native updater entry and saved prefs staged.")


def prepare_exact_icon(reference: Path, source: Path) -> None:
    """Generate the PNG and an embedded matching 64px Cc menu/wheel icon."""
    import subprocess
    from PIL import Image
    root = Path(__file__).resolve().parent.parent
    png = reference / "assets/cadcraft/cc-icon-1024.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "java", "-Djava.awt.headless=true",
        str(root / "tools/CadCraftIcon.java"),
        str(root / "assets/cadcraft/Cc-launcher-icon.svg"),
        str(png)
    ], check=True)
    icon = Image.open(png).convert("RGBA")
    if icon.getpixel((icon.width // 2, icon.height // 6))[:3] != (209, 49, 83):
        raise SystemExit("Cc icon is not exact #D13153: refusing Android build")
    raw = icon.resize((64, 64), Image.Resampling.LANCZOS).tobytes()
    if len(raw) != 64 * 64 * 4:
        raise SystemExit("Invalid CADCraft native menu icon")
    (source / "crates/ui-egui/src/cadcraft_cc_icon.rgba").write_bytes(raw)
    # Transparent cream glyph for the circular solid-pink center hub, preserving
    # the exact Cc letterforms (never place a rounded square inside the hub).
    work = icon.resize((256, 256), Image.Resampling.LANCZOS)
    pixels = work.load()
    glyph = Image.new("RGBA", work.size, (0, 0, 0, 0))
    gp = glyph.load()
    for y in range(256):
        for x in range(256):
            r, g, b, a = pixels[x, y]
            coverage = max(0, min(255, round((g - 49) * 255 / (228 - 49))))
            if coverage > 1 and a > 0:
                gp[x, y] = (243, 228, 231, round(a * coverage / 255))
    bbox = glyph.getbbox()
    if bbox is None:
        raise SystemExit("Cc center glyph extraction failed")
    glyph = glyph.crop(bbox)
    glyph.thumbnail((52, 39), Image.Resampling.LANCZOS)
    center = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    center.alpha_composite(glyph, ((64 - glyph.width) // 2, (64 - glyph.height) // 2))
    (source / "crates/ui-egui/src/cadcraft_cc_glyph.rgba").write_bytes(center.tobytes())
    from cadcraft_icon_fix import patch_reference
    patch_reference(reference)
    print("PASS: Cc menu/wheel artwork uses exact supplied red #D13153 and cream #F3E4E7.")


def patch_test_apk_version(reference: Path) -> None:
    """Show the full ArtCraft Android revision in App Info, not only 0.21.0.

    This patches only the workflow's disposable reference checkout. The public
    reference builder and upstream CADCraft source are left untouched.
    """
    builder = reference / "lib/build-common.sh"
    source = builder.read_text(encoding="utf-8")
    anchor = 'PY\n)"\n\n# The shared craft-fonts'
    if source.count(anchor) != 1:
        raise SystemExit("CADCraft Android APP_VERSION builder anchor changed; refuse version override")
    replacement = (
        'PY\n)"\n'
        '# CADCraft isolated TEST APK versionName; keep upstream source at v0.21.0.\n'
        'if [[ "$APP" == "cadcraft" && ( "$PACKAGENAME" == "com.artcraft.cadcraft.candidatev0210a1" ) ]]; then\n'
        '  APP_VERSION="0.21.0-android.1"\n'
        'fi\n\n'
        '# The shared craft-fonts'
    )
    builder.write_text(source.replace(anchor, replacement, 1), encoding="utf-8")
    print("PASS: isolated Android test versionName 0.21.0-android.1 (App Info).")


def install_shell_updater_dispatch(reference: Path) -> None:
    """Use the generated shell's existing AndroidApp + JNI 0.22 route."""
    builder = reference / "lib/build-common.sh"
    src = builder.read_text(encoding="utf-8")
    anchor = "        {inner_ui}\n        if self.back_pending {{"
    if src.count(anchor) != 1:
        raise SystemExit("CADCraft shell updater hook changed")
    replacement = '''        {inner_ui}
        // CADCRAFT_SHELL_UPDATER_V2: consume a one-shot menu request after rendering.
        let update_requested = ui.ctx().data_mut(|d| {{
            let id = egui::Id::new("cadcraft.updater.request");
            let value = d.get_temp::<bool>(id).unwrap_or(false);
            d.remove::<bool>(id);
            value
        }});
        if update_requested {{
            let app = self.app.clone();
            let ctx = ui.ctx().clone();
            app.clone().run_on_java_main_thread(Box::new(move || {{
                let jvm = unsafe {{ JavaVM::from_raw(app.vm_as_ptr() as *mut _) }};
                let result = jvm.attach_current_thread(|env| -> jni::errors::Result<()> {{
                    let raw = app.activity_as_ptr() as jni::sys::jobject;
                    let activity = unsafe {{ env.as_cast_raw::<JObject>(&raw)? }};
                    env.call_method(&*activity, jni_str!("cadCheckUpdates"), jni_sig!("()V"), &[])?;
                    Ok(())
                }});
                if let Err(error) = result {{
                    log::error!("CADCraft updater dispatch failed: {{error}}");
                    ctx.data_mut(|d| d.insert_temp(egui::Id::new("cadcraft.updater.error"),
                        format!("Android updater unavailable: {{error}}")));
                    ctx.request_repaint();
                }}
            }}));
        }}
        if self.back_pending {{'''
    builder.write_text(src.replace(anchor, replacement, 1), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--reference", required=True, type=Path)
    args = p.parse_args()
    apply(args.source)
    patch_cadcraft_ui(args.source)
    prepare_exact_icon(args.reference, args.source)
    install_cadcraft_updater(args.reference)
    install_pen_button(args.reference)
    patch_test_apk_version(args.reference)
    install_shell_updater_dispatch(args.reference)


if __name__ == "__main__":
    main()
