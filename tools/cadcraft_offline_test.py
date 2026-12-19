"""Scope this isolated test build to documents selected through SAF."""
from pathlib import Path
root = Path("reference")
builder = root / "lib/build-common.sh"
java = root / "templates/android/SafActivity.java"
checker = java.with_name("UpdateCheck.java")
source = builder.read_text()
start = source.index("# Let the app's own file browsers")
end = source.index("# Audio input for recording", start)
for name in ["READ_EXTERNAL_STORAGE","WRITE_EXTERNAL_STORAGE","MANAGE_EXTERNAL_STORAGE","INTERNET","REQUEST_INSTALL_PACKAGES"]:
    assert "android.permission."+name in source[start:end]
source = source[:start] + source[end:]
assert source.count("    saf_bridge.request_storage_permission();")==1
builder.write_text(source.replace("    saf_bridge.request_storage_permission();",""))
s=java.read_text()
start=s.index("    public void safRequestStoragePermission()")
end=s.index("    public void safRequestMicrophonePermission()",start)
s=s[:start]+"    public void safRequestStoragePermission() { /* SAF only */ }\n\n"+s[end:]
assert 'ACTION_OPEN_DOCUMENT' in s and 'ACTION_CREATE_DOCUMENT' in s
java.write_text(s)
checker.write_text("""package com.artcraft.updater;
public final class UpdateCheck {
    public static void checkNow(final android.app.Activity activity) {
        android.widget.Toast.makeText(activity, "Updates are disabled in this offline test build.",
            android.widget.Toast.LENGTH_SHORT).show();
    }
}
""")
