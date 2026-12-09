# ARM64 retry after E0599

Run 47786350615 passed all compiled gates including nine reset tests, then
failed compiling eframe because the pinned Android egui-winit lacks
mouse_motion_needs_repaint. The official backend revision 8358d9ab9e0313462ffdb5bdc6980014c65d2a10
uses a pointer-move gate and separate held-mouse-button state.

This port restores those semantics for raw mouse motion, clears button
state on focus loss/destruction, and retains the old Android CursorMoved
and touch behavior (no new suppression of physical cursor or glass input).
The regression harness compiles actual egui types, with a mock winit enum,
and exercises the default gate, explicit gate, drag and multi-button state.

The public API comparison found clipboard_image, clipboard_failure_count and
set_maximized are also absent; clipboard-image and desktop-window methods
are not added speculatively. Wgpu/glow native eframe integrations call the
missing mouse-motion method, which is now staged. Android compilation still
must confirm the rest of the reachable API. No gates are bypassed.
