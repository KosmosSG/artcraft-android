package com.artcraft.launcher;
import org.junit.Test;
import static org.junit.Assert.*;
import java.util.Arrays;
public final class DownloadQueueTest {
    @Test public void roundTripAndExactTag() {
        DownloadQueue.Entry a=new DownloadQueue.Entry("photocraft","photocraft-v0.24.2-android.5",false,"a".repeat(64),123);
        DownloadQueue.Entry b=new DownloadQueue.Entry("wordcraft","wordcraft-v0.20.1-android.1",true,"b".repeat(64),456);
        assertEquals(Arrays.asList(a,b),DownloadQueue.decode(DownloadQueue.encode(Arrays.asList(a,b))));
    }
    @Test public void deduplicatesAndRejectsMalformed() {
        DownloadQueue.Entry a=new DownloadQueue.Entry("photocraft","photocraft-v0.24.2-android.5",false,"a".repeat(64),123);
        DownloadQueue.Entry b=new DownloadQueue.Entry("wordcraft","photocraft-v0.24.2-android.5",false,"a".repeat(64),123);
        assertEquals(Arrays.asList(a),DownloadQueue.decode(DownloadQueue.encode(Arrays.asList(a,a,b))));
        assertTrue(DownloadQueue.decode("not json").isEmpty());
    }
    @Test public void malformedVersionIsRejectedWithoutOverflow() {
        assertNull(ReleaseRules.versionForTag("photocraft","photocraft-v999999999999999.1.2-android.1"));
        assertNull(ReleaseRules.versionForTag("photocraft","photocraft-v0.1.2-android.0"));
        assertNull(ReleaseRules.versionForTag("photocraft","photocraft-v0.01.2-android.1"));
        assertTrue(ReleaseRules.compareVersions("0.1.2-android.10","0.1.2-android.9")>0);
    }
    @Test public void knownPublisherPinsAreIndependent() {
        String pc=TrustedSigners.forPackage("com.artcraft.photocraft");
        String vc=TrustedSigners.forPackage("com.artcraft.vectorcraft");
        assertNotNull(pc);assertNotNull(vc);assertEquals(64,pc.length());assertNotEquals(pc,vc);
        assertNull(TrustedSigners.forPackage("com.untrusted.example"));
    }
}
