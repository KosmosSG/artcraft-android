# PDFCraft v0.23.2 Android integration candidate

Status: **GUARDED CANDIDATE — source preflight and ARM64 build pending. No production release actions.**

## Protected Android baseline

- Published Android release: `pdfcraft-v0.22.0-android.1`
- Immutable baseline commit: `0c6c55a14ed304c7465d953b5602539499c9b529`
- Reference-only PR base: `pdfcraft-v0.22.0-android.1-baseline`
- Production package: `com.artcraft.pdfcraft`
- Preserve the protected Android source, package identity, production signing identity, stylus wheel, Pc branding, trackpad/stylus handling, lifecycle and relaunch fixes, SAF/font integration, updater, OCR bridge, keyboard shortcuts and regression suite.

## Exact upstream source

- Repository: `storytold/pdfcraft`
- Stable release: `v0.23.2`
- Commit: `1955e5635f37405e001a086eb00f06762d3296a7`
- egui / egui-winit: `f5025284445ea19c35f746d96fc0b75468b3f560`
- winit: `0dfcec0eb62fda5904137a63a6dd0c3d83295f45`
- Upstream release: https://github.com/storytold/pdfcraft/releases/tag/v0.23.2

The upstream v0.23.2 release includes full-screen editing, reopening the All tools panel, page navigation improvements, Greek/Cyrillic Add Text, form-field save/focus fixes and OCR text selection.

## Compatibility review

The v0.22.0 → v0.23.2 upstream delta spans 1,383 commits and 300 changed files. It is not a blind version bump.

The pinned winit crate remains 0.30.13. The upstream winit Android platform module is unchanged across the old and new pinned revisions; the new source now includes IME reset APIs. The candidate overlay therefore pins the exact v0.23.2 winit and egui revisions while retaining the separately reviewed Android mouse/scroll/hover backend. Compilation and the full regression suite must still prove compatibility.

The build-common PDFCraft gates, winit adapter version/pin allowlist, stable-upstream audit baseline and adapter tests have been extended for v0.23.2. All source anchors remain fail-closed; a changed anchor must stop the build for review.

## Disposable candidate identity

- Android version name: `0.23.2-android.1`
- Planned version code: `16783106` (semver-derived; workflow verifies the manifest value)
- Test package: `com.artcraft.pdfcraft.v0232test1` (side-by-side; not an update)
- Output: `output/pdfcraft-0.23.2.apk`
- ARM64 only, runner-generated disposable signing key, 30-day Actions artifact.

## Validation gates

1. Prove candidate ancestry from the exact protected Android release commit and enforce a reviewed changed-file allowlist.
2. Verify official upstream tag and source commit.
3. Run the full Android adapter, Pc branding, keyboard, stylus, trackpad, SAF/font, updater, lifecycle and regression checks.
4. Test keyboard modifiers against upstream egui 0.37 and run upstream PDF object tests.
5. Build the isolated ARM64 APK only if all source and regression gates pass.
6. Verify package, version, version code, ABI, icon, signer and SHA-256.
7. Owner tests the APK on the HONOR MagicPad 4 before any production promotion.

## Explicit stop conditions

No production keystore, permanent signing, protected release tag, public GitHub Release, production package identity, published APK or production workflow may be changed by this candidate. No device validation is claimed until the owner tests the artifact.