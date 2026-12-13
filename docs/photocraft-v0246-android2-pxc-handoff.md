# PhotoCraft Android.2 PXC AI Studio — candidate handoff

Baseline: published tag photocraft-v0.24.6-android.1, commit 55bacaea6f2d8bd05669319f3f7c872c4321a869.
Upstream PhotoCraft: 3d66f4ef4448acd3ff969884df052d4b8cacf2f7.
Candidate only: com.artcraft.photocraft.candidate_v0246a2. Never dispatch the production workflow or publish a release.

The first commit introduces an unmounted standard ComfyUI workflow graph builder (pxc_graph.rs), with source-level unit tests not yet executed. No feature is currently claimed functional.

## Remaining implementation gates
- Read the repository conventions and suite parity documents. Reconstruct the entire published Android.1 overlay using the exact production workflow reconstruction steps, NOT the raw tag adapter alone. Apply the new source after reconstruction and before compilation. Preserve keyboard/ESC, both edge swipes, Save As filename preview, themes, stylus, compass, file associations, updater and existing AI tools.
- Reference https://github.com/phil-haderer/pxc/blob/main/pccomfy/comfy.py and workflows; MIT OR Apache-2.0 source; respect third-party attribution and individual model terms. Do not ship model weights. No Python runtime in APK.
- Wire graph builder into native egui AI Studio. Use existing private IP endpoint validation; explicit per-job consent for image/mask/prompt transfer, bounded HTTP request/response, deadlines, no redirects, validated multipart names, POST /upload/image, POST /prompt, GET /history/{id}, GET /view with encoded query parameters, specific job cancellation only. No shared-server global interrupt. Do not silently retry job submission. Keep network and PNG decoding off UI thread.
- Query server object_info for actual installed checkpoints and compatible nodes; reject unsupported graphs. No model compatibility claims based only on filename. Restrict input and decoded output pixels/bytes, check dimensions before decode, validate PNG full decode; treat remote results as untrusted. Check actual model output scale before upscaling.
- Fill/remove: export exact selection mask, white=replace; ensure outside mask stays unchanged and composite non-destructively. Expand: preserve original pixels and origin via verified canvas resize and layer offset transaction; refuse unsupported geometry. Upscale and text-to-image: explicit new document or geometry-aware undoable transaction; do not crop results. Validate current document identity/revision before applying; cancel/discard when context changes. Preserve originals, use new layers, integrate Undo/Redo and cache refresh.
- Build from reconstructed source with isolated candidate package and disposable test signing key only. Adapt prior test workflow using published 0.24.6 reconstruction; do not execute production signing input or publication steps. Inspect all auto-publish triggers first. Upload candidate only to Actions artifacts. Verify ABI, manifest identity, disposable certificate and checksum.
- Run graph tests, mock ComfyUI transport and failure cases, stale revision and mask/geometry tests, and full ARM64 compile. Golden Rules: best-effort code review and size; other rules log-only. Record limitations and distinguish source/artifact/device verification. No permanent signing or production publication.

Status: implementation foundation only; transport/UI/editor integration and APK pending.


## Build 2: local Vulkan server pilot

Text to Image supports the native stable-diffusion.cpp asynchronous API. GPU is selected on Linux Lab using --backend Vulkan0; the APK probes API/model availability, not the physical device. Auto tries sd-server only before submission, then ComfyUI if unavailable. Never retry an accepted job on another engine. Other tools remain on ComfyUI (explicit Vulkan selection reports unsupported). Shared checkpoint is server-configured, no duplicate downloads. Start after stopping idle ComfyUI if memory is limited:

```bash
cd ~/stable-diffusion.cpp
./build/bin/sd-server -m ~/ComfyUI/models/checkpoints/v1-5-pruned-emaonly.safetensors --backend Vulkan0 --listen-ip 127.0.0.1 --listen-port 7860
```

Check exact installed server options with --help. Loopback only for sd-server; no API key support in this pilot. No GPU model bundled. Progress reflects native job stage/count, not estimated overall percent. Per-job consent, result dimensions, PNG decode, cancellation scoped to own job and original document protection retained. Settings persist through egui storage if enabled by host. No production signing/publication. Runtime verification still required.
