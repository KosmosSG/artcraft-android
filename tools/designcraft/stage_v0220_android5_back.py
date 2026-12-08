#!/usr/bin/env python3
"""DesignCraft-only system Back behavior, applied after all Android overlays."""
from pathlib import Path
import re, sys
MEMBERS = """
    // System Back backgrounds the current task, never closes the document.
    private Object dcBackCallback;

    private void dcBackgroundTask() {
        if (!isFinishing() && !isDestroyed()) moveTaskToBack(true);
    }

    @Override public void onBackPressed() {
        // Legacy Android Back; do not call super (which may finish the Activity).
        dcBackgroundTask();
    }

    @Override protected void onDestroy() {
        if (android.os.Build.VERSION.SDK_INT >= 33 && dcBackCallback != null) {
            DcBackApi33.unregister(this, dcBackCallback);
            dcBackCallback = null;
        }
        super.onDestroy();
    }

    // Isolate API-33-only types from older Android Activity class loading.
    private static final class DcBackApi33 {
        static Object register(DesignCraftActivity activity) {
            android.window.OnBackInvokedCallback callback = activity::dcBackgroundTask;
            activity.getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, callback);
            return callback;
        }

        static void unregister(DesignCraftActivity activity, Object callback) {
            activity.getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(
                (android.window.OnBackInvokedCallback) callback);
        }
    }
"""
REGISTER = """        super.onCreate(savedInstanceState);
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            dcBackCallback = DcBackApi33.register(this);
        }"""
def patch(source):
    assert re.search(r"^package com\.artcraft\.designcraft(?:\.test)?;",source,re.M), "wrong Java package"
    assert not re.search(r"\b(?:onBackPressed|onDestroy|dcBackCallback|registerOnBackInvokedCallback)\s*\(",source), "existing lifecycle/back handler needs review"
    anchor="        super.onCreate(savedInstanceState);"
    assert source.count(anchor)==1
    source=source.replace(anchor,REGISTER,1)
    end=source.rfind("}")
    assert end>0 and not source[end+1:].strip()
    return source[:end]+MEMBERS+source[end:]

if __name__=="__main__":
    p=Path(sys.argv[1])
    assert p.name=="DesignCraftActivity.java"
    s=p.read_text()
    p.write_text(patch(s))
    print("PASS: DesignCraft legacy and API 33+ system Back handlers staged")
