package com.artcraft.designcraft.test;

/** Only a platform-confirmed edge start followed by invocation may minimise. */
final class DcEdgeSwipePolicy {
    private boolean edgeStarted;
    void start(boolean validEdge) { edgeStarted = validEdge; }
    void cancel() { edgeStarted = false; }
    boolean commit() {
        boolean confirmed = edgeStarted;
        edgeStarted = false;
        return confirmed;
    }
}
