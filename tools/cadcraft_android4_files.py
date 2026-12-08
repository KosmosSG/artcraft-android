"""CADCraft Android.4: CAD Save As, file associations and Escape isolation."""
import argparse
from pathlib import Path

def replace(s, old, new, count=1):
    if s.count(old) != count:
        raise SystemExit(f"CADCraft Android.4 anchor changed: {old[:120]!r}: {s.count(old)}")
    return s.replace(old, new)

def patch(reference):
    java = reference / "templates/android/SafActivity.java"
    s = java.read_text()
    # NativeActivity's queue delivers physical Escape to winit. If Android
    # nevertheless sends a fallback key to the Activity, do not let it become Back.
    anchor = '        if (cadStylusIntercept(event, "Activity.dispatchKeyEvent")) return true;'
    s = replace(s, anchor, anchor + """
        if (event.getKeyCode() == KeyEvent.KEYCODE_ESCAPE) return true;""")
    for route in ("onKeyDown", "onKeyUp"):
        anchor = f'        if (cadStylusIntercept(event, "Activity.{route}")) return true;'
        s = replace(s, anchor, anchor + """
        if (keyCode == KeyEvent.KEYCODE_ESCAPE) return true;""")
    # Native Save As uses existing async SAF callback; selected extension controls
    # the CAD engine's actual serializer and the provider's requested MIME.
    anchor = """    public void safRequestSave(long id, String suggestedName) {
        runOnUiThread(() -> {
            try {
                String name = safeName(suggestedName == null ? "untitled" : suggestedName);"""
    s = replace(s, anchor, """    // CADCRAFT_FORMAT_SELECTOR: only DWG/DXF drawing saves, not PDF exports.
    public void safRequestSave(long id, String suggestedName) {
        runOnUiThread(() -> {
            String name = safeName(suggestedName == null ? "untitled" : suggestedName);
            String lower = name.toLowerCase(java.util.Locale.ROOT);
            if (!lower.endsWith(".dwg") && !lower.endsWith(".dxf")) {
                cadStartSave(id, name);
                return;
            }
            try {
                String stem = name.substring(0, name.length() - 4);
                int[] selection = { lower.endsWith(".dwg") ? 0 : 1 };
                new android.app.AlertDialog.Builder(this)
                    .setTitle("Save As")
                    .setSingleChoiceItems(new String[] {
                        "AutoCAD Drawing (*.dwg)", "Drawing Exchange Format (*.dxf)"
                    }, selection[0], (dialog, which) -> selection[0] = which)
                    .setNegativeButton("Cancel", (dialog, which) -> enqueueCancel(id, "save"))
                    .setPositiveButton("Continue", (dialog, which) ->
                        cadStartSave(id, stem + (selection[0] == 0 ? ".dwg" : ".dxf")))
                    .setOnCancelListener(dialog -> enqueueCancel(id, "save"))
                    .show();
            } catch (Exception error) {
                enqueueError(id, "save", error.toString());
            }
        });
    }

    private void cadStartSave(long id, String name) {
        runOnUiThread(() -> {
            try {""")
    # Refuse contradictory filenames rather than create the wrong format or an
    # extension/serializer mismatch. The provider may already have created a blank
    # destination; never delete it automatically.
    anchor = "                name = keepSuggestedExtension(name, suggestedNames.get(id));"
    s = replace(s, anchor, anchor + """
                String expected = suggestedNames.get(id);
                if (expected != null) {
                    String format = expected.toLowerCase(java.util.Locale.ROOT);
                    if (format.endsWith(".dwg") || format.endsWith(".dxf")) {
                        String ext = format.substring(format.length() - 4);
                        if (!name.toLowerCase(java.util.Locale.ROOT).endsWith(ext)) {
                            enqueueError(id, kind, "Filename must end with " + ext
                                + "; use Save As again with the selected format.");
                            return;
                        }
                    }
                }""")
    anchor = '        if (lower.endsWith(".png")) return "image/png";'
    s = replace(s, anchor, '''        if (lower.endsWith(".dwg")) return "image/vnd.dwg";
        if (lower.endsWith(".dxf")) return "image/vnd.dxf";
''' + anchor)
    # Intent-only check: MIME aliases are supplied by other applications and
    # can be wrong. Do not import unrelated files or arbitrary network URIs.
    anchor = """                    File stage = newStageFile(displayName(uri), uri);
                    copyUriToFile(uri, stage);
                    rememberUri(stage, uri);
                    intentPaths.offer(stage.getAbsolutePath());"""
    if s.count(anchor) != 2:
        raise SystemExit("CADCraft incoming staging anchor changed")
    s = s.replace(anchor, """                    String scheme = uri.getScheme();
                    if (!"content".equals(scheme) && !"file".equals(scheme)) continue;
                    String name = displayName(uri);
                    String lower = name.toLowerCase(java.util.Locale.ROOT);
                    if (!lower.endsWith(".dwg") && !lower.endsWith(".dxf")
                            && !lower.endsWith(".dwt")) continue;
                    File stage = newStageFile(name, uri);
                    copyUriToFile(uri, stage);
                    rememberUri(stage, uri);
                    intentPaths.offer(stage.getAbsolutePath());""", 1)
    java.write_text(s)

    associations = reference / "lib/file_associations.py"
    s = associations.read_text()
    # No global application/octet-stream or */* filter: other file types
    # must not be claimed. Generic opaque URIs cannot be matched by suffix.
    s = replace(s, '    "dxf": ("image/vnd.dxf",),', '''    "dwg": ("image/vnd.dwg", "image/x-dwg", "application/acad", "application/x-acad",
            "application/dwg", "application/x-dwg", "application/autocad_dwg", "drawing/dwg"),
    "dwt": ("application/x-dwt",),
    "dxf": ("image/vnd.dxf", "image/x-dxf", "application/dxf", "application/x-dxf"),''')
    s = replace(s, '    "cadcraft": ["dwg", "dwt", "dxf"],',
                '    "cadcraft": ["dwg", "dwt", "dxf", "DWG", "DWT", "DXF"],')
    compile(s, str(associations), "exec")
    associations.write_text(s)

    native = reference / "vendor/android-activity/src/native_activity/mod.rs"
    s = native.read_text()
    anchor = "            if let Some(ndk_event) = queue.pre_dispatch(ndk_event) {"
    s = replace(s, anchor, anchor + """
                // CADCRAFT_ESCAPE_HANDLED: still deliver to CAD/winit, but prevent
                // Android's unhandled-key fallback from synthesizing system Back.
                let cad_escape = match &ndk_event {
                    ndk::event::InputEvent::KeyEvent(key) => unsafe {
                        ndk_sys::AKeyEvent_getKeyCode(key.ptr().as_ptr()) == 111
                    },
                    _ => false,
                };""")
    s = replace(s, "queue.finish_event(ndk_event, handled == InputStatus::Handled);",
                "queue.finish_event(ndk_event, cad_escape || handled == InputStatus::Handled);")
    native.write_text(s)
    print("CADCraft Android.4: format selector, SAF MIME, CAD VIEW and Escape isolation staged")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--reference", type=Path, required=True)
    patch(p.parse_args().reference)
