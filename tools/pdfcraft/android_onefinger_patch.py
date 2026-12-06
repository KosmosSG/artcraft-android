"""Preserve PDFCraft's native one-finger Android touch lifecycle.

The upstream Android backend already forwards finger DOWN/MOVE/UP to egui.
Do not synthesize a second touch stream or delay DOWN: that breaks button
press/release handling in menus and document controls. Two-finger gestures
remain isolated in android_input_patch.py; hardware trackpad gestures remain
isolated in android_trackpad_patch.py.
"""
def patch(source: str) -> str:
    required = (
        "MotionAction::Down",
        "MotionAction::Up | MotionAction::Cancel",
        "self.pdfcraft_touch_first = None;",
        "fn pdfcraft_android_gesture",
    )
    missing = [item for item in required if item not in source]
    if missing:
        raise ValueError(f"PDFCraft native touch lifecycle changed; review required: {missing}")
    marker = "PDFCRAFT_ANDROID_NATIVE_SINGLE_TOUCH"
    if marker not in source:
        source = source.replace(
            "fn pdfcraft_android_gesture",
            "// " + marker + ": preserve native single-finger DOWN/MOVE/UP.\n"
            "fn pdfcraft_android_gesture",
            1,
        )
    return source
