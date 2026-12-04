# PDFCraft v0.23.2 Android upstream integration review

Status: **SOURCE REVIEW ONLY — no APK build, signing, merge, or publication authorized.**

## Protected Android baseline

- Published Android release: `pdfcraft-v0.22.0-android.1`
- Immutable baseline commit: `0c6c55a14ed304c7465d953b5602539499c9b529`
- Reference-only PR base: `pdfcraft-v0.22.0-android.1-baseline`
- Existing production package: `com.artcraft.pdfcraft`
- Existing production signing identity, release tag, APK, stylus wheel, Pc branding, SAF/font integration, updater, OCR, trackpad, keyboard, lifecycle and Android regression suite must remain unchanged.

## Exact upstream input

- Repository: `storytold/pdfcraft`
- Stable release: `v0.23.2`
- Release commit: `1955e5635f37405e001a086eb00f06762d3296a7`
- Release: https://github.com/storytold/pdfcraft/releases/tag/v0.23.2
- Workspace version: `0.23.2`
- Upstream egui / egui-winit git revision: `f5025284445ea19c35f746d96fc0b75468b3f560`
- Upstream winit git revision: `0dfcec0eb62fda5904137a63a6dd0c3d83295f45`

The upstream v0.23.2 release includes full-screen editing, restoring the All tools panel, page-navigation improvements, Greek/Cyrillic Add Text, form-field save/focus fixes, OCR text selection and other editor fixes. Review the official release notes before device acceptance.

## Source compatibility findings

The existing v0.22.0 Android adapter cannot be reused unchanged:

1. `lib/build-common.sh` only routes the PDFCraft Android winit overlay for audited tags through `v0.22.0`; v0.23.2 is not enabled.
2. `tools/pdfcraft/winit_v015_compat.py` only accepts workspace versions through `0.22.0`.
3. The old overlay pins Storytold winit `a517b3846ee8457d84ee4975110bfda6797c44dc` and egui `725a39fca940f77149ffbb9c58eef405a16997bc`. Upstream v0.23.2 pins different revisions listed above.
4. The previous overlay injects IME reset methods and passive stylus hover using old Android winit source anchors. The new upstream winit already contains the IME reset methods, so the old patcher would reject or conflict; the stylus-hover and Android input paths need a fresh source-level review.
5. `tools/test_pdfcraft_adapter.py` and its version allowlists currently explicitly test v0.22.0, not v0.23.2.
6. Upstream v0.22.0 → v0.23.2 spans 1,383 commits and 300 changed files in GitHub's compare response. This is not a safe blind version bump.

## Required next gates

- Rebase candidate work directly on this published Android baseline, not current `main`.
- Review upstream Android winit input, stylus hover, IME, egui/winit pins and the changed PDFCraft app lifecycle/startup code.
- Port only reviewed Android overlays; preserve the existing Android-specific app behavior and approved Pc icon.
- Update the fail-closed source audit and adapter tests for exact v0.23.2 pins.
- Run source-only preflight and regression tests before attempting an ARM64 build.
- If source preflight passes, build a side-by-side disposable package only (never `com.artcraft.pdfcraft`), with a fresh temporary signing key.
- Verify APK package, version, ARM64-only ABI, launcher/menu branding, SHA-256 and disposable signer; upload a 30-day test artifact.
- Owner must test on the HONOR MagicPad 4 before any production promotion.

## Explicit stop conditions

No production keystore, permanent signing, release workflow, protected tag, public GitHub Release, package identity, or published APK may be changed by this candidate. No claim of device validation is made until the owner tests the APK.

Known version-code planning: `16783106` is the next semver-derived code for upstream `0.23.2`; confirm it against the Android generator and the protected release metadata before any APK build.
