# ArtCraft Core navigation v1 — CADCraft pilot

This is a source-level shared Java policy, embedded as a private nested class in the staged Android Activity by the pilot adapter. It requires neither a Launcher installation nor additional runtime dependencies. Android callbacks, physical key identification, ESC routing, system bar visibility, dialog priority and task movement remain in the tested app adapters.

Baseline: CADCraft Android.7 owner-tested overlay 586d391aa6e1fcffd3a357a92d8b96299fc6776f; pinned builder 52308fbcb26d8d8625f35fc1f048813f8e1e12a8; upstream 8c0f7658a3cadea9c9b303bd1cc80b5108328bc6. The policy preserves confirmed left/right start + commit without progress, cancellation, one-shot commit, and the existing 600 ms legacy physical-key guard. API 33 and older retain the previous fallback; they cannot verify the edge as Android 14+ can. Existing ESC-to-editor routing is retained rather than reimplemented.

Host test: javac -d /tmp/ac-nav ArtCraftNavigationPolicy.java NavigationPolicyTest.java; java -cp /tmp/ac-nav NavigationPolicyTest.

Physical HONOR testing still required: left and right system swipes, cancelled swipe, ESC in editor and Save As, physical Back, active modal, DWG/DXF open/save, stylus and menu scrolling. No production signing or publication. No changes to approved production identities or the active CADCraft integration branch.

Phase 0 is not yet fully closed: independent APK inspection across the suite, licensing/dependency inventory and final Golden Rules policy reconciliation remain pending. This bounded candidate is isolated from production; use the existing tested overlay and retain all critical build/package/security checks. Do not treat this pilot as proof of physical behavior or approval for suite-wide rollout.
