#!/usr/bin/env python3
"""Execute the actual retry block with mocked Gradle and sleep, no network."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from stage_v0210_gradle_retry import OLD, NEW, patch

class RetryTests(unittest.TestCase):
    def test_anchor(self):
        self.assertEqual(patch(OLD), NEW)
        for s in ("different", OLD + OLD, NEW):
            with self.assertRaises(ValueError):
                patch(s)

    def run_case(self, outcomes, expected, code, warm=True, partial=False):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "android").mkdir()
            gradle = p / "android/gradlew"
            gradle.write_text("""#!/bin/bash
n=$(cat "$ROOT/count" 2>/dev/null || echo 0)
n=$((n+1))
echo "$n" > "$ROOT/count"
outcome=$(sed -n "${n}p" "$ROOT/outcomes")
printf '%s|%s\\n' "$*" "$FILMCRAFT_CENTRAL_ALTERNATE" >> "$ROOT/modes"
case "$outcome" in
miss) echo 'No cached version available for offline mode'; exit 1;;
plugin) echo "Plugin [id: 'com.android.application', version: '8.7.3'] was not found in any of the following sources:"; echo "- Plugin Repositories (could not resolve plugin artifact 'com.android.application:com.android.application.gradle.plugin:8.7.3')"; exit 1;;
unrelated) echo "Plugin [id: 'com.android.application', version: '9.9.9'] was not found in any of the following sources:"; echo "- Plugin Repositories (could not resolve plugin artifact 'com.android.application:com.android.application.gradle.plugin:9.9.9')"; exit 1;;
plugincompile) echo "Plugin [id: 'com.android.application', version: '8.7.3'] was not found in any of the following sources:"; echo "- Plugin Repositories (could not resolve plugin artifact 'com.android.application:com.android.application.gradle.plugin:8.7.3')"; echo 'error: cannot find symbol'; exit 1;;
429) echo 'Received status code 429 from server: Too Many Requests'; exit 1;;
compile) echo 'error: cannot find symbol'; exit 1;;
mixed) echo 'Received status code 429'; echo 'error: cannot find symbol'; exit 1;;
ok) exit 0;;
*) exit 2;;
esac
""")
            gradle.chmod(0o755)
            (p / "outcomes").write_text("\n".join(outcomes) + "\n")
            env = dict(os.environ, ROOT=tmp, ANDROID_DIR=tmp, GRADLE_JDK="/mock", KEY="test", KEY_PASSWORD="mock", GRADLE_TASK="assembleRelease", LOG="build.log")
            env["GRADLE_USER_HOME"] = str(p/"gradle-home")
            cache = p/"gradle-home/caches/modules-2/files-2.1"
            if warm or partial:
                marker = cache/"com.android.application/com.android.application.gradle.plugin/8.7.3/mock/marker.pom"
                marker.parent.mkdir(parents=True)
                marker.write_text("mock")
            if warm:
                jar = cache/"com.android.tools.build/gradle/8.7.3/mock/gradle-8.7.3.jar"
                jar.parent.mkdir(parents=True)
                jar.write_text("mock")
            shell = 'set -euo pipefail\nfail() { echo "$*"; exit 1; }\nsleep() { :; }\n' + NEW
            result = subprocess.run(["bash", "-c", shell], env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
            self.assertEqual(int((p / "count").read_text()), expected)
            modes = (p / "modes").read_text().splitlines()
            self.assertEqual("--offline" in modes[0], warm)
            self.assertTrue(modes[0].endswith("|0"))
            for mode in modes[1:]:
                self.assertNotIn("--offline", mode)
            if expected == (4 if warm else 3):
                self.assertTrue(modes[-1].endswith("|1"))
            else:
                self.assertTrue(all(m.endswith("|0") for m in modes))
    def test_cold_cache_online(self):
        self.run_case(["ok"], 1, 0, warm=False)
    def test_partial_cache_online(self):
        self.run_case(["ok"], 1, 0, warm=False, partial=True)
    def test_cold_cache_rate_limit(self):
        self.run_case(["429", "429", "ok"], 3, 0, warm=False)
    def test_pinned_plugin_missing_offline(self):
        self.run_case(["plugin", "ok"], 2, 0)
    def test_unrelated_plugin_not_retried(self):
        self.run_case(["unrelated"], 1, 1)
    def test_plugin_with_compiler_error_not_retried(self):
        self.run_case(["plugincompile"], 1, 1)
    def test_offline_success(self):
        self.run_case(["ok"], 1, 0)
    def test_online_cache_miss(self):
        self.run_case(["miss", "ok"], 2, 0)
    def test_retry(self):
        self.run_case(["miss", "429", "429", "ok"], 4, 0)
    def test_limit(self):
        self.run_case(["miss", "429", "429", "429"], 4, 1)
    def test_no_retry_compilation(self):
        self.run_case(["compile"], 1, 1)
    def test_no_retry_mixed(self):
        self.run_case(["miss", "mixed"], 2, 1)
    def test_no_stale_error(self):
        self.run_case(["miss", "429", "compile"], 3, 1)

if __name__ == "__main__":
    unittest.main()
