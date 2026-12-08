# FilmCraft v0.21.0 Android compatibility candidate

## Immutable inputs
- Official stable tag: v0.21.0, published 2026-11-28 22:33 UTC, commit `1d72183dba1a424c16404741982472f98e294253`.
- Protected published baseline: filmcraft-v0.20.1-android.8, source `46a01ca4c593b452ce5e4fc20a4820a1371bca4e` (owner-approved test candidate; exact production-signed APK not separately device-tested).
- Reference builder: MostafaXS1/artcraft-android@ac54d62d9d2d6f663295a4afd8972a7a3e79f9af.
- Candidate: 0.21.0-android.1-test, `com.artcraft.filmcraft.candidate_v0210a1`, 2100001, ARM64, disposable signer, not for release.
- Official egui pin `f5025284445ea19c35f746d96fc0b75468b3f560`; winit pin unchanged `a517b3846ee8457d84ee4975110bfda6797c44dc`. Preserve upstream craft-libs dependencies, including craft-fcproj-format's separate pin. Do not replace with desktop binary or older vendor API.

## Port approach
Reuse exact Android.8 feature overlays (SAF/media/font import and nested 4 GiB scan, Fc branding, wheel icons/settings, early hover and project-open rebind, 80 ms polling, IME and keyboard, native updater and preview gestures); stage separate version/package metadata and updated egui/winit guard, retain existing source drift guards. Upstream moved shared UI/host and codecs to craft-libs; this first compatibility attempt is not proof those overlays compile or that the app works. CI must fail on incompatible anchors or Rust/Gradle errors rather than silently dropping functionality. No production keys, release, tag, merge, or other app changes.

## Required acceptance
- [ ] Build completes and APK verification passes (ABI, package, code, Fc pixels, feature markers, checksum, disposable signer).
- [ ] Owner installs alongside production on HONOR MagicPad 4.
- [ ] Home, Fc menu, file picker, touch, trackpad click, keyboard shortcuts, Escape, IME and D/C/S.
- [ ] Stylus wheel hover before first touch and after opening projects; wheel size/opacity/icons.
- [ ] Existing project open/save/reopen; video and audio imports, timeline scrub, playback, H.264 export and audio output; new craft-libs format behavior.
- [ ] SAF fonts and persisted shared folder; in-app updater and verified downloads; GPU/CPU fallback report.
- [ ] Separate original-certificate production handoff, exact signed APK testing and explicit publication approval.

No production update is authorized. Candidate CI may stop on upstream UI host or media API drift; inspect actual failures and port without bypassing safeguards.

## First build repair (7 December 2026)
Run #47745625581 passed source verification and overlay staging, then stopped before native compilation: the generated candidate Java directory used the new package but runtime_patch_v0210 still looked for the old `.test` path. Align the lookup with the pinned builder's package-to-directory convention, retain strict package and SAF/IME guards, and explicitly recognize the new candidate in all six Java updater test-only checks (including install denial). The original production package remains unchanged. Rebuild required; no APK yet.


## Android.1 device rejection and Android.2 recovery
Owner reported 7 Dec: Save Project D/C/S ineffective, underlying typing still active, Ctrl+S/O/W/Z etc. unresponsive, mixed light panel chrome and dark contents. Do not publish. Android.2 initializes the v0.21 shared runtime in the Android creator using its headless/NoWindows host, blocks keyboard/text/IME events for unsaved prompts before runtime processing, includes clip dialogs in the IME modal condition, routes physical Ctrl chords while the IME host has focus, and preserves file chords in focused text editors without overriding local undo. New side-by-side candidate `com.artcraft.filmcraft.candidate_v0210a2`, version `0.21.0-android.2-test`, code `2100002`. Existing production and rejected Android.1 remain untouched. Build and device tests still required. Owner also reported an installation dialog; exact wording not yet established.


## Android.2 build syntax repair
Run #47817141687 stopped during compatibility staging before native compilation because the Java Ctrl forwarding replacement contained literal backslash-n separators outside Python string literals. Correct the separators and add an early AST/compile and injected-code preflight for the Ctrl, modal and runtime host patches. This validates source construction, not actual Android behavior. Rebuild and owner acceptance still required.


## Android.2 Maven 429 recovery
Run #47833852746 failed during Gradle assembleRelease on Maven Central HTTP 429, after reaching Android packaging. Preserve all source fixes and pinned dependency versions. Add a dependency-only Gradle cache and bounded packaging-only retry (three total attempts, 60s then 120s backoff), using fresh attempt logs and stopping on compiler errors. Mocked regression tests run before building. No key or APK cache, no dependency substitution, no permanent signing or release changes. New APK and device acceptance remain pending.


## Android.2 owner test and Android.3 hover refinement
Owner reported Android.2 build #47842962730 looks good, except slightly lagging stylus hover. Preserve its input, modal, theme, wheel artwork and updater repairs. The fixed 80 ms polling interval is a plausible latency contributor, not a measured root cause. Retain 80 ms absent-pen cold-start fallback, request 16 ms repaint while real pen moves or wheel is open, 32 ms for stationary in-range pen, and clear motion state on HOVER_EXIT. No changes to Java event routing or pointer synthesis, focus rebind, wheel settings, media or rendering algorithms. Add compiled host Rust unit tests and source guards; retain prior regression gates. Separate test package `com.artcraft.filmcraft.candidate_v0210a3`, version `0.21.0-android.3-test`, code 2100003. Production and Android.2 artifacts unchanged. Actual latency, battery/thermal impact and feature parity require device retest; no release authorized.


## Android.3 device findings and Android.4
Owner reported panel/menu chrome too bright in Dark Mode, real stylus hover appearing only after first touch, and HTTP 403 checking updates. Preserve accepted Android.2 shortcuts, modal isolation and features. Android.4 changes only FilmCraft's dark-mode shared-runtime theme pins (light pins unchanged), adds coalesced real hover JNI repaint wake and bounded lifecycle rebinds, and avoids repeated JNI settings/epoch calls. The 80/32/16 ms fallback remains. The updater adds bounded fresh metadata caching/ETag, honors GitHub 403/429 cooldown and provides an official browser release-page fallback without weakening checksum, package or certificate checks. A 403 is not proof of rate limit; do not claim latest version without a successful API response. Candidate verifies but cannot install production updates and no longer requests package installation permission. Codegen-units 8 with existing opt-level, thin LTO and stripping is a measured size optimization experiment, not a promised reduction. Candidate package a4, version code 2100004. Preserve protected v0.20.1-android.8 and previous disposable builds. Device validation remains required.

### Golden Rules pre-test gate
Pinned shared policy validator `1a6946ecaf3c745cb35a20134ec8a827c0b71dd0`, exact Android.3 artifact #47848571886 / APK SHA-256 be910128367b835a5e37ee398bd7cd912d41a4af8038afb036e3325d771ded7a / 74,968,742 bytes, protected Android.8 60,693,493 bytes / SHA-256 e2c37be0e6c646f36fa10c557b49ef9480ed832b69902579c87e2cef51d40c43. Review Android-scoped changes and upstream compatibility diff (v0.20.1 to v0.21.0; 580 upstream commits, focused review rather than exhaustive upstream audit). Build with codegen units 8, strip and thin LTO; keep direct-load native library packaging and all required features. Verify the actual APK CRC, ABI, DEX methods, exported JNI symbol, modern test signature, approved branding and exact SHA. Report measured major ZIP entries and both comparisons. Assess all ten rules, keep device benchmarks explicitly pending; no comprehensive dependency CVE certification or permanent signing claimed. Treat >10% growth over production as material for this review. If size is not reduced vs Android.3 or material growth remains, the pinned validator blocks normal owner-ready handoff pending an explicit size exception or further safe reduction. Diagnostic evidence only on blocked gate; no owner-test APK upload. No production changes or release.


## Android.5 system Back task-background behavior
Owner requested Android Back gesture (left/right edge swipe) minimize FilmCraft. Android.4 run #47857131537 compiled and passed APK checks but blocked Golden Rules: 82,012,730 bytes (+9.396% vs Android.3, +35.126% vs production). Revert the unsuccessful codegen-units=8 experiment; retain upstream default, symbol stripping, thin LTO and direct-load ARM64 libraries. Add API 33+ OnBackInvokedCallback at default priority, lifecycle registration/unregistration, explicit manifest opt-in and legacy onBackPressed; both call moveTaskToBack(true) rather than finish/close. Preserve IME/system dialogs' normal priority, separate Back key from physical Escape and editor commands, no custom edge interception. Android may reclaim background processes under memory pressure; state retention is not guaranteed after process death. Add source and compiled manifest/DEX checks. New separate package a5, version code 2100005. Golden size and other gates remain fail closed; no implicit owner exception or release authorization. Actual swipe/resume and background resource behavior require tablet testing.


## Android.6 APK packaging optimisation
Android.5 passed native/Java compilation, Back checks, signature/branding and compiled APK checks, but its actual 74,998,082-byte APK exceeded Android.3 by 0.039% and the protected release by 23.569%. Its largest entry is the uncompressed 68,706,344-byte ARM64 ELF (91.6% of the APK). No further codegen or renderer changes: retain existing opt-level, strip symbols, thin LTO and default codegen, all codecs, shaders, features and assets. Use AGP 8.7.3 `jniLibs.useLegacyPackaging = true` on this disposable builder only. Android extracts the compressed library during install; this may increase installed storage and installation/startup cost versus direct loading. This is APK distribution size optimisation, not a claimed runtime speed or memory improvement. Gate verifies ZIP CRC, DEFLATE, matching native payload set and SHA-256 for each extracted ELF against actual cargo-ndk output, manifest extraction compatibility, JNI/DEX contracts, package/version and APK signing. Keep the existing size thresholds; no approval exception. Device test installation, startup, playback/export, Back/resume, hover, theme and updater; production remains unchanged. New isolated a6 package, code 2100006.


## Android.6 Gradle recovery
Run #47883331240 restored no Gradle cache (cache miss); native build reached Gradle configuration but three Maven Central HTTP 429 attempts failed. Keep Android.6 source/identity, compressed native packaging and all Golden Rules checks. Try Gradle --offline first; only cache-miss diagnostics permit network fallback. Keep three bounded online attempts with 60/120s delays on 429; final retry may use repo1.maven.org, the other canonical Maven Central HTTPS endpoint, without version substitutions or new third-party mirrors. Stop immediately for compile errors and non-cache offline failures. Save successful dependency/wrapper cache before later APK size/evidence gates, not only on full workflow success. Cache availability and actual remote access remain uncertain. Added mock tests for offline success/miss, bounded network retries, last-attempt endpoint selection, non-retry errors. No release authorization.
