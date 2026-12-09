# ArtCraft Android 2.0 — Master tracking and Phase 0 audit

Audit snapshot: 2026-12-09. Scope: 13 official release-centre editors plus Launcher; other official upstream and community catalog targets require separate eligibility/baseline review. Target ARM64, HONOR MagicOS tablet with physical keyboard, stylus, mouse and trackpad. GitHub Issues creation returned HTTP 410 (disabled); this versioned document is the temporary master tracker, not a substitute for linked issues if Issues is enabled. No source edits or production changes authorized by this document.

## Production metadata and upstream pins

Published stable APK assets identified from the release listing; not independent APK inspection. Release target SHA is a source/provenance starting point, not proof of identical generated source or on-device behavior.

| App | Android stable tag | Release target SHA | Official latest upstream |
|---|---|---|---|
| CADCraft | cadcraft-v0.21.0-android.7 | d4ef471f7729482ddb7bea369bcf895b1c062db5 | v0.21.0 |
| PhotoCraft | photocraft-v0.24.4-android.1 | 7b0c82e9a554ffb0c2befb2cbb308a317292adad | v0.24.4 |
| WordCraft | wordcraft-v0.20.2-android.9 | f460d885af36507dbe5185dc678f3c47b70734b7 | v0.21.0 |
| FilmCraft | filmcraft-v0.21.1-android.9 | 7ef56062cb5c1e0978bc19c26abf48d5da0da8a1 | v0.21.1 |
| VectorCraft | vectorcraft-v0.24.1-android.16 | 615b313563043cacf0f3118e3d0b8c56d5c427b8 | v0.25.3 |
| GridCraft | gridcraft-v0.20.0-android.10 | 5fdafbc44cbe202723ed5572c61e1d35fa1efba8 | v0.20.0 |
| DeckCraft | deckcraft-v0.20.0-android.4 | 2aa41dc54bb836add1b1da9b3b24eb56341c699b | v0.20.0 |
| DesignCraft | designcraft-v0.22.0-android.6 | 1e80d8fb521fd9b16c0b4a581bcc4d5818860292 | v0.22.0 |
| PDFCraft | pdfcraft-v0.23.2-android.4 | 6e6a815212c14dd429b9f88e7f0f1dfd78513abd | v0.23.2 |
| EffectCraft | effectcraft-v0.26.0-android.6 | df37bde971db342cb5e4a7844a216b137f9bda63 | v0.26.0 |
| LightCraft | lightcraft-v0.22.0-android.3 | 47bce1b0bc260b1aebcde6d635d6e74109e8d024 | v0.22.0 |
| SoundCraft | no stable asset identified | pending | v0.21.0 |
| FigCraft | no stable asset identified | pending | v0.20.0 |
| Launcher | artcraft-launcher-v0.1.0-android.15 | 77caf549b80b215bcee3525fac8d00e7cef6ff5b | independent |

Other official upstream targets: MaterialCraft v0.5.0, TextureCraft v0.7.2, AniCraft v0.3.0; no production APK baseline identified. Do not promote them or third-party/community apps without explicit eligibility, licensing and identity review.

## Pilot evidence (release metadata; actual APK signatures not independently rechecked)

| App | APK bytes | API asset SHA-256 | Evidence |
|---|---:|---|---|
| CADCraft | 64311469 | bdaed5f41f62aaedd1a9be2c865780904348d9ea4802195192ac3ffa5f14fd2b | owner-tested candidate run 48239138007; production package com.artcraft.cadcraft, versionCode 16782599 |
| WordCraft | 150567421 | 9d43b2111740546f43810247cbf6652aed04730b24e7dab430683b30300611d1 | Android.8 owner-tested; Android.9 D/S hints direct release, no new device test; inherited ZIP host-validator warning |
| PhotoCraft | 86614378 | 46554aa08cd4c0b3b3e885638b17c0e8551d115dd8f87abea3df27c0d9411dd0 | owner-tested Android.1 Build 2; versionCode 16790019; permanent V2 signer; reported appearance/browser/Adjust regressions in Android.2 fix |
| FilmCraft | 37374965 | f51c6bcdd4db8773da8637037b086142b99e5c98d6a51cec23076ea69210a864 | owner-tested run 48253086701; com.artcraft.filmcraft, versionCode 2101009; production signed payload equivalence reported |
| Launcher | 62392 | c02ea803ebaaa27435df4b6a651887815b90241e8ee171b841e393a4bda41f8f | release metadata size; versionCode 15; owner-tested candidate; independent production-byte audit pending |

### CADCraft source-level findings

Production workflow `.github/workflows/cadcraft-v0210-android7-permanent-publish.yml` at the release target explicitly identifies tested overlay parent 586d391aa6e1fcffd3a357a92d8b96299fc6776f, builder MostafaXS1/artcraft-android at 52308fbcb26d8d8625f35fc1f048813f8e1e12a8 and Storytold CADCraft v0.21.0 at 8c0f7658a3cadea9c9b303bd1cc80b5108328bc6. SDK 35, build-tools 35.0.0, NDK 27.2.12479018, JDK 21. Reconstruct all three pins in an isolated staging tree; do not replace them with main.
- Actual Android.7 navigation change is in tools/cadcraft_android5_dwg.py at tested overlay commit: show navigation bars, retain edge-to-edge canvas, remove Rust re-hide flag, record LEFT/RIGHT onBackStarted, accept committed swipe without progress, clear cancellation and commit state, prevent physical keyboard Back from minimizing. Preserve API-specific fallback and modal behavior; audit before extracting.
- tools/cadcraft_android4_files.py applies native format selection, file association and Escape isolation; tools/cadcraft_android_patch.py supplies native Cc menu, pen/JNI, updater. tools/cadcraft_android5_dwg.py supplies DWG worker, validated output and premium Save As; do not replace with generic picker.
- Production workflow verifies aapt package/version, ARM64 JNI, ZIP integrity, signatures v2/v3, original certificate against configured expected digest, and payload continuity. Do not access signing secrets or invoke publication.
- FilmCraft reference tools/filmcraft/test_v0210_back_gesture.py explicitly tests genuine system edge start/commit without progress and rejection of unconfirmed or cancelled gesture. Extract shared semantics only after checking app-specific modal and native key routing.
- WordCraft release tree contains wordcraft/android/patch_craft_runtime_v0201.py, patch_unsaved_dcs.py, dcs_tests.rs and keyboard/runtime tests. PhotoCraft release tree contains adapters/photocraft/src/hardware_keys.rs, canvas_gesture.rs, trackpad_wheel.rs, ui_touch_scroll.rs and app Java Activity; inspect actual staged overlay and pending fixes before reuse.

### Signing audit boundary

Launcher Android.15 verified-publisher-baselines.json records PhotoCraft V2 pin and immutable older baseline pairs; release notes report 11 verified official catalog apps, SoundCraft/FigCraft restricted. Earlier suite.json pin for PhotoCraft differs from the V2 pin; never copy the old pin over the corrected one or infer missing certs. Need independent verification of current APK bytes, aapt/apksigner, package/version, manifest, approved artwork and exact source evidence for every app. The earlier release-gate registry contains null and stale entries; it is not sufficient as proof. No private keys or credential material stored in this tracker.

## Architecture and preservation

Main is a builder with shared templates/android (SAF, IME, fonts, GPU fallback, themes, touch gestures), lib/ generators, app adapters and vendor patches. Extend existing shared implementation using versioned dependency-free policy modules where possible and per-app adapters for Java/JNI/Rust/egui. No compulsory Launcher runtime or package changes. Keep feature flags default-preserving. First proposed extraction: confirmed edge gesture state and physical key isolation; keep actual system callbacks and task lifecycle in app Activity. Then SAF/dialogs with per-app formats and persistent URI permissions. Pilot CADCraft first, then WordCraft and PhotoCraft; FilmCraft as behavioral reference. No source migration until mandatory source and baseline audit is complete.

Preserve approved branding, icons, themes (PhotoCraft 14 where applicable), menu touch, all formats/layers, native picker and associations, editable filename and extension, D/C/S and N/C/Y labels, desktop keys, wheel/hover/button, pointer, update integrity, PhotoCraft compass/rotation and CADCraft DWG/DXF. Left and right confirmed system swipes minimize; physical ESC contextual only, never minimize. Modal input must not leak. No production signing or publication without explicit owner authorization.

## Concurrent work and CI

Audit snapshot: PhotoCraft Android.2 Build 2 run 48332995583 in progress; VectorCraft isolated Build 30 run 48292758695 succeeded; WordCraft Android.9 and Launcher Android.15 published. Do not change their branches/PRs. Open PRs include #210/#209/#207 GridCraft, #206 EffectCraft, #205 CADCraft, #204 WordCraft, #202 FilmCraft, #201 PhotoCraft, #200 policy, #199 Launcher, #185 VectorCraft. Refresh before starting each pilot. Generic build.yml runs on broad pushes; use [skip ci] for documentation-only tracking changes; use explicit branch-scoped candidate workflows for actual builds.

## Feature matrix

| ID | Enhancement | Phase | Status |
|---|---|---:|---|
| AC-01 | Shared ArtCraft Core | 1 | Architecture Review (audit incomplete) |
| AC-02 | Customisable keyboard shortcut manager | 2 | Pending |
| AC-03 | Stylus Wheel 2.0 | 2 | Pending |
| AC-04 | Professional mouse and trackpad support | 2 | Pending |
| AC-05 | Adaptive desktop workspace | 2 | Pending |
| AC-06 | ArtCraft Connect | 3 | Pending |
| AC-07 | Universal recent files | 3 | Pending |
| AC-08 | Central project manager | 3 | Pending |
| AC-09 | Background export manager | 4 | Pending |
| AC-10 | Adaptive GPU and memory optimisation | 4 | Pending |
| AC-11 | External monitor support | 4 | Pending |
| AC-12 | Native cross-app drag and drop | 4 | Pending |
| AC-13 | Workspace backup and restoration | 5 | Pending |
| AC-14 | Shared font and asset library | 3 | Pending |
| AC-15 | Universal settings | 3 | Pending |

## Phase 0 exit checklist

- [x] Initial stable release and official upstream inventory (metadata).
- [x] Main architecture and active PR/run snapshot.
- [x] Master feature branch.
- [x] Repository tracking fallback; GitHub Issues disabled.
- [x] Canonical Golden Rules retrieved; owner-approved review-only PR #200 conflicts with stricter main policy. Do not weaken existing CI silently. Review all ten, best-effort review/size, record advisory failures; critical compile/security/data-integrity/signing failures never waived.
- [x] Identify CADCraft tested overlay, builder/upstream pins and specific navigation change.
- [ ] Independently verify current release APK certificates, version codes, manifest/permissions, assets, hashes and package identities across suite.
- [ ] Full per-app source/staged overlays, licensing/dependency, feature/capability and regression audit.
- [ ] Reconstruct CADCraft source and validate exact navigation/modal/ESC and SAF behavior, existing regression tests.
- [ ] Resolve policy discrepancy for new candidate CI.
- [ ] Separate module branch and reviewable PR, host tests and isolated ARM64 candidate build; no production workflow.

No physical device test, compilation or APK creation performed for 2.0. No production modifications.
