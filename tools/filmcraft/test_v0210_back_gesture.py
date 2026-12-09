#!/usr/bin/env python3
"""Check real generated Back callback strings and the pinned manifest generator patch."""
import ast
import importlib.util
from pathlib import Path
here = Path(__file__).resolve().parent
source = (here/"runtime_patch_v0210.py").read_text()
tree = ast.parse(source)
patches = {}
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "require_once" and len(node.args) == 4:
        try:
            patches[ast.literal_eval(node.args[3])] = ast.literal_eval(node.args[2])
        except (TypeError, ValueError):
            continue
methods = patches["Background task Back callbacks"]
assert methods.count("moveTaskToBack(true);") == 1
assert "finish();" not in methods and "killProcess" not in methods
assert "PRIORITY_DEFAULT" in methods
assert "OnBackAnimationCallback" in methods and "SDK_INT >= 34" in methods
assert "if (!confirmedSwipe)" in methods and "fcCancelEditorFromBack();" in methods
assert methods.index("if (!confirmedSwipe)") < methods.index("moveTaskToBack(true);")
assert "boolean confirmed = gesture.commit();" in methods
assert "gesture.start(edge == android.window.BackEvent.EDGE_LEFT" in methods
assert "|| edge == android.window.BackEvent.EDGE_RIGHT" in methods
assert "onBackCancelled() { gesture.cancel(); }" in methods
assert "getProgress()" not in methods
assert "setSystemGestureExclusionRects" not in methods
assert "fcInstallEdgeHandles" not in source
assert "controller.show(WindowInsets.Type.navigationBars())" in patches["Keep Java system navigation gestures available"]
assert "controller.hide(WindowInsets.Type.statusBars())" in patches["Keep Java system navigation gestures available"]
assert "0x0000_0002" not in patches["Keep Rust fullscreen refresh from hiding navigation"]
assert 'java = java.replace(legacy_hide, "", 1)' in source
# Execute the actual Java confirmation state machine; no Android framework required.
import subprocess
import tempfile
classifier = methods[methods.index("    static final class FcEdgeConfirmation {"):methods.index("    private static final class FcBackApi34 {")]
fixture_java = "public class FcGestureTest {\n" + classifier + """
    static void check(boolean value) { if (!value) throw new AssertionError(); }
    public static void main(String[] args) {
        FcEdgeConfirmation g = new FcEdgeConfirmation();
        check(!g.commit());  // ambiguous keyboard callback, no edge start
        g.start(true); check(g.commit());  // committed edge, no progress
        check(!g.commit());  // no stale authorization
        g.start(false); check(!g.commit());  // unsupported edge
        g.start(true); g.cancel(); check(!g.commit());
        g.start(true); check(g.commit());  // next gesture still works
        g.start(true); g.start(false); check(!g.commit());
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    source_java = Path(tmp) / "FcGestureTest.java"
    source_java.write_text(fixture_java)
    subprocess.run(["javac", str(source_java)], check=True)
    subprocess.run(["java", "-cp", tmp, "FcGestureTest"], check=True)
print("PASS: actual Java edge start/commit without progress, cancelled and unconfirmed callback rejection")
assert "activity.fcCommitNavigation(false)" in methods
assert "fcCommitNavigation(false);" in methods
assert "@Override public void onBackPressed()" in methods
assert "SDK_INT >= 33" in patches["Register modern Android Back"]
assert "SDK_INT >= 33" in patches["Unregister modern Android Back"]
assert "FcBackApi33.unregister" in patches["Unregister modern Android Back"]
route = patches["Keep system Back separate from editor shortcuts"]
for marker in ("KEYCODE_BACK", "KEYCODE_ESCAPE", "getScanCode() == 1", "!device.isVirtual()",
               "KEYBOARD_TYPE_ALPHABETIC", "device.isExternal()", "fcEscapePending.set(true)",
               "fcDialogAction.compareAndSet(0, 2)", "fcWheelWakeNative()", "getAndSet(false)",
               "onKeyDown", "onKeyUp", "if (fcConsumeEditorEscape(event)) return true;"):
    assert marker in route, marker
assert route.count("if (fcConsumeEditorEscape(event)) return true;") == 3
assert route.index("if (fcConsumeEditorEscape(event)) return true;", route.index("dispatchKeyEvent")) < route.index("if (event != null && event.getKeyCode() == android.view.KeyEvent.KEYCODE_BACK)")
assert "new android.view.KeyEvent" not in route
assert "take_editor_escape()" in patches["Direct editor Escape event"]
assert "for pressed in [true, false]" in patches["Direct editor Escape event"]
assert "moveTaskToBack" not in route
assert "fcDialogActive" in patches["FilmCraft modal dispatch"]
assert "super.onKeyDown(event.getKeyCode(), event)" in patches["Escape release Android IME focus"]
assert "super.onKeyUp(event.getKeyCode(), event)" in patches["Escape release Android IME focus"]
assert "super.dispatchKeyEvent(event)" not in route
assert "fcCancelEditorFromBack();" in route
assert "KEYCODE_ESCAPE" in patches["Escape release Android IME focus"]
assert "fcDialogActive" in patches["FilmCraft modal dispatch"]
variant = (here/"stage_upstream_v0210_variant.py").read_text()
ast.parse(variant)
spec = importlib.util.spec_from_file_location("variant", here/"stage_upstream_v0210_variant.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
fixture = 'def generate(app, version):\n    code = version_code(version)\n    app_attrs = []\n    lines = []\n    lines.append(f\'    <application {" ".join(app_attrs)}>\')\n'
fixture += 'def gradle():\n    return """\n            useLegacyPackaging = false\n"""\n'
fixture += 'def settings():\n    return """\n        mavenCentral()\n        mavenCentral()\n"""\n'
updated = module.patch_text(fixture)
assert updated.count("https://repo1.maven.org/maven2/") == 2
assert updated.count("https://repo.maven.apache.org/maven2/") == 2
assert updated.count("useLegacyPackaging = true") == 1
assert "useLegacyPackaging = false" not in updated
try:
    module.patch_text(fixture.replace("useLegacyPackaging = false", "useLegacyPackaging = true"))
except ValueError:
    pass
else:
    raise AssertionError("Unexpected native packaging anchor must fail closed")
assert updated.count('android:enableOnBackInvokedCallback="true"') == 1
compile(updated, "fixture", "exec")
print("PASS: system Back backgrounds task; API 33 lifecycle, manifest and keyboard separation")
