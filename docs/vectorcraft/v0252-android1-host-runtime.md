# VectorCraft v0.25.2 host lifecycle / SAF migration

The official desktop and web shells install the Craft UI runtime and feed its
frame input on every raw-input hook. The legacy Android adapter did neither.
This new isolated overlay installs the same runtime and UI fonts, uses the
official raw_input/tick/frame_input/before_ui hooks, installs a Host with the
Android file service, and declares only single-Activity platform capabilities.

The old Services::start_pick / FilePick APIs no longer exist. The new Files
implementation preserves the Java SAF picker and URI commit transport, queues
one native picker at a time, handles cancellation and technical failure,
preserves the exact URI-mapped path, and commits save(bytes) on a worker.
Font-picker IDs continue to use the existing shared sequence. Generic folder
picking remains unsupported as in the old adapter. Existing settings, font
import, updater, shortcut and adaptive pointer code is not removed by this
overlay. The older menu-wide wheel smoothing/classifier is bypassed in favor
of the new native consumer. The About action now uses the upstream command.

This is staged and syntax-checked separately; no compiled Android behavior is
claimed. Full integration must reconcile the remaining approved legacy
overlays, particularly menu command registration, About/Updates, keyboard
and stylus/IME, performance, final Cargo/vendor selection and startup.
The final APK workflow is still blocked and has not been triggered.
