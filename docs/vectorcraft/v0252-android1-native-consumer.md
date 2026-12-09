# Native consumer checkpoint

Staged the pinned builder's actual egui-winit wheel callback. The callback
reads the native scoped origin synchronously, applies the baseline gains only
when a conservative prior-pass route identifies one document canvas (or a
popup), and keeps unknown source, noncanvas and modified canvas events
unchanged. The framework still decides the actual wheel recipient.
A conservative route can decline a remap (for example after a panel gesture)
rather than guess. The synthetic glass midpoint remains available for wheel
routing but does not trigger resting tool hover, borrowing or cursor paint;
real cursor moves, touches and button input clear the suppression. The existing
Android adapter's native pointer-icon override reads the same marker.

The candidate must not also run legacy adapter-wide point-wheel sign patches,
legacy glass packet counters or the global source classifier. The consumer
must be installed after final builder vendoring, and the final Cargo graph
must resolve the patched vendor. The isolated audit checks pinned source
anchors and Rust syntax only; no compilation or tablet gesture result is claimed.
The remaining full adapter API migration, IME and performance stages still
block an APK.
