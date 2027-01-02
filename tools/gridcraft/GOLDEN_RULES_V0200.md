# GridCraft 0.20.0 Golden Rules — test only

Baseline: gridcraft-v0.20.0-android.1, 5592086c6904ee09c7d8fbc1d4d5490a2fa7725a, 64,195,069 bytes. No production signing, tag, publishing or merge. Candidate package com.artcraft.gridcraft.candidate; disposable key. Preserve official upstream and all approved Android features.

| Rule | Change or check | Outstanding evidence |
|---|---|---|
| Code review | Review wheel event filtering, timer and updater | Full upstream review, compile and lint |
| Performance | Preallocate wheel wedge vertices | Frame timing with large workbook |
| Memory | Avoid empty input scratch allocation; preserve drained buffer where possible | Peak RSS and repeated workbook open/close |
| GPU | Avoid redraws during static notification hold | GPU/frame profile, wheel visual parity |
| Input | Preserve event order, pending timers, suppression and input routes | Touch, trackpad, stylus hover/button, keyboard/IME |
| Battery/thermal | Schedule notification fade boundary instead of periodic hold wakeups | Idle/active power and temperature comparison |
| Security | Existing updater package, signer, digest and version guards retained; Java regression and APK checks in CI | Dependency/manifest audit and device update path |
| UI/UX | No artwork, sizing, colours or command changes | Owner visual acceptance in both themes |
| APK size | Strip native symbols and inventory largest compressed entries vs 64,195,069-byte release | Candidate result; investigate largest assets before any further stripping |
| Regression | Exact source pins, candidate source gates, Java syntax/updater tests, ARM64 APK verification | Compiled behavioral tests and owner device matrix |

Do not claim all rules passed without measured evidence. Test save/open/save-as, SAF cancellation/failure, D/C/S, Esc, Ctrl+Q/W/O/S/Z, fonts, updater, stylus wheel and gestures. Test formulas, large workbooks, import/export, undo/redo, themes and icons. No feature removal or production publication without separate approval.
