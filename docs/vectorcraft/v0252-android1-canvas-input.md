# Input migration: VectorCraft v0.25.2

This isolated overlay is not yet invoked by the APK workflow. It stages changes
on immutable upstream and craft-libs sources only; the protected baseline is
untouched. A registered live Android VectorCraft document opts in, never a
generic framework canvas, preview or presentation.

- The normal framework wheel router stays authoritative. Native touch pan,
  zoom and trackpad input are not replayed.
- For a hoverless native Zoom packet, only a single explicitly registered
  live canvas can receive an internal wheel share, without a pointer anchor.
  The existing Canvas center fallback then anchors it. No OS/egui event is
  synthesized. Reject other wheel, raw touch, pointer button and rotation
  packets, focused text, popups, modals and ambiguous canvas ownership.
- Raw legacy contacts are keyed by device and touch ID and must start inside
  the canvas. Native multitouch or competing wheel/zoom blocks the fallback
  for the contact run. End/cancel clears the movement. Only a nonzero,
  finite two-contact centroid step can be delivered, with natural X/Y.
- Two framework integration trials cover the first hoverless pinch and
  ambiguous canvas registration. More tests are required for touch and
  popup/modal routing before activating the overlay in candidate CI.
- Glass-to-wheel packet provenance, popup-only scroll sign, stylus,
  keyboard/IME and all subsequent performance overlays still require a
  coordinated migration. Do not trigger the ARM64 workflow yet.
