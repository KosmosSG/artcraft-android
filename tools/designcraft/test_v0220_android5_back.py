#!/usr/bin/env python3
import unittest
from stage_v0220_android5_back import patch, MEMBERS, REGISTER
class BackContract(unittest.TestCase):
    def test_only_targeted_lifecycle_edits(self):
        for package in ("com.artcraft.designcraft","com.artcraft.designcraft.test"):
            original="package "+package+";\npublic final class DesignCraftActivity extends NativeActivity {\n    protected void onCreate(Bundle savedInstanceState) {\n        super.onCreate(savedInstanceState);\n    }\n    public boolean dispatchKeyEvent(KeyEvent event) { return super.dispatchKeyEvent(event); }\n}\n"
            staged=patch(original)
            self.assertEqual(staged.replace(MEMBERS,"").replace(REGISTER,"        super.onCreate(savedInstanceState);"),original)
            self.assertEqual(staged.count("moveTaskToBack(true)"),1)
            self.assertIn("PRIORITY_DEFAULT",staged)
            self.assertIn("unregisterOnBackInvokedCallback",staged)
            self.assertNotIn("super.onBackPressed()",staged)
            self.assertNotIn("finish();",staged)
            with self.assertRaises(AssertionError): patch(staged)
    def test_wrong_app(self):
        with self.assertRaises(AssertionError): patch("package com.artcraft.photocraft;\n}")
    def test_existing_lifecycle_requires_review(self):
        with self.assertRaises(AssertionError): patch("package com.artcraft.designcraft;\nvoid onDestroy(){}")
if __name__=="__main__": unittest.main()
