
// Separate, opt-in native input owner for the HONOR Magic-Pencil 4s.
// Android Java validates the exact device name, and supplies matching IDs.
// Unrecognized IDs (including a physical keyboard) NEVER reach this queue.
#[cfg(feature = "native-activity")]
struct PdfStylusNativeKeys {
    enabled: bool,
    allowed_ids: Vec<i32>,
    events: Vec<u8>,
    last_single: Option<std::time::Instant>,
    last_double: Option<std::time::Instant>,
    observed_releases: u64,
    accepted_releases: u64,
    last_device: i32,
    last_code: i32,
    last_matched: bool,
}
#[cfg(feature = "native-activity")]
static PDF_STYLUS_NATIVE_KEYS: std::sync::Mutex<PdfStylusNativeKeys> =
    std::sync::Mutex::new(PdfStylusNativeKeys {
        enabled: false,
        allowed_ids: Vec::new(),
        events: Vec::new(),
        last_single: None,
        last_double: None,
        observed_releases: 0, accepted_releases: 0, last_device: -1, last_code: -1, last_matched: false,
    });

#[cfg(feature = "native-activity")]
pub fn pdf_stylus_configure(enabled: bool, ids: &[i32]) {
    if let Ok(mut state) = PDF_STYLUS_NATIVE_KEYS.lock() {
        let ids: Vec<i32> = ids.iter().copied().take(16).filter(|id| *id >= 0).collect();
        if state.enabled != enabled || state.allowed_ids != ids {
            state.events.clear();
            state.last_single = None;
            state.last_double = None;
        }
        state.enabled = enabled;
        state.allowed_ids = ids;
    }
}

#[cfg(feature = "native-activity")]
pub fn pdf_stylus_native_capture(device: i32, code: i32, action: i32, repeat: i32) -> bool {
    let Ok(mut state) = PDF_STYLUS_NATIVE_KEYS.lock() else { return false };
    if code != 19 && code != 20 { return false; }
    let matched = state.allowed_ids.contains(&device);
    if action == 1 && repeat == 0 {
        state.observed_releases = state.observed_releases.saturating_add(1);
        state.last_device = device;
        state.last_code = code;
        state.last_matched = matched;
    }
    if !state.enabled || !matched { return false; }
    // Consume BOTH DOWN and UP, but only the first UP (release) triggers.
    // Otherwise Android's usual DPAD navigation can change open menus.
    if action == 1 && repeat == 0 {
        let now = std::time::Instant::now();
        let last = if code == 19 { state.last_double } else { state.last_single };
        if last.is_none_or(|t| now.duration_since(t) >= std::time::Duration::from_millis(650))
            && state.events.len() < 16 {
            state.events.push(code as u8);
            state.accepted_releases = state.accepted_releases.saturating_add(1);
            if code == 19 { state.last_double = Some(now); }
            else { state.last_single = Some(now); }
            log::info!("PdfStylusWheel: validated native pen button code={code} device={device}");
        }
    }
    true
}

// Read-only session counters distinguish disabled/unmatched input from an absent event.
#[cfg(feature = "native-activity")]
pub fn pdf_stylus_native_key_snapshot() -> (u64, u64, i32, i32, bool) {
    PDF_STYLUS_NATIVE_KEYS.lock().map(|s| (s.observed_releases, s.accepted_releases,
        s.last_device, s.last_code, s.last_matched)).unwrap_or((0, 0, -1, -1, false))
}

#[cfg(feature = "native-activity")]
pub fn pdf_stylus_native_take() -> Vec<u8> {
    if let Ok(mut state) = PDF_STYLUS_NATIVE_KEYS.lock() {
        std::mem::take(&mut state.events)
    } else {
        Vec::new()
    }
}

// Observe pen hover before NativeActivity forwards input to winit. Native input
// can bypass Java View listeners, so neither route may be the sole source.
#[cfg(feature = "native-activity")]
static PDF_PEN_HOVER: std::sync::Mutex<Option<(f32, f32)>> = std::sync::Mutex::new(None);
#[cfg(feature = "native-activity")]
pub fn pdf_stylus_observe_motion(tool: i32, action: i32, x: f32, y: f32) {
    if let Ok(mut hover) = PDF_PEN_HOVER.lock() {
        if tool == 2 || tool == 4 {
            if (action == 7 || action == 9) && x.is_finite() && y.is_finite() {
                // Hover enter/move is useful even before the first pen contact.
                *hover = Some((x, y));
            } else if action == 0 || action == 1 || action == 2 ||
                      action == 3 || action == 10 ||
                      ((action == 7 || action == 9) && (!x.is_finite() || !y.is_finite())) {
                *hover = None;
            }
        } else if action == 0 {
            // A genuine other-pointer contact changes the input owner.
            *hover = None;
        }
        // Do not erase genuine pen hover because a stale hover/move from a
        // mouse/trackpad was delivered immediately afterwards.
    }
}
#[cfg(feature = "native-activity")]
pub fn pdf_stylus_native_hover() -> Option<(f32, f32)> {
    PDF_PEN_HOVER.lock().ok().and_then(|value| *value)
}
#[cfg(feature = "native-activity")]
pub fn pdf_stylus_clear_hover() {
    if let Ok(mut hover) = PDF_PEN_HOVER.lock() { *hover = None; }
}
#[cfg(all(test, feature = "native-activity"))]
mod hover_tests {
    #[test]
    fn pen_hover_never_survives_contact_exit_or_mouse() {
        for tool in [2, 4] {
            super::pdf_stylus_observe_motion(tool, 9, 12.0, 24.0);
            assert_eq!(super::pdf_stylus_native_hover(), Some((12.0, 24.0)));
            for end in [0, 1, 2, 3, 10] {
                super::pdf_stylus_observe_motion(tool, 7, 30.0, 40.0);
                super::pdf_stylus_observe_motion(tool, end, 30.0, 40.0);
                assert_eq!(super::pdf_stylus_native_hover(), None);
            }
        }
        super::pdf_stylus_observe_motion(2, 7, 12.0, 24.0);
        super::pdf_stylus_observe_motion(3, 7, 1.0, 2.0);
        assert_eq!(super::pdf_stylus_native_hover(), Some((12.0, 24.0)));
        super::pdf_stylus_observe_motion(3, 0, 1.0, 2.0);
        assert_eq!(super::pdf_stylus_native_hover(), None);
        super::pdf_stylus_observe_motion(2, 7, f32::NAN, 2.0);
        assert_eq!(super::pdf_stylus_native_hover(), None);
        super::pdf_stylus_observe_motion(2, 7, 1.0, 2.0);
        super::pdf_stylus_clear_hover();
        assert_eq!(super::pdf_stylus_native_hover(), None);
    }
}


#[cfg(all(test, feature = "native-activity"))]
#[test]
fn native_pen_buttons_respect_opt_in_and_device_allowlist() {
    pdf_stylus_configure(false, &[0, 42]);
    let before = pdf_stylus_native_key_snapshot();
    assert!(!pdf_stylus_native_capture(42, 20, 1, 0));
    assert!(pdf_stylus_native_take().is_empty());
    pdf_stylus_configure(true, &[0, 42]);
    assert!(!pdf_stylus_native_capture(99, 20, 1, 0));
    assert!(!pdf_stylus_native_capture(42, 21, 1, 0));
    assert!(pdf_stylus_native_take().is_empty());
    assert!(pdf_stylus_native_capture(42, 20, 0, 0));
    assert!(pdf_stylus_native_take().is_empty());
    assert!(pdf_stylus_native_capture(42, 20, 1, 0));
    assert_eq!(pdf_stylus_native_take(), vec![20]);
    assert!(pdf_stylus_native_capture(0, 19, 1, 0));
    assert_eq!(pdf_stylus_native_take(), vec![19]);
    let after = pdf_stylus_native_key_snapshot();
    assert_eq!(after.0 - before.0, 4);
    assert_eq!(after.1 - before.1, 2);
    assert_eq!((after.2, after.3, after.4), (0, 19, true));
    pdf_stylus_configure(false, &[]);
}


// PDFCRAFT_PALETTE_NATIVE_PRE_DISPATCH: NativeActivity offers keys to the IME
// before winit/egui. Claim only Escape (or Linux KEY_ESC mapped to Android Back)
// while the live command palette owns the keyboard. No allocation or JNI here.
#[cfg(feature = "native-activity")]
static PDF_PALETTE_STATE: std::sync::atomic::AtomicU8 = std::sync::atomic::AtomicU8::new(0);

#[cfg(feature = "native-activity")]
pub fn pdf_palette_native_exchange(open: bool) -> bool {
    use std::sync::atomic::Ordering::SeqCst;
    if !open {
        PDF_PALETTE_STATE.store(0, SeqCst);
        return false;
    }
    // 0 closed, 1 open, 2 requested. Atomically publish/open and drain.
    PDF_PALETTE_STATE.swap(1, SeqCst) == 2
}

#[cfg(feature = "native-activity")]
pub fn pdf_palette_native_capture(code: i32, scan: i32, action: i32, repeat: i32, meta: i32, flags: i32) -> bool {
    use std::sync::atomic::Ordering::SeqCst;
    if !(code == 111 || (code == 4 && scan == 1)) ||
        PDF_PALETTE_STATE.load(SeqCst) == 0 { return false; }
    // Android meta bits: Shift, Alt, Sym, Function, Ctrl and Meta.
    // Caps/Num/Scroll Lock do not turn Escape into a modified chord.
    if meta & 0x770ff == 0 && flags & 0x20 == 0 && repeat == 0 && (action == 0 || action == 1) {
        let _ = PDF_PALETTE_STATE.compare_exchange(1, 2, SeqCst, SeqCst);
    }
    true
}

#[cfg(all(test, feature = "native-activity"))]
#[test]
fn palette_pre_dispatch_repeated_openings_and_back_isolation() {
    assert!(!pdf_palette_native_exchange(false));
    assert!(!pdf_palette_native_capture(111, 1, 0, 0, 0, 0));
    for _ in 0..4 {
        assert!(!pdf_palette_native_exchange(true));
        assert!(!pdf_palette_native_capture(4, 158, 0, 0, 0, 0));
        assert!(!pdf_palette_native_capture(29, 30, 0, 0, 0, 0));
        assert!(pdf_palette_native_capture(111, 1, 0, 1, 0, 0));
        assert!(pdf_palette_native_capture(111, 1, 0, 0, 0x1000, 0));
        assert!(pdf_palette_native_capture(111, 1, 1, 0, 0, 0x20));
        assert!(!pdf_palette_native_exchange(true));
        assert!(pdf_palette_native_capture(4, 1, 0, 0, 0, 0));
        assert!(pdf_palette_native_exchange(true));
        assert!(!pdf_palette_native_exchange(true));
        assert!(!pdf_palette_native_exchange(false));
    }
    pdf_palette_native_exchange(true);
    assert!(pdf_palette_native_capture(111, 1, 1, 0, 0, 0));
    assert!(pdf_palette_native_exchange(true));
    pdf_palette_native_exchange(false);
    assert!(!pdf_palette_native_capture(111, 1, 1, 0, 0, 0));
}
