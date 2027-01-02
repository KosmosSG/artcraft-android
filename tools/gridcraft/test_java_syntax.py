"""Compile-stage syntax guard for GridCraft's generated Java Activity fragment.

Runs with the stock Ubuntu JDK, without Android SDK, Gradle or an ARM64 build.
The Java compiler API parses only; unresolved Android platform symbols are not
an error until type checking, which is intentionally NOT invoked.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

JAVA = Path(__file__).resolve().parent / "android_addons" / "GridCraftJavaMethods.java.inc"
UPDATER = Path(__file__).resolve().parent / "android_addons" / "GridCraftSafeUpdater.java.inc"
PARSER = r"""
import com.sun.source.util.JavacTask;
import javax.tools.*;
import java.util.*;
public class GridCraftJavaParseOnly {
    public static void main(String[] args) throws Exception {
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        if (compiler == null) throw new IllegalStateException("JDK javac unavailable");
        DiagnosticCollector<JavaFileObject> diagnostics = new DiagnosticCollector<>();
        try (StandardJavaFileManager files = compiler.getStandardFileManager(diagnostics, null, null)) {
            Iterable<? extends JavaFileObject> sources = files.getJavaFileObjects(args[0]);
            JavacTask task = (JavacTask) compiler.getTask(null, files, diagnostics, List.of("-proc:none"), null, sources);
            task.parse(); // syntax ONLY; no Java/Android symbol resolution or compilation
        }
        long errorCount = 0;
        for (Diagnostic<? extends JavaFileObject> d : diagnostics.getDiagnostics()) {
            if (d.getKind() == Diagnostic.Kind.ERROR) {
                errorCount++;
                System.err.println("GridCraftActivity.java:" + d.getLineNumber() + ": " + d.getMessage(null));
            }
        }
        if (errorCount != 0) System.exit(1);
        System.out.println("PASS: GridCraft Java Activity fragment parses without syntax errors");
    }
}
"""


class GridCraftJavaSyntaxTests(unittest.TestCase):
    def test_no_escaped_literal_newline_can_comment_out_a_method(self):
        java = JAVA.read_text()
        self.assertNotIn("\\n", java,
                         "Literal backslash-n in Java injection comments out subsequent method headers")
        self.assertIn("private static final int GC_MAX_SHARED_FONTS = 5000;\n", java)
        self.assertIn("private static final int GC_MAX_SHARED_DIRS = 5000;\n", java)
        self.assertIn("private void gcScanShared(android.net.Uri tree) {\n", java)
        self.assertIn("    }\n\n    private static void gcDeleteTree", java)

    def test_download_and_install_has_candidate_and_signature_safety_checks(self):
        src = UPDATER.read_text()
        self.assertIn('getPackageName().endsWith(".candidate")', src)
        self.assertIn("getPackageArchiveInfo(", src)
        self.assertIn("getApkContentsSigners()", src)
        self.assertIn("gcDigestHex(sha.digest())", src)
        self.assertIn("android.content.Intent.ACTION_VIEW", src)
        self.assertIn("FLAG_GRANT_READ_URI_PERMISSION", src)
        self.assertNotIn("SessionParams", src)  # Never silent installation
        self.assertIn("512L * 1024 * 1024", src)

    def test_precontact_hover_redraw_and_enabled_only_mailbox_poll(self):
        root = JAVA.parent
        wheel = (root / 'gridcraft_stylus_wheel.rs').read_text()
        native = (root / 'gridcraft_tools.rs').read_text()
        hover = wheel.split('pub fn stylus_hover(', 1)[1].split('pub fn stylus_contact(', 1)[0]
        self.assertNotIn('if self.open { ctx.request_repaint(); }', hover)
        self.assertIn('self.stylus_hover_point = Some(point);', hover)
        self.assertIn('self.stylus_hover_point = None;', hover)
        self.assertGreaterEqual(hover.count('ctx.request_repaint();'), 2)
        self.assertIn('if hover_fresh { self.stylus_hover_point }', wheel)
        poll = native.split('if self.stylus_wheel.enabled {', 1)[1].split('self.stylus_wheel.render', 1)[0]
        self.assertIn('ctx.request_repaint_after(self.stylus_wheel.bridge_poll_interval());', poll)
        self.assertIn('Duration::from_millis(40)', wheel)
        self.assertIn('tool == android.view.MotionEvent.TOOL_TYPE_UNKNOWN', JAVA.read_text())

    def test_photocraft_style_update_menu_dispatch_and_feedback(self):
        root = JAVA.parent
        menu = (root / "GridCraftNativeMenu.rs.inc").read_text()
        native = (root / "gridcraft_tools.rs").read_text()
        java = JAVA.read_text()
        for action in ("updates", "download_install", "open_release", "startup_on", "startup_off"):
            self.assertIn(f'"{action}"', menu)
            self.assertIn(f'"{action}"', native)
        self.assertIn("let action_id = command_id;", menu)
        self.assertIn("gcCheckForUpdatesInternal(true)", java)
        self.assertIn("gcCheckForUpdatesInternal(false)", java)
        self.assertIn("android.widget.Toast.makeText", java)
        self.assertIn("android.app.AlertDialog.THEME_DEVICE_DEFAULT_DARK", java)
        self.assertIn('setPositiveButton("Install"', java)
        self.assertIn('setNegativeButton("Later"', java)
        self.assertIn('setNeutralButton("Skip this version"', java)
        self.assertIn('getPackageName().equals("com.artcraft.gridcraft")', java)
        self.assertIn('installed.endsWith("-test")', java)
        self.assertIn("gcUpdateToast", UPDATER.read_text())

    def test_system_back_minimizes_without_finishing_or_touch_interception(self):
        src = JAVA.read_text()
        back = src.split("private void gcMinimizeForSystemBack()", 1)[1].split("@Override public boolean dispatchKeyEvent", 1)[0]
        self.assertIn("moveTaskToBack(true)", back)
        self.assertNotIn("super.onBackPressed()", back)
        self.assertNotIn("finish();", back)
        self.assertIn("WindowInsets.Type.ime()", back)
        self.assertIn("imeHide();", back)
        self.assertIn("PRIORITY_DEFAULT", src)
        self.assertIn("unregisterOnBackInvokedCallback", src)
        overlay = (JAVA.parent / "overlay.py").read_text()
        self.assertIn("gcInstallSystemBackMinimize();", overlay)
        self.assertIn("gcRemoveSystemBackMinimize();", overlay)
        installer = (JAVA.parent.parent / "install_overlay.py").read_text()
        self.assertIn('android:enableOnBackInvokedCallback="true"', installer)

    def test_escape_never_falls_through_to_system_back(self):
        src = JAVA.read_text()
        handler = src.split("public boolean gcHandleEscape(", 1)[1].split("GC_SYSTEM_BACK_MINIMIZE_V1", 1)[0]
        self.assertIn("KEYCODE_ESCAPE", handler)
        self.assertIn("event.getScanCode() == 1", handler)
        self.assertIn("return true; // consume both down and up", handler)
        self.assertNotIn("moveTaskToBack", handler)
        self.assertIn("if (gcHandleEscape(event)) return true;", src)
        overlay = (JAVA.parent / "overlay.py").read_text()
        self.assertIn("if (gcHandleEscape(event)) return true;", overlay)
        self.assertIn("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", overlay)
        self.assertIn("text/csv", overlay)
        self.assertIn("text/tab-separated-values", overlay)
        native = (JAVA.parent / "gridcraft_tools.rs").read_text()
        self.assertIn("else if native_press", native)
        self.assertIn("eframe::egui::Key::Escape", native)

    def test_edge_fallback_requires_touch_evidence(self):
        src = JAVA.read_text()
        gate = src.split("private static final class GcBackGesture {", 1)[1].split("    private void gcObserveEdgeTouch(", 1)[0]
        test = """
        public class GestureTest {
            private static final class GcBackGesture {""" + gate + """
            static void expect(boolean actual, boolean wanted) {
                if (actual != wanted) throw new AssertionError("gesture policy mismatch");
            }
            public static void main(String[] args) {
                GcBackGesture g = new GcBackGesture();
                expect(g.commit(), false);
                g.start(0, 0, 0, 1000, 600, 96); expect(g.commit(), false);
                g.start(0, 20, 200, 1000, 600, 96); expect(g.commit(), true);
                expect(g.commit(), false);
                g.start(1, 980, 200, 1000, 600, 96); expect(g.commit(), true);
                g.progress(0, 30, 200, .5f, 1000, 600, 96); expect(g.commit(), true);
                g.start(0, 500, 200, 1000, 600, 96); expect(g.commit(), false);
                g.start(0, 20, 200, 1000, 600, 96); g.reset(); expect(g.commit(), false);
                GcEdgeTouch t = new GcEdgeTouch();
                expect(t.take(100), false);
                t.down(5, 200, 1000, 24, 100); t.end(false, 120); expect(t.take(130), false);
                t.down(5, 200, 1000, 24, 100); t.end(true, 120); expect(t.take(130), true);
                expect(t.take(140), false);
                t.down(995, 200, 1000, 24, 100); t.motion(970, 202, 8, 120); t.end(false, 130); expect(t.take(140), true);
                t.down(500, 200, 1000, 24, 100); t.end(true, 120); expect(t.take(130), false);
                t.down(5, 200, 1000, 24, 100); t.motion(6, 300, 8, 120); t.end(true, 130); expect(t.take(140), false);
                t.down(5, 200, 1000, 24, 100); t.end(true, 120); expect(t.take(1201), false);
                t.down(5, 200, 1000, 24, 100); t.end(true, 120); t.reset(); expect(t.take(130), false);
            }
        }
        """
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "GestureTest.java"
            p.write_text(test)
            subprocess.run(["javac", str(p)], check=True)
            subprocess.run(["java", "-cp", tmp, "GestureTest"], check=True)
        self.assertIn("now - gcLastHardwareEscape > 350L && (predictive || touch)", src)
        self.assertEqual(src.count("gcMinimizeForSystemBack();"), 1)
        self.assertIn("gcObserveEdgeTouch(event);", src)
        self.assertIn("return super.dispatchTouchEvent(event);", src)
        self.assertIn("onKeyPreIme", (JAVA.parent / "overlay.py").read_text())

    def test_java_fragment_is_valid_java_syntax_before_full_android_build(self):
        java_bin, javac_bin = shutil.which("java"), shutil.which("javac")
        self.assertIsNotNone(java_bin, "JDK must be present for build-source preflight")
        self.assertIsNotNone(javac_bin, "JDK must be present for build-source preflight")
        with tempfile.TemporaryDirectory(prefix="gridcraft-java-syntax-") as tmp:
            folder = Path(tmp)
            activity = folder / "GridCraftActivity.java"
            activity.write_text("package com.artcraft.gridcraft.candidate;\n"
                                "public class GridCraftActivity {\n"
                                + JAVA.read_text() + "\n" + UPDATER.read_text() + "\n}\n")
            parser = folder / "GridCraftJavaParseOnly.java"
            parser.write_text(PARSER)
            compile = subprocess.run([javac_bin, "-d", tmp, str(parser)],
                                     capture_output=True, text=True, timeout=45)
            self.assertEqual(compile.returncode, 0, compile.stdout + compile.stderr)
            check = subprocess.run([java_bin, "-cp", tmp, "GridCraftJavaParseOnly", str(activity)],
                                   capture_output=True, text=True, timeout=45)
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)


if __name__ == "__main__":
    unittest.main()
