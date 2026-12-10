/**
 * Android-independent navigation state extracted from the owner-tested CADCraft
 * Android.7 overlay (586d391aa6e1fcffd3a357a92d8b96299fc6776f).
 * One instance per Activity. Call on the UI thread. No Android or Launcher dependency.
 */
final class ArtCraftNavigationPolicy {
    private boolean edgeStarted;
    private long lastPhysicalBack = -10000L;
    static final long LEGACY_KEY_GUARD_MS = 600L;

    void onEdgeStarted(boolean supportedEdge) {
        edgeStarted = supportedEdge;
    }

    void onEdgeCancelled() {
        edgeStarted = false;
    }

    boolean consumeEdgeCommit() {
        boolean confirmed = edgeStarted;
        edgeStarted = false;
        return confirmed;
    }

    void notePhysicalBack(boolean physicalBackOrEscape, long uptimeMillis) {
        if (physicalBackOrEscape) lastPhysicalBack = uptimeMillis;
    }

    boolean allowLegacyBack(long uptimeMillis) {
        return uptimeMillis - lastPhysicalBack > LEGACY_KEY_GUARD_MS;
    }
}
