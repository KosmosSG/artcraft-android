# ArtCraft release golden rules — mandatory before publication

Owner instruction adopted 7 December 2026. Applies to the ArtCraft Launcher, all current and future ArtCraft Android apps, upstream integrations, maintenance/hotfix releases, and publicly distributed previews. These gates add to—not replace—existing signing, versioning, feature preservation, release authorization and device-evidence requirements.

## Gate 1 — code review (before final optimization and signing)

Review the pinned official upstream diff and the actual Android integration changes relative to the last approved production baseline. Prioritize Android adapters, Java/JNI/Rust bridges, shared code, patches and dependency changes; do not rewrite upstream merely to tidy code.

- Check correctness, regressions, error handling, resource ownership, concurrency, memory usage, performance and compatibility.
- Review input, stylus/touch/trackpad/keyboard, SAF, fonts, updater and branding where affected. Review permissions, dependency/security risks and APK/update verification.
- Run relevant automated tests, lint/static analysis and compile checks; document coverage and any limitations.
- Record the reviewed source commit, upstream pin, baseline, review findings, fixes and test results. Resolve every release-blocking finding (including critical/high security, data-loss and major regression risks). Re-review any changed source before publication; do not claim independent human review if review was automated.
- No unresolved release-blocking finding, missing review or missing required check may pass.

## Gate 2 — APK size optimization (before permanent signing)

- Measure the unoptimized or comparable accepted candidate and the previous published APK in bytes; report the final APK bytes and percentage change. First releases may have no prior public APK; record that explicitly.
- Inspect major APK entries/native libraries and dependencies. Use app-appropriate safe size optimizations (ARM64-only when required, stripping debug symbols, appropriate Rust optimization/LTO, resource or dependency reduction only when demonstrably safe).
- Retain required fonts, codecs, artwork, document formats, native input and other approved features. Do not sacrifice runtime performance, stability, security or compatibility for an arbitrary size target. Compare optimized build performance where relevant.
- Require a measurable reduction against the comparable candidate, or document why further safe reduction is not possible. Explain growth against the previous published release (e.g. upstream features); obtain explicit owner approval for material growth or optimization exceptions. A first build still requires a size assessment.
- Rerun affected regression and build checks after optimization. Verify final APK size, exact payload provenance, package, monotonic versionCode, ABI, permissions, ZIP integrity and certificate. Record the exact signed APK SHA-256; do not substitute a different build.

## Release sequence

Pin upstream → preserve baseline → review code and fix findings → test source → optimize APK → regression checks → permanent signing and exact artifact verification → required device evidence and release authorization → publish unchanged verified assets.

No separate device-test APK is implied by this policy if the owner explicitly authorizes a release-only fix; that authorization never waives code review, optimization or automated gates, and does not itself satisfy any separate exact-device-test requirement. Do not misrepresent test status. Keep prior releases, app data and permanent signing identity protected.

## Required release evidence

Each app's publication workflow must check commit-bound review evidence and APK-bound optimization evidence before publishing. Record reviewer/method, reviewed commit and upstream pin, baseline, findings and resolution, tests, optimization methods, candidate/prior/final sizes, exceptions and approval where applicable, final artifact checksum and signing/verification outcomes. Fail closed if evidence is absent, stale or mismatched. The central suite audit checks the policy configuration; it is not a substitute for the individual publication workflow enforcing these gates. Existing workflows and independent private signers require adoption of these checks before their next publication. Existing public artifacts are not changed retroactively.
