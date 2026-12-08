# WordCraft v0.20.2 Android.5 preflight

The production comparison uses `wordcraft-v0.19.1-android.1` (`b194904612bc2c0ad5c06b7ba416287b45476759`). Official WordCraft source moved from `5d658dc033f3139926839bffd6ae0eef558c210c` to `683cf4f8c89b7cad951f6189aa57696f8acd20a4`. The Android builder is pinned at `ac54d62d9d2d6f663295a4afd8972a7a3e79f9af`.

## Dependency review

Codex inspected the compiler diagnostics, pinned validator sources and ZIP 9.1.0 reader API. ZIP entry-name decoding can fail. The port records incomplete validation and an unknown entry identity in that case. It supplies the central-directory mode and a length-bounded field reader to the extended timestamp parser. Explicit byte-slice types preserve the XML entity and whitespace checks. Integration assertions still require successful fixture-name decoding.

The generated Android launcher audit ran immediately before the cargo-ndk invocation. It checked that the resolved lock contained only serde_json 1.0.157, url 2.5.9 and zip 9.1.0 for those package names. The unfiltered cargo-audit report retained RUSTSEC-2026-0620 on curve25519-dalek 4.1.3. The crate is in the Android runtime tree. Its affected architecture is x86_64 and its affected backend uses AVX-512. Target cfg recorded aarch64 and Android. The build requires a fresh audit, a locked native compile and a byte comparison of the compiled workspace lock against the audited lock. The audit run stopped before native compilation at the host-regression gate. [Generated Android lock, target cfg, Cargo tree and audit JSON](https://github.com/KosmosSG/artcraft-android/actions/runs/48018230391/artifacts/16148077792)

## Linux workload

The paired benchmark compiled both revisions with Rust 1.95 and identical optimisation settings on one runner. It opened and saved the same 2,000-paragraph DOCX in six interleaved processes. All 2,000 paragraphs matched after the round trip. Medians exclude the first iteration in each process. All comparisons stayed within the predeclared 20% investigation threshold. [CSV measurements, workload and outputs](https://github.com/KosmosSG/artcraft-android/actions/runs/48018634385/artifacts/16149016990)

| Measurement | Production upstream | Patched candidate upstream |
| --- | ---: | ---: |
| Open | 7.400 ms | 7.718 ms |
| Save | 7.410 ms | 7.564 ms |
| Post-close RSS | 18,892 KiB | 19,516 KiB |
| Peak RSS | 19,400 KiB | 20,052 KiB |

These figures measure host codec behaviour. Tablet startup, editing latency, frame pacing, power, thermal load and device memory still require separate evidence.

## Size decision

On 8 December 2026 the owner confirmed that size reduction is a best-effort target with no fixed byte cap. Keep ARM64 packaging, stripping, thin LTO and one codegen unit. Record the actual candidate APK size against 175,927,982 bytes before optimisation, 150,510,614 bytes for Android.4 and 112,572,925 bytes for production. The production comparison showed 47,365,288 additional bytes of native executable code and 4,300,800 additional bytes of read-only data, alongside smaller symbol and string tables. The final APK measurement and all remaining release gates still apply. [APK and ELF comparison](https://github.com/KosmosSG/artcraft-android/actions/runs/47996983129)

## Android checks

Run 19 passed the stylus, gesture, shortcut, font, runtime-overlay and branding preflight steps. It prepared the hardened updater before auditing the generated Android workspace. Physical acceptance applies to the exact candidate APK. Prior Android.3 testing does not certify Android.5. [Android preflight](https://github.com/KosmosSG/artcraft-android/actions/runs/48018230391)
