# FilmCraft v0.21.1 Android.4 isolated test

Baseline: published Android.6, 732fdaa4b33a4b6feb46be6d39807c0acf57f8b4. Official upstream v0.21.1 pinned to b2853f13f27f3bafdaf96666f9c5f121bf98f7df. Media and proxy location fallback hotfix (#5568); no direct UI/GPU changes in upstream diff. Preserve existing Android overlays, approved logos, SAF, input, system Back, theme and updater. Candidate package com.artcraft.filmcraft.candidate_v0211a4, version 0.21.1-android.4-test, versionCode 2101004. Test signature only; no production signing or publication. Existing compressed native packaging and release optimization remain. Ten Golden Rules review only, actual failures recorded without blocking optional reviews; successful build and isolated APK identity are required. Device media relocation and Android input validation remain pending.

## Android.2 Save As
Explicit Save As presents native project, supported timeline interchange formats and a route to the existing video/audio export screen. The existing asynchronous SAF picker is used for native and interchange saves; the selected suffix and remembered URI mapping stay together. Regular Save, D/C/S save and export commands retain their existing behavior. Test format selection, cancellation, extension handling, reopening project and interchange output on device before production signing.

## Android.3 Escape isolation
Physical Escape and keyboard-originated Back aliases use the existing Escape editor route, including both down/up events and D/C/S cancellation. System navigation Back (non-keyboard) still backgrounds the app. No time-based suppression of real Back gestures. Native file picker and Save As selector from Android.2 remain. Fixed visibility of native_dialogs::dialog_busy for the new menu guard. Actual keyboard mapping and edge gestures require tablet testing.

## Android.4 hardware Escape
Owner device test found Android.3 ESC still backgrounds the app. Consume explicit Escape and identified hardware Back aliases at dispatchKeyEvent, onKeyDown and onKeyUp; do not forward Escape to GameActivity. Deliver one direct editor key pair through JNI polling and the existing wake callback, or cancel D/C/S directly. Keep system Back callbacks separate. Physical device verification required, especially OEMs that synthesize a navigation event without keyboard identity.
