#!/usr/bin/env python3
"""Compile and exercise the exact updater version comparator on the host JVM."""
from pathlib import Path
import tempfile, subprocess, unittest
ROOT=Path(__file__).resolve().parent
JAVA=(ROOT/"lightcraft_updates.java.inc").read_text()
RUST=(ROOT/"lightcraft_updates.rs").read_text()
PATCH=(ROOT/"patch_v0220_android.py").read_text()
class UpdaterTests(unittest.TestCase):
    def test_version_comparator(self):
        methods=JAVA.split("// LC_VERSION_COMPARE_BEGIN:",1)[1].split("\n",1)[1].split("// LC_VERSION_COMPARE_END",1)[0]
        source="public class VersionTest {\n"+methods+"""
        public static void main(String[] args) {
            assert !lcIsNewerVersion("0.22.0-android.1","0.22.0-android.1");
            assert !lcIsNewerVersion("0.22.0-android.2","0.22.0-android.2");
            assert lcIsNewerVersion("0.22.0-android.2","0.22.0-android.1");
            assert !lcIsNewerVersion("0.22.0-android.1","0.22.0-android.2");
            assert lcIsNewerVersion("0.23.0-android.1","0.22.0-android.99");
            assert lcIsNewerVersion("0.22.0-android.10","0.22.0-android.9");
            assert !lcIsNewerVersion("0.22.0-android.0","0.22.0-android.1");
            assert !lcIsNewerVersion("0.22.0-android.999","0.22.0-android.1");
            assert !lcIsNewerVersion("garbage","0.22.0-android.1");
            assert !lcIsNewerVersion("0.23.0-android.1","unknown");
        }
        }"""
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"VersionTest.java"
            p.write_text(source)
            subprocess.run(["javac",str(p)],check=True)
            subprocess.run(["java","-ea","-cp",d,"VersionTest"],check=True)
    def test_security_and_defaults(self):
        for anchor in ['GET_SIGNING_CERTIFICATES','getApkContentsSigners','SHA-256','APK identity or versionCode mismatch','info.getLongVersionCode() <= installed.getLongVersionCode()','lcChecking.compareAndSet(false, true)','optBoolean("draft")','getBoolean("check_at_startup", false)','getBoolean("include_preview_releases", true)']:
            self.assertIn(anchor,JAVA)
        self.assertNotIn("code += android",JAVA)
        self.assertIn("manual checking does not open a modal",PATCH)
        self.assertIn("if self.checking || self.downloading",RUST)
if __name__=="__main__": unittest.main(verbosity=2)
