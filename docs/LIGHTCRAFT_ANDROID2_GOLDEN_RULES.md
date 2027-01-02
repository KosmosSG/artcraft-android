# LightCraft Android.2 — updater correction and Golden Rules audit
Protected release: lightcraft-v0.22.0-android.1, SHA-256 dd59fc22b79440348c46dd7abd91a4ff8b581ea4b32043807c24f6c31968a945, 68,762,110 bytes, versionCode 16782848. Source base 500d43de2a5a3946901e92c0f4f494ecdcb9ef70. User reported same-version false update and requested PhotoCraft updater behavior and ten optimizations.

1. Code review: remove synthetic release versionCode arithmetic; exact four-component comparison, fail-closed regression harness.
2. Performance: nonblocking manual check, single in-flight request; retain release optimization; benchmark on tablet pending.
3. Memory: retain bounded feed and streaming download; actual memory profile pending.
4. GPU: preserve Vulkan-first and GL fallback, existing adapter telemetry; device profiling pending.
5. Input: manual check no modal on up-to-date, retain stylus/SAF/IME; device testing pending.
6. Battery/thermal: coalesce update requests, startup opt-in, bounded timeout; device measurements pending.
7. Security: exact app/tag URL, SHA-256 download, package, version name, strictly higher actual Android code and original signer check; no silent install.
8. UI/UX: PhotoCraft-style Android toast, manual nonmodal check, newer-only confirmation, retain startup/channel preferences and existing About update controls.
9. APK size: preserve compressed ARM64 JNI and thin LTO/strip, report actual bytes; compare against production.
10. Regression: host JVM tests, source anchor checks, ARM64 compile, temporary signature, package/code/ABI/hash; physical tests pending.

Candidate package com.artcraft.lightcraft.candidate_v0220a2; versionCode 16782849; no production secrets, no publication. Existing preference values remain unchanged; stable+preview default only on fresh install. Do not claim device performance gains or complete parity without evidence.
