# DesignCraft Android.6 isolated test

Baseline: published designcraft-v0.22.0-android.5, commit 8cc67af19c1ae4ab22724c8f03a0d5e294ec1b54. No production signer or release writes.

- Save As: native DesignCraft and IDML formats, upstream IDML loss warning retained, Android ACTION_CREATE_DOCUMENT with correct MIME.
- Save acknowledgement before marking the active revision saved; cancellation, failure, wrong extension, and stale revision leave work open. Ctrl+S reuses a supported existing path, otherwise opens the picker.
- Hardware Escape consumed before Activity Back dispatch and forwarded once to egui. System Back remains the Android.5 background action.
- Native MIME registration plus preserved existing IDML, INDD, INDT and PDF filters; Android selects defaults through its own UI. Providers with opaque content URI and generic MIME may not offer an extension-specific app. Do not register all octet-stream files.
- Source anchors are checked during CI; runtime acceptance still needed for both formats, cancellation, reopen, repeated Ctrl+S, file manager cold/warm start, ESC with editor/DCS dialog and system gesture.
- Lightweight ten-rule evidence; no permanent signing, merge or publication.

## Build #2 follow-up

The first run 48079574674 stopped before native compilation because the reviewed dependency lock still named the local Android.5 launcher. The Android.6 copy changes only that local version and retains exact reviewed dependency versions and --locked validation. Added scoped source contracts for all five file extensions, both content/file URI schemes, MIME and default chooser filters, and cold/warm intent routing, plus compiled manifest checks. The system default remains an Android user choice; actual HONOR File Manager behavior needs device testing.

## Device feedback / Build 3

Owner reports ESC still backgrounds app and File Manager asks again after Always. NativeActivity now consumes Escape before pre-dispatch, with narrowly guarded keyboard BACK fallback and matching Java policy. Native and Java signals are delivered as editor Escape. Genuine system Back remains unchanged. Preferred file registration now separates each MIME and each extension/scheme, with exact octet-stream extension matches and restricted wildcard fallback. Android/OEM resolver still owns defaults; the isolated package coexists with production and may compete. IDML is the supported InDesign extension (not ADML). Test native policy plus manifest; owner device verification required. Monotonic versionCode 16800022, no signing or publication.

## Build 4 device feedback

ESC still backgrounds the app on device after native interception. Replace unconditional Android Back backgrounding with API 34+ predictive gesture confirmation (valid touch coordinates, edge, inward movement, progress, committed callback). All unclassified Back callbacks and raw Back keys become editor Escape. API 33 and older cannot prove gesture origin: fall back to editor Escape instead of backgrounding, so edge-to-background requires API 34+ and OEM delivery of predictive events. No global key remapping. Retain Build 3 file associations and Save As. Log gesture classification for diagnosis. Device acceptance remains needed; no permanent signing or release.

## Build 5 workflow repair

Run 48105971850 failed before creating jobs. The Build 4 workflow title contained an unquoted colon followed by a space, invalid in a YAML plain scalar. Quote the entire workflow name. Retain the exact gesture-confirmed Back staging code, source checks, reviewed dependency lock and lightweight ten-rule reporting. Reserve versionCode 16800024 and distinct Build5 artifact. No permanent signing or public release.

## Build 6: owner-tested Build 5 follow-up

Preserve the tested gesture-confirmed Back policy and all previous overlays. Save As receives a compact 360-point responsive modal, dim backdrop, 22-point title, full-width dropdown, readable format labels and native theme accent. Existing native Save As backend, provider acknowledgement and IDML-loss guard unchanged. Capture common desktop physical Ctrl chords through both Java and NativeActivity; inject egui key events into the official upstream configurable keymap, preserving text-field/modal policy, existing clipboard and tool input paths. Native key policy unit tests added. No change to production or permanent signing. Actual device keyboard, light/dark visual and focus tests remain necessary. VersionCode 16800025, distinct Build6 artifact.

## Build 7: EffectCraft-inspired filename field

Adds editable filename prefilled from current document path/title, full-width field above the existing FilmCraft-inspired format dropdown, live extension preview, and invalid-name feedback. The confirmed name is passed to the existing native SAF request; choosing IDML then switching to DesignCraft in the loss guard retains the requested basename and changes the extension. Cancel/commit acknowledgement and revision guard remain unchanged. Existing Build 6 desktop keyboard overlay retained, Build 5 gesture fix retained. Unit tests cover invalid/empty names, duplicate extensions, format switching and Unicode. VersionCode 16800026, distinct Build7 artifact. No production signing or publication; physical UI/keyboard testing remains required.

## Build 8: source-staging correction

Build 6 run 48207776053 failed before Rust compilation because two dialogs contain `let title_top = ui.cursor().top();`. Narrow the staging anchor to the unique preceding `ui.set_max_width(width);` in the general modal. The pinned upstream was inspected and both title text anchors were individually unique. Build 7's filename feature is unchanged. VersionCode 16800027. Build 5 remains the device-tested baseline. No permanent signing or publication.

## Build 9: dropdown visual correction

Owner reports Build 8 otherwise good. Replace only the Save As floating format popup with a full-width inline expanding menu to prevent it covering hints or footer. Single accent highlight, no boxed inactive row, keyboard Up/Down/Enter selection and Escape closes list before closing Save As. Filename, extension validation, SAF, keyboard routing, gesture protection and all other overlays unchanged. Build 8 remains tested fallback. VersionCode 16800028; isolated ARM64 test only. Actual appearance and input require device testing.

## Build 10: targeted tool icon polish

Owner confirms Build 9 overall good; Selection and Hand toolbar glyphs look unusual. Replace concave filled Selection path with two convex pieces and use matching hollow Direct Selection silhouette. Draw Hand as a connected palm/finger/thumb outline. Align optional custom arrow glyph, preserve hotspot and native system Grab/Grabbing cursor, leave tool actions, hit targets and branding untouched. Save As and all Build 9 overlays unchanged. Source checks and ARM64 compilation; physical visual check remains pending. VersionCode 16800029; isolated test only, no permanent signing or publication.

## Build 11: owner-reported left/right edge swipe failure

Keep Build 10 keyboard ESC handling and all UI features. Add touch-only fallback in two transparent 12dp-wide by 160dp-tall center-edge View targets, requesting Android gesture exclusion only for those bounds. Require a single finger inward movement of at least 48dp with limited vertical motion, commit on release only; reject pen, mouse, multitouch, vertical drag, cancellation, tap and reversed swipe. Real predictive gestures remain supported outside these strips when the OS provides progress. Ambiguous Back callbacks still do not background. The reserved strips intentionally consume finger touches; other screen regions remain unchanged. OEM input routing and layout remain device-test requirements, especially gesture delivery on NativeActivity. Pure Java classification tests, source checks and lightweight Golden Rules review included. VersionCode 16800030, temporary isolated signing only.

## Build 12: CADCraft reference Save As layout

Owner provided a CADCraft screenshot: rounded compact dark card, generous inner padding, two stacked full-width filename/format fields, right-aligned Cancel and burgundy Choose location actions. Adapt only the DesignCraft Save As modal with a local light/dark palette and rounded frame, larger controls, and concise layout. Keep inline dropdown keyboard navigation, filename prefill and validation, auto extension, provider acknowledgement, IDML loss warning and confirmation. The routine filename preview is omitted to match the reference; invalid-name feedback remains. Build 11 edge swipe fallback and ESC protection retained, not yet device-tested. VersionCode 16800031, isolated ARM64 test only. No production signing or publication.

## Build 13: scoped CADCraft Save As staging repair

Build 12 run 48240327220 failed before Rust compilation because the general dialog and Find/Change Format Settings modal share the same title-row margin anchor. Narrow the replacement to the unique general dialog title-label context after its font update. Rehearsed the literal dialog replacements and two title-label loops against pinned v0.22.0 upstream with prior Save As, desktop, filename and dropdown stages; all anchors matched exactly once and the unrelated Find/Change modal margin remained intact. No change to Build 11 edge swipe classifier, ESC policy, save backend, or existing features. VersionCode 16800032, Build13 isolated ARM64 artifact, lightweight Golden Rules; no permanent signing or publication. Compilation and physical verification remain outstanding.

## Build 14: Android Cancel overlay compatibility

Build 13 failed because the original upstream Cancel expression was replaced by patch_v017_android.py with cancel_text to preserve translated (C) hints. Scope styling to dcSaveAs and retain cancel_text unchanged for other dialogs. Reconstructed dialogs.rs from the pinned upstream including the four legacy Android replacements, two interaction D/C/S changes, and all 35 subsequent dialog replacements (41 total), with unique anchor matching. No claim of full local Android compilation: actual complete source is reconstructed in CI and a new explicit staged-source gate verifies CAD Save As, D/C/S, filename, icons and edge/ESC contracts before Cargo. Preserve Build 11 gesture implementation unchanged, lightweight Golden Rules, no permanent signing or release. VersionCode 16800033.

## Build 15: device-reported edge swipe still fails in Build 14

Owner confirmed both edge gestures failed, while the CADCraft-style Save As and other checked features passed. Port navigation visibility and committed edge-start policy from CADCraft Android.7 run 48239138007 (commit 586d391aa6e1fcffd3a357a92d8b96299fc6776f). The Java fullscreen handler hid system bars and Rust fullscreen refresh also set HIDE_NAVIGATION; both now retain the navigation bar. Remove ineffective app-owned gesture strips and exclusions. A platform-confirmed left/right start plus committed invocation is sufficient even with no progress callback. Cancel on observed physical Escape/Back and focus loss; keep native raw Escape/Back capture and unclassified callback protection unchanged. API <34 remains fail-closed for unclassified Back, so minimisation there is not guaranteed. Host state-machine tests and actual staged source gate included. No change to tested Save As, D/C/S, icons, file association, wheel or other features. Navigation bar may now be visible, as in CADCraft. Device verification required. Isolated ARM64 versionCode 16800034; no permanent signing or production publication.
