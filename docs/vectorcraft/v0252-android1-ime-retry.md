# v0.25.2 ARM64 retry: IME API compatibility

Run 47770751242 passed compiled behavior gates, then failed in the Android
egui-winit vendor at E0027 (PlatformOutput.retired_ime_resets). That field
carries dropped request identities, not successful native acknowledgements.

This overlay ports the official egui ResetBridge at 8358d9ab9e0313462ffdb5bdc6980014c65d2a10 to the
pinned Android clipboard fork, using the existing native Java queue.
The backend dispatches settled, current requests once and publishes only
the dispatched opaque ID; the actual Java acknowledgement is delivered
through the existing adapter and fed back to the backend. Superseded,
invalidated, or abandoned requests are retired rather than completed.
The framework's duplicate temp-token publisher is removed. The standalone
regression harness uses actual pinned egui ID/output types and a mock
winit event enum; device IME behavior is still unverified.

The full compiled behavior gates and final package, signature and ARM64
verification remain mandatory. No permanent keys or production writes.
