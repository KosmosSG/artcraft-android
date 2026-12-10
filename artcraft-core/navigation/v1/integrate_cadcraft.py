"""Apply the shared navigation policy to the fully staged, pinned CADCraft Activity.

Fail closed when the exact tested source anchors drift. Do not patch Rust,
SAF, styling, native callbacks, or any production files.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent

def replace_once(text, old, new):
    count = text.count(old)
    if count != 1:
        raise ValueError(f"CADCraft baseline anchor count {count}: {old!r}")
    return text.replace(old, new, 1)

def integrate(text):
    text = replace_once(text, "                    private boolean edgeStarted;\n", "")
    text = replace_once(text,
        "                        edgeStarted = edge == android.window.BackEvent.EDGE_LEFT ||\n"
        "                            edge == android.window.BackEvent.EDGE_RIGHT;",
        "                        artcraftNavigation.onEdgeStarted(edge == android.window.BackEvent.EDGE_LEFT ||\n"
        "                            edge == android.window.BackEvent.EDGE_RIGHT);")
    text = replace_once(text,
        "onBackCancelled() { edgeStarted = false; }",
        "onBackCancelled() { artcraftNavigation.onEdgeCancelled(); }")
    text = replace_once(text,
        "                        boolean confirmed = edgeStarted;\n"
        "                        edgeStarted = false;",
        "                        boolean confirmed = artcraftNavigation.consumeEdgeCommit();")
    text = replace_once(text, "    private long cadLastPhysicalBack = -10000L;",
        "    private final ArtCraftNavigationPolicy artcraftNavigation = new ArtCraftNavigationPolicy();")
    text = replace_once(text,
        "            cadLastPhysicalBack = android.os.SystemClock.uptimeMillis();",
        "            artcraftNavigation.notePhysicalBack(true, android.os.SystemClock.uptimeMillis());")
    text = replace_once(text,
        "if (android.os.SystemClock.uptimeMillis() - cadLastPhysicalBack > 600)",
        "if (artcraftNavigation.allowLegacyBack(android.os.SystemClock.uptimeMillis()))")
    policy = (ROOT / "ArtCraftNavigationPolicy.java").read_text()
    policy = replace_once(policy, "final class ArtCraftNavigationPolicy {",
        "private static final class ArtCraftNavigationPolicy {")
    nested = "\n".join("    " + line if line else "" for line in policy.splitlines())
    anchor = "    private final ArtCraftNavigationPolicy artcraftNavigation = new ArtCraftNavigationPolicy();"
    return replace_once(text, anchor, nested + "\n" + anchor)

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: integrate_cadcraft.py <staged SafActivity.java>")
    path = Path(sys.argv[1])
    original = path.read_text()
    result = integrate(original)
    for marker in ("BackEvent.EDGE_LEFT", "BackEvent.EDGE_RIGHT",
                   "KEYCODE_ESCAPE", "KEYCODE_BACK", "cadMoveTaskToBackground",
                   "moveTaskToBack(true)", "CADCRAFT_FORMAT_SELECTOR",
                   "cadDwgWorkerPath", "controller.show(WindowInsets.Type.navigationBars())"):
        if original.count(marker) != result.count(marker) or marker not in result:
            raise ValueError(f"preservation check failed: {marker}")
    path.write_text(result)
    print("Shared navigation policy integrated into pinned CADCraft Activity")
