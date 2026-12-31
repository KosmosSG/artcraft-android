package com.artcraft.launcher;

import org.json.JSONArray;
import org.json.JSONObject;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Read-only catalog backed by the owner's published public GitHub releases. */
public final class CatalogClient {
    static final String RELEASES = "https://api.github.com/repos/KosmosSG/artcraft-android/releases";
    static final String DOWNLOAD_PREFIX = "https://github.com/KosmosSG/artcraft-android/releases/download/";
    static final class App {
        final String name, key, letters, packageName, repo;
        final int accent;
        final boolean community;
        App(String name, String letters, int accent) {
            this(name, letters, accent, "com.artcraft."+name.toLowerCase(Locale.ROOT), null, false);
        }
        App(String name, String letters, int accent, String packageName, String repo) {
            this(name, letters, accent, packageName, repo, true);
        }
        private App(String name, String letters, int accent, String packageName, String repo, boolean community) {
            this.name=name;
            this.key=name.toLowerCase(Locale.ROOT).replace(" ","");
            this.letters=letters;
            this.packageName=packageName;
            this.repo=repo;
            this.accent=accent;
            this.community=community;
        }
    }

    // Official suite cards remain unchanged; community apps are indexed separately below.
    static final App[] APPS = {
        new App("PhotoCraft","Pc",0xff21bad7),
        new App("VectorCraft","Vc",0xff649ce3),
        new App("DesignCraft","Dc",0xffb77cbb),
        new App("EffectCraft","Ec",0xff927be0),
        new App("LightCraft","Lc",0xffe1a754),
        new App("FilmCraft","Fc",0xffe5847b),
        new App("WordCraft","Wc",0xff5c9ce4),
        new App("GridCraft","Gc",0xff55bb91),
        new App("PDFCraft","Pdf",0xffdc7d78),
        new App("DeckCraft","Dk",0xffdd7f8b),
        new App("CADCraft","Cc",0xff9c8bc9),
        new App("SoundCraft","Sc",0xff58b2be),
        new App("FigCraft","Fg",0xff93a7b7),

        // Community apps and their real Android application IDs from the v0.7.0 catalog.
        new App("SubCraft","Su",0xffff861a,"com.artcraft.subcraft","Aalzard/subcraft"),
        new App("SolidCraft","So",0xff46a1fb,"io.tangencylabs.solidcraft","tangency-labs/solidcraft"),
        new App("BIMCraft","BIM",0xff569d7e,"com.artcraft.bimcraft","IPedrax/BIMCraft"),
        new App("CapsuleCraft","Ca",0xff1aa9fb,"com.artcraft.capsulecraft","kostyk348/CapsuleCraft"),
        new App("DiagramCraft","Di",0xffffc93e,"com.artcraft.diagramcraft","baradhili/DiagramCraft"),
        new App("EarthCraft","Ea",0xff12d8d0,"com.artcraft.earthcraft","therichronicles/EarthCraft"),
        new App("HumanMotionCraft","Hm",0xfffa7b3d,"com.artcraft.humanmotioncraft","YalKouassi/HumanMotionCraft"),
        new App("MapCraft","Ma",0xfff89028,"com.artcraft.mapcraft","bearlikelion/MapCraft"),
        new App("NoteCraft","No",0xff9d28ff,"com.artcraft.notecraft","AlienTechSoftware/notecraft"),
        new App("PaintCraft","Pa",0xffff9219,"com.artcraft.paintcraft","replicraft/PaintCraft"),
        new App("PicassoSuite","Ps",0xff1aafff,"com.artcraft.picassosuite","fabox-os/Picasso-Suite"),
        new App("ProWave","Pw",0xff1ae6fc,"com.artcraft.prowave","fabox-os/Pro-Wave"),
        new App("RustGIS","Rg",0xffb84a2c,"org.rustgis.mobile","opengeos/RustGIS"),
        new App("TraceDraw","Td",0xff53c6ff,"dev.tracedraw.app","tracedraw/tracedraw"),
        new App("Transit","Tr",0xff4fbafc,"com.artcraft.transit","transit-audio/transit"),
        new App("Coiman IDE","Ci",0xff2f8cff,"com.artcraft.coimanide","ManuelCoimbra/coiman-ide"),
        new App("Keydeck","Kd",0xffc2306a,"app.bramble.keydeck","bramble-apps/bramble-office"),
        new App("Values","Va",0xff8e3a8a,"app.bramble.values","bramble-apps/bramble-office"),
        new App("Letters","Le",0xff5a7f3c,"app.bramble.letters","bramble-apps/bramble-office"),
        new App("ProCraft","Pr",0xffffa337,"io.github.artcraftandroid.procraft","artcraft-android/procraft"),
        new App("CapCraft","Cc",0xff191919,"io.github.artcraftandroid.capcraft","artcraft-android/capcraft-android"),
        new App("Concat","Co",0xff0568fd,"app.concat.editor","jub0t/Concat"),
        new App("ShapeCraft","Sh",0xff4d85fb,"com.jackharvest.shapecraft","jackharvest/shapecraft"),
        new App("PCBCraft","PCB",0xff188a44,"io.tangencylabs.pcbcraft","tangency-labs/pcbcraft"),
        new App("FieldCraft","Fi",0xff266ed7,"io.tangencylabs.fieldcraft","tangency-labs/fieldcraft"),
        new App("PaperCraft","Pa",0xffea4c89,"com.artcraft.papercraft","slyim/papercraft"),
        new App("Ferrite","Fe",0xff6e7885,"com.artcraft.ferrite","OlaProeis/Ferrite"),
        new App("PixelCraft","Px",0xff7952b3,"com.artcraft.pixelcraft","asad-albadi/PixelCraft")
    };

    static boolean shouldMatchSuiteRelease(App app) {
        return app != null && !app.community;
    }

    static final long MAX_APK_BYTES=2L*1024*1024*1024;
    static final class Release {
        final String version,tag,filename,apkUrl,checksumsUrl,notesUrl,digest;
        final long size;
        final boolean preview;
        Release(String version,String tag,String filename,String apkUrl,String checksumsUrl,String notesUrl,
                boolean preview,String digest,long size) {
            this.version=version;this.tag=tag;this.filename=filename;this.apkUrl=apkUrl;
            this.checksumsUrl=checksumsUrl;this.notesUrl=notesUrl;this.preview=preview;
            this.digest=digest;this.size=size;
        }
    }

    private static String assetDigest(JSONObject asset) {
        String value=asset.optString("digest","");
        return value.matches("sha256:[a-fA-F0-9]{64}")?value.substring(7).toLowerCase(Locale.ROOT):null;
    }

    private static boolean published(JSONObject item,boolean previews) {
        return !item.optBoolean("draft",true) && (previews || !item.optBoolean("prerelease",true));
    }

    /** Returns only an unambiguous, exact owner release. No older fallback on invalid metadata. */
    static Release parseRelease(App app,JSONObject item) throws Exception {
        String tag=item.optString("tag_name","");
        String version=app==null?ReleaseRules.launcherVersionForTag(tag):ReleaseRules.versionForTag(app.key,tag);
        if(version==null || item.optBoolean("draft",true))throw new IllegalStateException("Invalid release tag");
        JSONArray assets=item.optJSONArray("assets");
        if(assets==null)throw new IllegalStateException("Missing release assets");
        String filename=null,url=null,sums=null,digest=null;
        long size=0;
        int matches=0,sumMatches=0;
        for(int j=0;j<assets.length();j++) {
            JSONObject a=assets.getJSONObject(j);
            String name=a.optString("name",""),address=a.optString("browser_download_url","");
            boolean apk=app==null?ReleaseRules.isLauncherApkFor(version,name):
                ReleaseRules.isApkFor(app.name,app.key,version,name);
            if(!apk && !"SHA256SUMS.txt".equals(name))continue;
            if(!"uploaded".equals(a.optString("state")) || a.optLong("size",0)<=0
                    || !address.equals(DOWNLOAD_PREFIX+tag+"/"+name))
                throw new IllegalStateException("Unexpected release asset metadata");
            if(apk) {
                matches++;filename=name;url=address;digest=assetDigest(a);size=a.optLong("size",0);
            } else {sumMatches++;sums=address;}
        }
        if(matches!=1 || sumMatches!=1 || digest==null || size<=0 || size>MAX_APK_BYTES)
            throw new IllegalStateException("Missing or ambiguous APK, checksum, digest or size");
        return new Release(version,tag,filename,url,sums,
            "https://github.com/KosmosSG/artcraft-android/releases/tag/"+tag,
            item.optBoolean("prerelease",true),digest,size);
    }

    private static void consider(Map<String,JSONObject> newest,String key,String version,JSONObject item) {
        JSONObject previous=newest.get(key);
        if(previous==null || ReleaseRules.compareVersions(version,
                ReleaseRules.versionForTag(key,previous.optString("tag_name")))>0)newest.put(key,item);
    }

    private static Map<String,JSONObject> newestItems(boolean previews) throws Exception {
        Map<String,JSONObject> newest=new HashMap<>();
        for(int page=1;page<=5;page++) {
            JSONArray data=new JSONArray(getText(RELEASES+"?per_page=100&page="+page));
            for(int i=0;i<data.length();i++) {
                JSONObject item=data.getJSONObject(i);
                if(!published(item,previews))continue;
                String tag=item.optString("tag_name","");
                String launcher=ReleaseRules.launcherVersionForTag(tag);
                if(launcher!=null)consider(newest,"artcraft-launcher",launcher,item);
                for(App app:APPS) {
                    if(!shouldMatchSuiteRelease(app))continue;
                    String version=ReleaseRules.versionForTag(app.key,tag);
                    if(version!=null)consider(newest,app.key,version,item);
                }
            }
            if(data.length()<100)break;
        }
        return newest;
    }

    static Map<String,Release> fetch(boolean previews) throws Exception {
        Map<String,JSONObject> newest=newestItems(previews);
        Map<String,Release> result=new HashMap<>();
        for(App app:APPS) {
            JSONObject item=newest.get(app.key);
            if(item!=null && shouldMatchSuiteRelease(app)) {
                try {result.put(app.key,parseRelease(app,item));}
                catch(Exception invalid) {android.util.Log.w("ArtCraftCatalog","Rejected "+app.key,invalid);}
            }
        }
        return result;
    }

    static Release fetchLauncher(boolean previews) throws Exception {
        JSONObject item=newestItems(previews).get("artcraft-launcher");
        return item==null?null:parseRelease(null,item);
    }

    static Release fetchExact(App app,String tag,boolean previewAllowed) throws Exception {
        if(app!=null && !shouldMatchSuiteRelease(app))throw new IllegalArgumentException("Only owner-managed apps can be queued");
        String version=app==null?ReleaseRules.launcherVersionForTag(tag):ReleaseRules.versionForTag(app.key,tag);
        if(version==null)throw new IllegalArgumentException("Invalid queued release tag");
        JSONObject item=new JSONObject(getText(RELEASES+"/tags/"+tag));
        if(!tag.equals(item.optString("tag_name")) || !published(item,previewAllowed))
            throw new IllegalStateException("Selected release is no longer published in this channel");
        return parseRelease(app,item);
    }

    static boolean sameAsset(Release selected,Release current) {
        return selected.tag.equals(current.tag) && selected.filename.equals(current.filename)
            && selected.digest.equals(current.digest) && selected.size==current.size && selected.preview==current.preview;
    }

    static String parseChecksum(Release release,String sums) {
        Pattern sum=Pattern.compile("^([0-9a-fA-F]{64})\\s+\\*?(.+)$");
        String answer=null;
        for(String line:sums.split("\\R")) {
            Matcher match=sum.matcher(line.trim());
            if(!match.matches())continue;
            String name=match.group(2).trim();
            if(name.equals(release.filename) || name.equals("./"+release.filename)) {
                if(answer!=null)throw new IllegalStateException("Ambiguous SHA-256 entries");
                answer=match.group(1).toLowerCase(Locale.ROOT);
            }
        }
        if(answer==null || !answer.equals(release.digest))
            throw new IllegalStateException("Published checksum and GitHub asset digest do not match");
        return answer;
    }

    static String expectedSha256(Release release) throws Exception {
        return parseChecksum(release,getText(release.checksumsUrl));
    }

    private static boolean trustedHost(URL url) {
        String host=url.getHost().toLowerCase(Locale.ROOT);
        return "https".equals(url.getProtocol()) && url.getUserInfo()==null &&
            (url.getPort()==-1 || url.getPort()==443) &&
            (host.equals("api.github.com") || host.equals("github.com") ||
             host.equals("release-assets.githubusercontent.com") || host.equals("objects.githubusercontent.com"));
    }

    private static String getText(String address) throws Exception {
        URL url=new URL(address);
        for(int redirects=0;redirects<=4;redirects++) {
            if(!trustedHost(url))throw new IllegalArgumentException("Unexpected HTTPS release host");
            HttpURLConnection connection=(HttpURLConnection)url.openConnection();
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(7000);
            connection.setReadTimeout(12000);
            connection.setRequestProperty("Accept","application/vnd.github+json");
            connection.setRequestProperty("User-Agent","ArtCraft-Android-Launcher/0.1");
            try {
                int status=connection.getResponseCode();
                if(status==301||status==302||status==303||status==307||status==308) {
                    String location=connection.getHeaderField("Location");
                    if(location==null)throw new IllegalStateException("Missing redirect target");
                    url=new URL(url,location);
                    continue;
                }
                if(status!=200)throw new IllegalStateException("GitHub HTTP "+status);
                if(connection.getContentLengthLong()>8_000_000L)throw new IllegalStateException("Unexpectedly large response");
                try(InputStreamReader reader=new InputStreamReader(connection.getInputStream(),StandardCharsets.UTF_8)) {
                    StringBuilder out=new StringBuilder();
                    char[] buf=new char[8192];int n;
                    while((n=reader.read(buf))!=-1) {
                        if(Thread.currentThread().isInterrupted())throw new java.io.InterruptedIOException("Request cancelled");
                        if(out.length()+n>8_000_000)throw new IllegalStateException("Response exceeds size limit");
                        out.append(buf,0,n);
                    }
                    return out.toString();
                }
            } finally {connection.disconnect();}
        }
        throw new IllegalStateException("Too many release redirects");
    }
}
