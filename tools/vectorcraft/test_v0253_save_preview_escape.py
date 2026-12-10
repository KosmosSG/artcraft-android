"""Compile and run the exact staged filename helper; inspect the native and Java ESC routes."""
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1])
activity = (root / "adapters/vectorcraft/java/com/artcraft/vectorcraft/VectorCraftActivity.java").read_text()
native = (root / "vendor/android-activity/src/native_activity/mod.rs").read_text()

def extract(method):
    start = activity.index("    private static String " + method + "(")
    end = activity.index("\n    }\n", start) + len("\n    }\n")
    return activity[start:end]

assert activity.count("vcSaveFilename(nameInput.getText().toString(), extensions, selected[0])") == 2
assert "preview.setText(name == null ? \"Enter a valid file name\" : \"File to save: \" + name)" in activity
assert "nameInput.addTextChangedListener(new android.text.TextWatcher()" in activity
assert "format.setText(labels[selected[0]] + \"  ▾\");\n                        refreshPreview.run();" in activity
assert "vcRequestSave(id, name, mimeFor(name));" in activity
assert "if (event.getAction() == KeyEvent.ACTION_UP) dialog.cancel();" in activity
assert "VECTORCRAFT_EDGE_BACK_CONFIRMED" in activity
assert "edgeStarted = edge == android.window.BackEvent.EDGE_LEFT ||" in activity
assert "edge == android.window.BackEvent.EDGE_RIGHT;" in activity
assert "onBackCancelled() { edgeStarted = false; }" in activity
assert "if (confirmed) {" in activity
assert activity.count("moveTaskToBack(true);") == 1
assert "vcLastPhysicalBack = android.os.SystemClock.uptimeMillis();" in activity
bridge = (root / "adapters/vectorcraft/src/ime_bridge.rs").read_text()
escape = activity[activity.index("public boolean dispatchKeyEvent(KeyEvent event)"): ]
escape = escape[:escape.index("if (event != null && event.getKeyCode() == KeyEvent.KEYCODE_BACK")]
assert "imeWanted" in escape and "event.getRepeatCount() == 0" in escape
assert escape.count('imeEvents.offer("xD");') == 1
assert escape.count('imeEvents.offer("xU");') == 1
assert escape.index('imeEvents.offer("xD");') < escape.index('imeEvents.offer("xU");') < escape.index("return true;")
assert "'x' if payload == \"D\" || payload == \"U\"" in bridge
assert "physical_key: Some(egui::Key::Escape)" in bridge
assert 'pressed: payload == "D"' in bridge
assert "VECTORCRAFT_ESCAPE_HANDLED" in native
assert "ndk_sys::AKeyEvent_getKeyCode(key.ptr().as_ptr()) == 111" in native
assert native.index("let vc_escape = match &ndk_event") < native.index("callback(&event)", native.index("let vc_escape = match &ndk_event")) < native.index("queue.finish_event(ndk_event, vc_escape || handled == InputStatus::Handled);")
source = """import java.util.Locale;
public class SaveFilenameTest {
""" + extract("safeName") + extract("vcSaveFilename") + r'''
    static void check(String input, int selected, String expected) {
        String actual = vcSaveFilename(input, new String[]{"vectorcraft","svg","pdf","vctemplate"}, selected);
        if (!java.util.Objects.equals(actual, expected))
            throw new AssertionError(input + " -> " + actual + " expected " + expected);
    }
    public static void main(String[] args) {
        check("Serge", 0, "Serge.vectorcraft");
        check("Serge", 1, "Serge.svg");
        check("Serge.SVG", 2, "Serge.pdf");
        check("Serge.vectorcraft", 0, "Serge.vectorcraft");
        check("  My Drawing  ", 3, "My Drawing.vctemplate");
        check("Logo: v2", 1, "Logo_ v2.svg");
        check("", 1, null);
        check("   ", 1, null);
        check(".", 1, null);
        check("..", 1, null);
        check(".svg", 1, null);
        check("../test", 1, null);
        check("folder\\test", 1, null);
        System.out.println("PASS: 13 staged Java filename cases; preview and SAF request share the exact filename");
    }
}
'''
with tempfile.TemporaryDirectory() as temp:
    p = pathlib.Path(temp) / "SaveFilenameTest.java"
    p.write_text(source)
    subprocess.run(["javac", str(p)], check=True)
    subprocess.run(["java", "-cp", temp, "SaveFilenameTest"], check=True)
print("PASS: native Escape remains delivered to editor but cannot fall through to Android Back; predictive edge gesture gate retained")
