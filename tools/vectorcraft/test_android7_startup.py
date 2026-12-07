"""Exercise the Android.7 Activity overlay without a Rust canvas checkout."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from patch_android7_trackpad_relaunch import patch_startup


ACTIVITY_FRAGMENTS = r'''    private volatile boolean nativeEditorReady;
        startupStage("android25_before_native_onCreate");
        super.onCreate(savedInstanceState);
    protected void onDestroy() {
        vcMarkNativeQuitStage("on_destroy_enter");
        vcMarkNativeQuitStage("on_destroy_return");
return "java_stage=" + vcDiagStartupStage
            + "\nprior_process_stage=" + vcDiagPreviousStage
splashHandler.post(this::vcAndroid24RevealNativeBuffer);
'''


class StartupTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.activity = self.root / "adapters/vectorcraft/java/com/artcraft/vectorcraft/VectorCraftActivity.java"
        self.activity.parent.mkdir(parents=True)

    def test_heartbeat_lifecycle_and_bounded_splash(self):
        self.activity.write_text(ACTIVITY_FRAGMENTS)
        patch_startup(self.root)
        result = self.activity.read_text()
        self.assertLess(result.index("postDelayed(vcMainWatchTick"), result.index("super.onCreate"))
        self.assertLess(result.index("removeCallbacks(vcMainWatchTick)"), result.index('vcMarkNativeQuitStage("on_destroy_enter")'))
        self.assertIn("main_looper_max_delay_stage=", result)
        self.assertIn("splashHandler.postDelayed(this::dismissStartupCover, 120);", result)
        self.assertNotIn("post(this::vcAndroid24RevealNativeBuffer)", result)

    def test_changed_startup_anchor_leaves_activity_intact(self):
        changed = ACTIVITY_FRAGMENTS.replace("post(this::vcAndroid24RevealNativeBuffer)", "post(other)")
        self.activity.write_text(changed)
        with self.assertRaises(ValueError):
            patch_startup(self.root)
        self.assertEqual(changed, self.activity.read_text())


if __name__ == "__main__":
    unittest.main()
