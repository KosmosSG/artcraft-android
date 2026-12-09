package com.artcraft.launcher;
import org.json.JSONObject;
import org.json.JSONArray;
import org.junit.Test;
import static org.junit.Assert.*;
public final class ReleaseIntegrityTest {
    private CatalogClient.App app(){return CatalogClient.APPS[0];}
    private JSONObject item(String hash) throws Exception {
        String tag="photocraft-v0.24.2-android.5",name="PhotoCraft-v0.24.2-android.5-arm64-v8a.apk";
        String prefix=CatalogClient.DOWNLOAD_PREFIX+tag+"/";
        JSONObject apk=new JSONObject().put("name",name).put("browser_download_url",prefix+name)
            .put("state","uploaded").put("size",1000).put("digest","sha256:"+hash);
        JSONObject sums=new JSONObject().put("name","SHA256SUMS.txt").put("browser_download_url",prefix+"SHA256SUMS.txt")
            .put("state","uploaded").put("size",100);
        return new JSONObject().put("tag_name",tag).put("draft",false).put("prerelease",false)
            .put("assets",new JSONArray().put(apk).put(sums));
    }
    @Test public void photocraftUsesVerifiedPermanentV2Pin() {
        assertEquals("edda8ab30390e383e10450193b8ae5864312a6ff80e9d6c7f3437816524e6936",TrustedSigners.forPackage("com.artcraft.photocraft"));
        assertNotEquals("45933a886c258e5be9f98ba68dc37e5ee2dd543a6efde008e407879bc9dc59ef",TrustedSigners.forPackage("com.artcraft.photocraft"));
        assertNull(TrustedSigners.forPackage("com.artcraft.photocraft.candidate_v0243a7"));
    }
    @Test public void detectsReplacedAssetAndConflictingChecksum() throws Exception {
        String a="a".repeat(64),b="b".repeat(64);
        CatalogClient.Release original=CatalogClient.parseRelease(app(),item(a));
        CatalogClient.Release replacement=CatalogClient.parseRelease(app(),item(b));
        assertFalse(CatalogClient.sameAsset(original,replacement));
        assertEquals(a,CatalogClient.parseChecksum(original,a+"  "+original.filename));
        assertThrows(IllegalStateException.class,()->CatalogClient.parseChecksum(original,b+"  "+original.filename));
        assertThrows(IllegalStateException.class,()->CatalogClient.parseChecksum(original,a+"  "+original.filename+"\n"+a+"  "+original.filename));
    }
    @Test public void rejectsWrongUrlDuplicateAssetsAndDraft() throws Exception {
        JSONObject wrong=item("a".repeat(64));
        wrong.getJSONArray("assets").getJSONObject(0).put("browser_download_url","https://example.org/fake.apk");
        assertThrows(IllegalStateException.class,()->CatalogClient.parseRelease(app(),wrong));
        JSONObject duplicate=item("a".repeat(64));
        duplicate.getJSONArray("assets").put(duplicate.getJSONArray("assets").getJSONObject(0));
        assertThrows(IllegalStateException.class,()->CatalogClient.parseRelease(app(),duplicate));
        JSONObject draft=item("a".repeat(64)).put("draft",true);
        assertThrows(IllegalStateException.class,()->CatalogClient.parseRelease(app(),draft));
    }
    @Test public void rejectsMissingDigestAndUnboundedSize() throws Exception {
        JSONObject invalid=item("unknown");
        assertThrows(IllegalStateException.class,()->CatalogClient.parseRelease(app(),invalid));
        JSONObject huge=item("a".repeat(64));
        huge.getJSONArray("assets").getJSONObject(0).put("size",CatalogClient.MAX_APK_BYTES+1);
        assertThrows(IllegalStateException.class,()->CatalogClient.parseRelease(app(),huge));
    }
}
