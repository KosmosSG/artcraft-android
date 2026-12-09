//! Packet-local native pan provenance for the isolated VectorCraft candidate.
//! Diagnostic counts only; no timestamps, device identifiers, positions or synthetic events.
use std::cell::Cell;
use std::marker::PhantomData;
use std::rc::Rc;
use std::sync::atomic::{AtomicUsize, Ordering};
static GLASS_TOTAL: AtomicUsize = AtomicUsize::new(0);
static GLASS_APPLIED: AtomicUsize = AtomicUsize::new(0);
pub fn vc_glass_pan_total() -> usize { GLASS_TOTAL.load(Ordering::Relaxed) }
pub fn vc_glass_canvas_applied_total() -> usize { GLASS_APPLIED.load(Ordering::Relaxed) }

/// The native recognizer that dispatched the current pan callback.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum VcPanOrigin {
    /// Recognized two-finger movement on the touchscreen glass.
    Glass,
    /// Recognized physical trackpad pan.
    Trackpad,
}

std::thread_local! {
    static ORIGIN: Cell<Option<VcPanOrigin>> = const { Cell::new(None) };
}

/// Read the current synchronous callback's origin. Outside it, return None.
pub fn vc_pan_origin() -> Option<VcPanOrigin> {
    ORIGIN.with(Cell::get)
}

/// A non-Send guard restoring the previous origin even on unwind.
#[must_use]
pub(crate) struct VcPanScope {
    previous: Option<VcPanOrigin>,
    _same_thread: PhantomData<Rc<()>>,
}

pub(crate) fn vc_pan_scope(origin: VcPanOrigin) -> VcPanScope {
    if origin == VcPanOrigin::Glass { GLASS_TOTAL.fetch_add(1, Ordering::Relaxed); }
    let previous = ORIGIN.with(|cell| cell.replace(Some(origin)));
    VcPanScope { previous, _same_thread: PhantomData }
}

impl Drop for VcPanScope {
    fn drop(&mut self) {
        ORIGIN.with(|cell| cell.set(self.previous));
    }
}

/// Approved baseline sign/gain, applied once to a proven native packet.
/// Unknown devices, non-canvas regions and modified canvas wheels are unchanged.
pub fn vc_pan_gain(origin: Option<VcPanOrigin>, popup: bool, canvas: bool,
                   modified: bool) -> (f32, f32) {
    if origin.is_none() {
        return (1.0, 1.0);
    }
    if popup {
        return (1.0, -1.0);
    }
    if canvas && !modified {
        return match origin {
            Some(VcPanOrigin::Glass) => { GLASS_APPLIED.fetch_add(1, Ordering::Relaxed); (1.15, 1.15) },
            Some(VcPanOrigin::Trackpad) => (-1.15, -1.15),
            None => (1.0, 1.0),
        };
    }
    (1.0, 1.0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mixed_callbacks_never_share_origin() {
        assert_eq!(vc_pan_origin(), None);
        for origin in [VcPanOrigin::Glass, VcPanOrigin::Trackpad, VcPanOrigin::Glass] {
            {
                let _scope = vc_pan_scope(origin);
                assert_eq!(vc_pan_origin(), Some(origin));
            }
            assert_eq!(vc_pan_origin(), None);
        }
    }

    #[test]
    fn nested_dispatch_restores_outer_and_unwind_clears() {
        let result = std::panic::catch_unwind(|| {
            let _glass = vc_pan_scope(VcPanOrigin::Glass);
            {
                let _pad = vc_pan_scope(VcPanOrigin::Trackpad);
                assert_eq!(vc_pan_origin(), Some(VcPanOrigin::Trackpad));
            }
            assert_eq!(vc_pan_origin(), Some(VcPanOrigin::Glass));
            panic!("intentional callback failure");
        });
        assert!(result.is_err());
        assert_eq!(vc_pan_origin(), None);
    }

    #[test]
    fn origin_is_thread_local() {
        let _glass = vc_pan_scope(VcPanOrigin::Glass);
        assert_eq!(std::thread::spawn(vc_pan_origin).join().unwrap(), None);
        assert_eq!(vc_pan_origin(), Some(VcPanOrigin::Glass));
    }

    #[test]
    fn approved_signs_and_popup_exclusions() {
        let glass = Some(VcPanOrigin::Glass);
        let pad = Some(VcPanOrigin::Trackpad);
        assert_eq!(vc_pan_gain(glass, false, true, false), (1.15, 1.15));
        assert_eq!(vc_pan_gain(pad, false, true, false), (-1.15, -1.15));
        for origin in [glass, pad] {
            assert_eq!(vc_pan_gain(origin, true, true, false), (1.0, -1.0));
            assert_eq!(vc_pan_gain(origin, true, false, false), (1.0, -1.0));
            assert_eq!(vc_pan_gain(origin, false, true, true), (1.0, 1.0));
            assert_eq!(vc_pan_gain(origin, false, false, false), (1.0, 1.0));
        }
        assert_eq!(vc_pan_gain(None, true, true, false), (1.0, 1.0));
    }
}
