#!/usr/bin/env python3
"""LightCraft-only Back-to-background patch for the disposable builder."""
import argparse
from pathlib import Path

def once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError("STOP: Back gesture anchor drift: " + old)
    return s.replace(old, new, 1)

def patch_java(s):
    if "lcMoveTaskToBackground" in s:
        raise RuntimeError("STOP: duplicate Back handler")
    anchor = "    @Override\n    protected void onCreate(Bundle savedInstanceState) {"
    methods = '''    // Android system Back moves the task behind the current foreground app.
    private android.window.OnBackInvokedCallback lcBackCallback;

    private void lcMoveTaskToBackground() {
        if (!isFinishing() && !isDestroyed()) {
            moveTaskToBack(true);
        }
    }

    private void lcRegisterBackCallback() {
        if (Build.VERSION.SDK_INT >= 33 && lcBackCallback == null) {
            lcBackCallback = this::lcMoveTaskToBackground;
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,
                lcBackCallback);
        }
    }

    private void lcUnregisterBackCallback() {
        if (Build.VERSION.SDK_INT >= 33 && lcBackCallback != null) {
            getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(lcBackCallback);
            lcBackCallback = null;
        }
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        lcMoveTaskToBackground();
    }

'''
    s = once(s, anchor, methods + anchor)
    s = once(s, "        super.onCreate(savedInstanceState);\n        setupAudioRouting();",
        "        super.onCreate(savedInstanceState);\n        lcRegisterBackCallback();\n        setupAudioRouting();")
    return once(s, "    protected void onDestroy() {\n        try {",
        "    protected void onDestroy() {\n        lcUnregisterBackCallback();\n        try {")

def patch_manifest(s):
    anchor = """    lines.append(f'    <application {" ".join(app_attrs)}>')"""
    if 'android:enableOnBackInvokedCallback="true"' in s:
        raise RuntimeError("STOP: duplicate manifest Back flag")
    return once(s, anchor, """    app_attrs.append('android:enableOnBackInvokedCallback="true"')
""" + anchor)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--builder", type=Path, required=True)
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()
    java = args.builder / "templates/android/SafActivity.java"
    manifest = args.builder / "lib/android_project.py"
    original = java.read_text()
    modified = patch_java(original)
    generated = patch_manifest(manifest.read_text())
    compile(generated, str(manifest), "exec")
    assert modified.count("moveTaskToBack(true);") == 1
    assert modified.count("public void onBackPressed()") == 1
    assert "super.onCreate(savedInstanceState);\n        lcRegisterBackCallback();" in modified
    assert "protected void onDestroy() {\n        lcUnregisterBackCallback();" in modified
    assert "PRIORITY_OVERLAY" not in modified
    assert modified.count("android.os.Process.killProcess(") == original.count("android.os.Process.killProcess(")
    assert "super.onDestroy();" in modified
    if args.apply:
        java.write_text(modified)
        manifest.write_text(generated)
    print("PASS: native Back handler, lifecycle, default priority and manifest checks")

if __name__ == "__main__":
    main()
