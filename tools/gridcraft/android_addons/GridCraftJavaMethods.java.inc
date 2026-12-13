
    // GRIDCRAFT_ANDROID_ADDONS_V1 -- GridCraft-only SAF font library and read-only update bridge.
    // This fragment is inserted into the generated GridCraftActivity, never other Activities.
    private static final int GC_FONT_REQUEST = 0x7121;
    private static final int GC_FOLDER_REQUEST = 0x7122;
    private static final String GC_SETTINGS = "gridcraft_android_settings";
    private static final String GC_FONT_TREE = "artcraft_shared_font_tree";
    private final java.util.concurrent.ConcurrentLinkedQueue<String> gcEvents =
            new java.util.concurrent.ConcurrentLinkedQueue<>();
    private final java.util.concurrent.ExecutorService gcWorker =
            java.util.concurrent.Executors.newSingleThreadExecutor();
    private final java.util.concurrent.atomic.AtomicBoolean gcChecking =
            new java.util.concurrent.atomic.AtomicBoolean(false);

    public String gcPollResult() { return gcEvents.poll(); }

    private void gcSend(String kind, String status, String message) {
        try {
            org.json.JSONObject event = new org.json.JSONObject();
            event.put("kind", kind);
            event.put("state", status);
            event.put("message", message);
            gcEvents.offer(event.toString());
        } catch (org.json.JSONException error) {
            android.util.Log.w(TAG, "Cannot serialize GridCraft feature event", error);
        }
    }

    public void gcImportFont() {
        runOnUiThread(() -> {
            try {
                android.content.Intent intent = new android.content.Intent(android.content.Intent.ACTION_OPEN_DOCUMENT);
                intent.addCategory(android.content.Intent.CATEGORY_OPENABLE);
                intent.setType("*/*"); // MIME types vary across Android document providers.
                intent.addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION);
                startActivityForResult(intent, GC_FONT_REQUEST);
            } catch (Exception error) {
                gcSend("font", "error", "Font picker: " + error.getMessage());
            }
        });
    }

    public void gcSelectSharedFolder() {
        runOnUiThread(() -> {
            try {
                android.content.Intent intent = new android.content.Intent(android.content.Intent.ACTION_OPEN_DOCUMENT_TREE);
                intent.addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION |
                        android.content.Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION |
                        android.content.Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
                startActivityForResult(intent, GC_FOLDER_REQUEST);
            } catch (Exception error) {
                gcSend("folder", "error", "Folder picker: " + error.getMessage());
            }
        });
    }

    public void gcRefreshSharedFolder() {
        String tree = getSharedPreferences(GC_SETTINGS, MODE_PRIVATE).getString(GC_FONT_TREE, null);
        if (tree == null) {
            gcSend("folder", "error", "Select the shared ArtCraft font folder first");
            return;
        }
        gcWorker.execute(() -> gcScanShared(android.net.Uri.parse(tree)));
    }

    private boolean gcHandleActivityResult(int requestCode, int resultCode, android.content.Intent data) {
        if (requestCode != GC_FONT_REQUEST && requestCode != GC_FOLDER_REQUEST) return false;
        final String kind = requestCode == GC_FONT_REQUEST ? "font" : "folder";
        if (resultCode != RESULT_OK || data == null || data.getData() == null) {
            gcSend(kind, "cancelled", "Selection cancelled");
            return true;
        }
        android.net.Uri uri = data.getData();
        if (requestCode == GC_FOLDER_REQUEST) {
            try {
                int flags = data.getFlags() & android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION;
                if (flags == 0) throw new SecurityException("Folder read access was not granted");
                getContentResolver().takePersistableUriPermission(uri, flags);
                getSharedPreferences(GC_SETTINGS, MODE_PRIVATE).edit().putString(GC_FONT_TREE, uri.toString()).apply();
                gcWorker.execute(() -> gcScanShared(uri));
            } catch (Exception error) {
                gcSend(kind, "error", "Folder permission: " + error.getMessage());
            }
        } else {
            gcWorker.execute(() -> {
                try {
                    String filename = gcDisplayName(uri);
                    if (!gcHasFontExtension(filename)) throw new java.io.IOException("Select a .ttf or .otf font file");
                    java.io.File destination = new java.io.File(gcFontRoot(), "artcraft-imported");
                    if (!destination.isDirectory() && !destination.mkdirs()) throw new java.io.IOException("Cannot create font folder");
                    gcCopyFont(uri, new java.io.File(destination, gcHash(uri.toString()) + (filename.toLowerCase(java.util.Locale.ROOT).endsWith(".otf") ? ".otf" : ".ttf")));
                    gcSend("font", "ok", "Font file saved. Refreshing GridCraft catalog; check Detected font families for recognition.");
                } catch (Exception error) {
                    gcSend("font", "error", "Import failed: " + error.getMessage());
                }
            });
        }
        return true;
    }

    private java.io.File gcFontRoot() {
        // GridCraft's native font catalog scans $HOME/ArtCraft-Fonts.
        // The Android builder binds $HOME to getFilesDir()/home.
        // Do NOT use .local/share/fonts: that path is an Android SYSTEM font
        // symlink; writes there are not user fonts and may fail silently.
        return new java.io.File(getFilesDir(), "home/ArtCraft-Fonts");
    }

    private static boolean gcHasFontExtension(String name) {
        String lower = name.toLowerCase(java.util.Locale.ROOT);
        return lower.endsWith(".ttf") || lower.endsWith(".otf");
    }

    private String gcDisplayName(android.net.Uri uri) {
        try (android.database.Cursor cursor = getContentResolver().query(uri, null, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int index = cursor.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME);
                if (index >= 0) return cursor.getString(index);
            }
        } catch (Exception ignored) { }
        return uri.getLastPathSegment() == null ? "" : uri.getLastPathSegment();
    }

    private static String gcHash(String text) throws Exception {
        byte[] hash = java.security.MessageDigest.getInstance("SHA-256")
                .digest(text.getBytes(java.nio.charset.StandardCharsets.UTF_8));
        StringBuilder b = new StringBuilder();
        for (byte value : hash) b.append(String.format(java.util.Locale.ROOT, "%02x", value & 0xff));
        return b.toString();
    }

    private void gcCopyFont(android.net.Uri uri, java.io.File destination) throws Exception {
        gcCopyFont(uri, destination, new long[]{0});
    }

    // Count actual bytes streamed from SAF providers using 64-bit arithmetic.
    // A failed scan never replaces the prior shared-font snapshot.
    private void gcCopyFont(android.net.Uri uri, java.io.File destination, long[] scanBytes) throws Exception {
        java.io.File parent = destination.getParentFile();
        if (parent == null || (!parent.isDirectory() && !parent.mkdirs())) throw new java.io.IOException("Font storage unavailable");
        java.io.File temp = new java.io.File(parent, destination.getName() + ".part");
        long size = 0;
        try {
            try (java.io.InputStream in = getContentResolver().openInputStream(uri);
                 java.io.FileOutputStream out = new java.io.FileOutputStream(temp)) {
                if (in == null) throw new java.io.IOException("Font provider returned no data");
                byte[] buffer = new byte[64 * 1024];
                byte[] signature = new byte[4];
                int filled = 0, count;
                while ((count = in.read(buffer)) != -1) {
                    size += count;
                    if (size > 32L * 1024 * 1024) throw new java.io.IOException("Font exceeds 32 MB");
                    for (int i = 0; i < count && filled < 4; i++) signature[filled++] = buffer[i];
                    if (scanBytes[0] > 4L * 1024 * 1024 * 1024 - count) {
                        scanBytes[0] = 4L * 1024 * 1024 * 1024;
                        throw new java.io.IOException("Font scan reached the 4 GiB data budget");
                    }
                    scanBytes[0] += count;
                    out.write(buffer, 0, count);
                }
                if (size < 4) throw new java.io.IOException("Font is empty or truncated");
                boolean ttf = signature[0] == 0 && signature[1] == 1 && signature[2] == 0 && signature[3] == 0;
                boolean otf = signature[0] == 'O' && signature[1] == 'T' && signature[2] == 'T' && signature[3] == 'O';
                if (!ttf && !otf) throw new java.io.IOException("File is not a supported TTF/OTF font");
                out.getFD().sync();
            }
            if (destination.exists() && !destination.delete()) throw new java.io.IOException("Cannot replace imported font");
            if (!temp.renameTo(destination)) throw new java.io.IOException("Cannot finalize imported font");
        } finally {
            if (temp.exists() && !temp.delete()) android.util.Log.w(TAG, "Unable to delete temporary font");
        }
    }

    // Shared-font SAF scan: up to 5,000 files in up to 5,000 directories, while
    // retaining the independent 4 GiB aggregate byte budget. Never load font blobs into RAM.
    private static final int GC_MAX_SHARED_FONTS = 5000;
    private static final int GC_MAX_SHARED_DIRS = 5000;
    private void gcScanShared(android.net.Uri tree) {
        java.io.File root = gcFontRoot();
        java.io.File active = new java.io.File(root, "artcraft-shared");
        java.io.File staged = new java.io.File(root, "artcraft-shared-staging");
        java.io.File previous = new java.io.File(root, "artcraft-shared-previous");
        try {
            if (!root.isDirectory() && !root.mkdirs()) throw new java.io.IOException("Cannot create font directory");
            gcDeleteTree(staged);
            if (!staged.mkdirs()) throw new java.io.IOException("Cannot prepare font cache");
            java.util.ArrayDeque<String> pending = new java.util.ArrayDeque<>();
            pending.add(android.provider.DocumentsContract.getTreeDocumentId(tree));
            long[] scanBytes = {0};
            int dirs = 0, imported = 0;
            while (!pending.isEmpty() && dirs++ < GC_MAX_SHARED_DIRS && imported < GC_MAX_SHARED_FONTS && scanBytes[0] < 4L * 1024 * 1024 * 1024) {
                String documentId = pending.removeFirst();
                android.net.Uri children = android.provider.DocumentsContract.buildChildDocumentsUriUsingTree(tree, documentId);
                try (android.database.Cursor cursor = getContentResolver().query(children,
                        new String[] { android.provider.DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                                       android.provider.DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                                       android.provider.DocumentsContract.Document.COLUMN_MIME_TYPE },
                        null, null, null)) {
                    if (cursor == null) continue;
                    while (cursor.moveToNext() && imported < GC_MAX_SHARED_FONTS && scanBytes[0] < 4L * 1024 * 1024 * 1024) {
                        String id = cursor.getString(0), name = cursor.getString(1), mime = cursor.getString(2);
                        if (id == null || name == null) continue;
                        if (android.provider.DocumentsContract.Document.MIME_TYPE_DIR.equals(mime)) {
                            if (dirs + pending.size() < GC_MAX_SHARED_DIRS) pending.add(id);
                        } else if (gcHasFontExtension(name)) {
                            android.net.Uri child = android.provider.DocumentsContract.buildDocumentUriUsingTree(tree, id);
                            try {
                                gcCopyFont(child, new java.io.File(staged, gcHash(id) +
                                      (name.toLowerCase(java.util.Locale.ROOT).endsWith(".otf") ? ".otf" : ".ttf")), scanBytes);
                                imported++;
                            } catch (Exception badFont) {
                                android.util.Log.w(TAG, "Skipping unreadable/unsupported shared font", badFont);
                            }
                        }
                    }
                }
            }
            if (scanBytes[0] >= 4L * 1024 * 1024 * 1024)
                throw new java.io.IOException("4 GiB font scan budget reached; previous fonts preserved");
            gcDeleteTree(previous);
            boolean hadActive = active.exists();
            if (hadActive && !active.renameTo(previous)) throw new java.io.IOException("Cannot prepare existing shared font cache");
            if (!staged.renameTo(active)) {
                if (hadActive && !previous.renameTo(active)) android.util.Log.e(TAG, "Cannot restore old shared font cache");
                throw new java.io.IOException("Cannot finish shared font refresh");
            }
            gcDeleteTree(previous);
            gcSend("folder", "ok", imported + " shared font files saved. Refreshing GridCraft catalog; check Detected font families for recognition.");
        } catch (Exception error) {
            gcDeleteTree(staged);
            gcSend("folder", "error", "Shared font folder: " + error.getMessage());
        }
    }

    private static void gcDeleteTree(java.io.File file) {
        if (!file.exists()) return;
        if (file.isDirectory()) {
            java.io.File[] children = file.listFiles();
            if (children != null) for (java.io.File child : children) gcDeleteTree(child);
        }
        if (!file.delete()) android.util.Log.w(TAG, "Cannot delete GridCraft temporary file " + file.getName());
    }

    // Legacy GridCraft-only preference retained for compatibility; no bottom dock is displayed.
    public boolean gcToolsPanelVisible() {
        return getSharedPreferences(GC_SETTINGS, MODE_PRIVATE).getBoolean("bottom_tools_visible", false);
    }

    public void gcSetToolsPanelVisible(boolean visible) {
        getSharedPreferences(GC_SETTINGS, MODE_PRIVATE).edit()
                .putBoolean("bottom_tools_visible", visible).apply();
    }

    public boolean gcStartupChecksEnabled() {
        return getSharedPreferences(GC_SETTINGS, MODE_PRIVATE).getBoolean("startup_update", false);
    }

    public void gcSetStartupChecks(boolean enabled) {
        getSharedPreferences(GC_SETTINGS, MODE_PRIVATE).edit().putBoolean("startup_update", enabled).apply();
    }

    public String gcInstalledVersion() {
        try {
            String version = getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            return version != null ? version : "0.0.0";
        } catch (android.content.pm.PackageManager.NameNotFoundException error) { return "0.0.0"; }
    }

    public void gcStartIfEnabled() {
        if (gcStartupChecksEnabled()) gcCheckForUpdatesInternal(false);
    }

    private void gcUpdateToast(String message) {
        runOnUiThread(() -> {
            if (!isFinishing() && !isDestroyed())
                android.widget.Toast.makeText(this, message, android.widget.Toast.LENGTH_LONG).show();
        });
    }

    private final java.util.concurrent.atomic.AtomicBoolean gcManualUpdateFeedback = new java.util.concurrent.atomic.AtomicBoolean(false);
    public void gcCheckForUpdates() { gcCheckForUpdatesInternal(true); }
    private synchronized void gcCheckForUpdatesInternal(boolean manual) {
        if (manual) {
            gcManualUpdateFeedback.set(true);
            gcUpdateToast("Checking for updates…");
        }
        if (!gcChecking.compareAndSet(false, true)) return;
        gcEligibleUpdateApkUrl = null;
        gcEligibleUpdateDigest = null;
        gcWorker.execute(() -> {
            java.net.HttpURLConnection connection = null;
            try {
                java.net.URL url = new java.net.URL("https://api.github.com/repos/KosmosSG/artcraft-android/releases?per_page=100");
                connection = (java.net.HttpURLConnection) url.openConnection();
                connection.setConnectTimeout(10000);
                connection.setReadTimeout(12000);
                connection.setRequestProperty("Accept", "application/vnd.github+json");
                connection.setRequestProperty("User-Agent", "GridCraft-Android-UpdateCheck");
                if (connection.getResponseCode() != 200) throw new java.io.IOException("GitHub returned " + connection.getResponseCode());
                java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
                try (java.io.InputStream input = connection.getInputStream()) {
                    byte[] buffer = new byte[8192]; int n;
                    while ((n = input.read(buffer)) != -1) {
                        if (bytes.size() + n > 8 * 1024 * 1024) throw new java.io.IOException("Release list exceeds safe size");
                        bytes.write(buffer, 0, n);
                    }
                }
                org.json.JSONArray releases = new org.json.JSONArray(bytes.toString("UTF-8"));
                String bestVersion = null, bestUrl = null, bestApk = null, bestDigest = null, bestNotes = "";
                for (int i = 0; i < releases.length(); i++) {
                    org.json.JSONObject release = releases.optJSONObject(i);
                    if (release == null || release.optBoolean("draft") || release.optBoolean("prerelease")) continue;
                    String tag = release.optString("tag_name");
                    if (!tag.matches("gridcraft-v[0-9]+\\.[0-9]+\\.[0-9]+-android\\.[0-9]+")) continue;
                    String version = tag.substring("gridcraft-v".length());
                    // Only real, published and downloadable GridCraft APKs are updates.
                    // A draft, a tag-only release, or another app's APK is not.
                    org.json.JSONArray assets = release.optJSONArray("assets");
                    String releaseApk = null, releaseDigest = null;
                    if (assets != null) for (int ai = 0; ai < assets.length(); ai++) {
                        org.json.JSONObject asset = assets.optJSONObject(ai);
                        if (asset == null) continue;
                        String name = asset.optString("name");
                        // Only version-matching signed ARM64 assets, not other app assets.
                        if (!name.matches("GridCraft-v" + java.util.regex.Pattern.quote(version) + "-.*arm64-v8a.*\\.apk") ||
                                name.toUpperCase(java.util.Locale.ROOT).contains("UNSIGNED") ||
                                !"uploaded".equals(asset.optString("state")) ||
                                asset.optLong("size", 0) < 1024 * 1024) continue;
                        String apk = asset.optString("browser_download_url");
                        if (!apk.matches("https://github\\.com/KosmosSG/artcraft-android/releases/download/gridcraft-v[0-9]+\\.[0-9]+\\.[0-9]+-android\\.[0-9]+/[A-Za-z0-9._%-]+\\.apk")) continue;
                        releaseApk = apk;
                        releaseDigest = asset.optString("digest");
                        break;
                    }
                    if (releaseApk == null) continue;
                    String page = release.optString("html_url");
                    if (!page.startsWith("https://github.com/KosmosSG/artcraft-android/releases/tag/gridcraft-v")) continue;
                    if (bestVersion == null || gcCompareVersion(version, bestVersion) > 0) {
                        bestVersion = version;
                        bestUrl = page;
                        bestApk = releaseApk;
                        bestDigest = releaseDigest;
                        String notes = release.optString("body", "").trim();
                        bestNotes = notes.substring(0, Math.min(notes.length(), 1200));
                    }
                }
                String installed = gcInstalledVersion();
                org.json.JSONObject result = new org.json.JSONObject();
                result.put("kind", "update");
                result.put("installed", installed);
                if (bestVersion == null) {
                    result.put("state", "no_release");
                    result.put("message", "No public GridCraft Android release found yet.");
                } else {
                    result.put("latest", bestVersion);
                    result.put("url", bestUrl);
                    boolean newer = gcCompareVersion(bestVersion, installed.endsWith("-test") ? installed.substring(0, installed.length() - 5) : installed) > 0;
                    boolean compatiblePackage = getPackageName().equals("com.artcraft.gridcraft");
                    if (newer && compatiblePackage) {
                        gcEligibleUpdateApkUrl = bestApk;
                        gcEligibleUpdateDigest = bestDigest;
                    }
                    result.put("can_install", newer && compatiblePackage);
                    result.put("state", newer ? (compatiblePackage ? "update_available" : "candidate_only") : "up_to_date");
                    result.put("message", newer
                            ? (compatiblePackage ? "GridCraft " + bestVersion + " ready to download and install."
                                 : "New production release found; this separate test app cannot replace the production package.")
                            : "GridCraft Android is up to date (" + installed + ").");
                }
                gcEvents.offer(result.toString());
                gcShowUpdateResult(result, bestNotes, gcManualUpdateFeedback.getAndSet(false));
            } catch (Exception error) {
                String message = "Could not check GitHub releases: " + error.getMessage();
                gcSend("update", "error", message);
                if (gcManualUpdateFeedback.getAndSet(false)) gcUpdateToast(message);
            } finally {
                if (connection != null) connection.disconnect();
                synchronized (this) {
                    if (gcManualUpdateFeedback.getAndSet(false)) gcUpdateToast("Update check completed. See App Updates for the result.");
                    gcChecking.set(false);
                }
            }
        });
    }

    private void gcShowUpdateResult(org.json.JSONObject result, String notes, boolean manual) {
        final String state = result.optString("state");
        final String version = result.optString("latest");
        final String installed = result.optString("installed");
        if (!"update_available".equals(state)) {
            if (manual) gcUpdateToast(result.optString("message"));
            return;
        }
        if (!manual && version.equals(getSharedPreferences(GC_SETTINGS, MODE_PRIVATE).getString("skipped_update", ""))) return;
        runOnUiThread(() -> {
            if (isFinishing() || isDestroyed()) return;
            String line = System.lineSeparator();
            new android.app.AlertDialog.Builder(this, android.app.AlertDialog.THEME_DEVICE_DEFAULT_DARK)
                    .setTitle("GridCraft " + version + " is available")
                    .setMessage("You have " + installed + "." + line + line + notes + line + line
                            + "Download and install it now? Save your work first: GridCraft closes to update.")
                    .setPositiveButton("Install", (dialog, which) -> gcDownloadAndInstallUpdate())
                    .setNegativeButton("Later", null)
                    .setNeutralButton("Skip this version", (dialog, which) -> getSharedPreferences(GC_SETTINGS, MODE_PRIVATE)
                            .edit().putString("skipped_update", version).apply())
                    .show();
        });
    }

    private static int gcCompareVersion(String first, String second) {
        // Explicit numeric fields prevent lexicographic 0.10 versus 0.9 mistakes.
        String[] a = first.replace("-android.", ".").split("\\.");
        String[] b = second.replace("-android.", ".").split("\\.");
        for (int i = 0; i < 4; i++) {
            int x = gcVersionPart(a, i), y = gcVersionPart(b, i);
            if (x != y) return Integer.compare(x, y);
        }
        return 0;
    }

    private static int gcVersionPart(String[] parts, int i) {
        try { return i < parts.length ? Integer.parseInt(parts[i]) : 0; }
        catch (NumberFormatException ignored) { return 0; }
    }

    public void gcOpenUpdatePage(String target) {
        if (target == null || !target.matches("https://github\\.com/KosmosSG/artcraft-android/releases/tag/gridcraft-v[0-9]+\\.[0-9]+\\.[0-9]+-android\\.[0-9]+")) return;
        runOnUiThread(() -> {
            try { startActivity(new android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(target))); }
            catch (Exception error) { gcSend("update", "error", "Cannot open release page: " + error.getMessage()); }
        });
    }
    // GRIDCRAFT_PHOTO_WHEEL_V1: only pen-owned keys are captured.
    // Physical keyboard, touch, IME and normal trackpad keys stay untouched.
    private volatile boolean gcStylusWheelEnabled;
    private final java.util.concurrent.ConcurrentLinkedQueue<String> gcStylusWheelKeys =
            new java.util.concurrent.ConcurrentLinkedQueue<>();
    private long gcWheelLastSingle, gcWheelLastDouble;
    // Retain only the newest pen hover sample. No allocation queue growth,
    // cursor takeover, or synthetic clicks in the underlying worksheet.
    private final java.util.concurrent.atomic.AtomicReference<String> gcWheelHover =
            new java.util.concurrent.atomic.AtomicReference<>();
    // GC_STYLUS_CONTACT_CURSOR_V1. Contact is a fallback for the visible
    // cursor; hover is tracked independently. Ordinary fingers are excluded.
    private final java.util.concurrent.atomic.AtomicReference<String> gcWheelContact =
            new java.util.concurrent.atomic.AtomicReference<>();
    public String gcStylusWheelPollContact() {
        return gcWheelContact.getAndSet(null);
    }
    private void gcObserveStylusContact(android.view.MotionEvent event) {
        if (!gcStylusWheelEnabled || event == null || event.getPointerCount() == 0)
            return;
        final int action = event.getActionMasked();
        final int tool = event.getToolType(event.getActionIndex());
        final boolean pen = tool == android.view.MotionEvent.TOOL_TYPE_STYLUS
                || tool == android.view.MotionEvent.TOOL_TYPE_ERASER
                || (event.getSource() & android.view.InputDevice.SOURCE_STYLUS)
                   == android.view.InputDevice.SOURCE_STYLUS;
        if (!pen) return;
        if (action == android.view.MotionEvent.ACTION_CANCEL
                || action == android.view.MotionEvent.ACTION_UP
                || action == android.view.MotionEvent.ACTION_POINTER_UP) {
            gcWheelContact.set("U");
            return;
        }
        if (action == android.view.MotionEvent.ACTION_DOWN
                || action == android.view.MotionEvent.ACTION_POINTER_DOWN
                || action == android.view.MotionEvent.ACTION_MOVE) {
            android.view.Window window = getWindow();
            android.view.View decor = window != null ? window.getDecorView() : null;
            int[] screenOrigin = {0, 0};
            if (decor != null) decor.getLocationOnScreen(screenOrigin);
            final float x = event.getRawX() - screenOrigin[0];
            final float y = event.getRawY() - screenOrigin[1];
            if (Float.isFinite(x) && Float.isFinite(y)) {
                gcWheelContact.set("D:" + Float.toString(x) + "," + Float.toString(y));
            }
        }
    }
    @Override public boolean dispatchTouchEvent(android.view.MotionEvent event) {
        gcObserveEdgeTouch(event);
        gcObserveStylusContact(event);
        // Always forward to GameActivity; never steal stylus drawing or
        // touch / trackpad input from the spreadsheet.
        return super.dispatchTouchEvent(event);
    }
    @Override public boolean onTouchEvent(android.view.MotionEvent event) {
        gcObserveStylusContact(event);
        return super.onTouchEvent(event);
    }
    private volatile long gcHoverLastScan = 0L;
    public String gcStylusWheelPollHover() {
        // GameActivity may replace/recreate the native SurfaceView. Refresh
        // its passive hover listener periodically, not once at start-up.
        final long now = android.os.SystemClock.uptimeMillis();
        if (gcStylusWheelEnabled && now-gcHoverLastScan > 2500L) {
            gcHoverLastScan = now;
            gcInstallPassiveHoverObservers();
        }
        return gcWheelHover.getAndSet(null);
    }
    // GC_STYLUS_HOVER_V2: accept HONOR Magic-Pencil stylus tool OR stylus
    // input-source flags. Some hover frames arrive as TOOL_TYPE_UNKNOWN,
    // particularly near the digitizer's hover-distance boundary.
    // Only queue a 2D hover position. Never synthesize a touch, click, key
    // or consume an event that the underlying editor should still receive.
    private void gcObserveStylusHover(android.view.MotionEvent event) {
        if (!gcStylusWheelEnabled || event == null || event.getPointerCount() == 0) return;
        final int action = event.getActionMasked();
        final int tool = event.getToolType(event.getActionIndex());
        final boolean pen = tool == android.view.MotionEvent.TOOL_TYPE_STYLUS
                || tool == android.view.MotionEvent.TOOL_TYPE_ERASER
                || (event.getSource() & android.view.InputDevice.SOURCE_STYLUS)
                   == android.view.InputDevice.SOURCE_STYLUS;
        // HONOR can report an unknown tool near the hover boundary. Only
        // accept that fallback for the explicitly identified Magic-Pencil.
        final android.view.InputDevice device = event.getDevice();
        final boolean unknownPen = tool == android.view.MotionEvent.TOOL_TYPE_UNKNOWN
                && device != null && device.getName() != null
                && device.getName().contains("Magic-Pencil");
        if (!pen && !unknownPen) return;
        if (action == android.view.MotionEvent.ACTION_HOVER_EXIT) {
            gcWheelHover.set("E");
        } else if (action == android.view.MotionEvent.ACTION_HOVER_MOVE
                || action == android.view.MotionEvent.ACTION_HOVER_ENTER) {
            // GC_STYLUS_HOVER_V3: Raw screen pixels are stable regardless of
            // which GameActivity child View delivers a hover event. The old
            // event.getX/getY values were child-relative and could highlight
            // the wrong wheel slot or miss it entirely.
            android.view.Window window = getWindow();
            android.view.View decor = window != null ? window.getDecorView() : null;
            int[] windowOrigin = {0,0};
            if (decor != null) decor.getLocationOnScreen(windowOrigin);
            final float x = event.getRawX() - windowOrigin[0];
            final float y = event.getRawY() - windowOrigin[1];
            if (Float.isFinite(x) && Float.isFinite(y)) {
                gcWheelHover.set("M:" + Float.toString(x) + "," + Float.toString(y));
            }
        }
    }

    // GameActivity's native SurfaceView may own hover directly, bypassing the
    // Activity generic-motion callbacks. Observe the actual native surface too.
    // Never return true: the original GameActivity/winit path must continue.
    private final java.util.Set<android.view.View> gcHoverInstalled =
            java.util.Collections.newSetFromMap(
                    new java.util.WeakHashMap<android.view.View, Boolean>());
    private final android.view.View.OnHoverListener gcWheelPassiveHoverListener =
            (view, event) -> {
                gcObserveStylusHover(event);
                return false;
            };
    private void gcAttachPassiveHover(android.view.View view) {
        if (view == null) return;
        if (!gcHoverInstalled.contains(view)) {
            view.setOnHoverListener(gcWheelPassiveHoverListener);
            gcHoverInstalled.add(view);
        }
        // GridCraft runs in GameActivity. Its native view is often nested
        // beneath a FrameLayout/SurfaceView rather than attached to the root.
        // Recurse into the actual visible descendants without stealing events.
        if (view instanceof android.view.ViewGroup) {
            android.view.ViewGroup group = (android.view.ViewGroup) view;
            for (int i=0; i<group.getChildCount(); i++) {
                gcAttachPassiveHover(group.getChildAt(i));
            }
        }
    }
    private void gcInstallPassiveHoverObservers() {
        if (!gcStylusWheelEnabled) return;
        runOnUiThread(() -> {
            try {
                android.view.Window window = getWindow();
                if (window == null) return;
                android.view.View decor = window.getDecorView();
                gcAttachPassiveHover(decor);
            } catch (RuntimeException error) {
                android.util.Log.w("GridCraftWheel",
                    "Passive stylus-hover listener unavailable", error);
            }
        });
    }
    @Override public boolean dispatchGenericMotionEvent(android.view.MotionEvent event) {
        gcObserveStylusHover(event);
        // Preserve NativeActivity/winit hover, touch, and trackpad delivery.
        return super.dispatchGenericMotionEvent(event);
    }
    @Override public boolean onGenericMotionEvent(android.view.MotionEvent event) {
        // Fallback for Android paths that invoke the Activity callback instead
        // of forwarding hover through dispatchGenericMotionEvent.
        gcObserveStylusHover(event);
        return super.onGenericMotionEvent(event);
    }

    public void gcStylusWheelSetEnabled(boolean value) {
        gcStylusWheelEnabled = value;
        gcStylusWheelKeys.clear();
        gcWheelHover.set(null);
        gcWheelContact.set(null);
        if (value) {
            gcHoverLastScan = android.os.SystemClock.uptimeMillis();
            gcInstallPassiveHoverObservers();
        }
    }
    public String gcStylusWheelPoll() { return gcStylusWheelKeys.poll(); }
    public boolean gcStylusWheelIntercept(android.view.KeyEvent event) {
        if (!gcStylusWheelEnabled || event == null) return false;
        final android.view.InputDevice source = android.view.InputDevice.getDevice(event.getDeviceId());
        if (source == null || source.getName() == null
                || !source.getName().contains("Magic-Pencil")) return false;
        final int code = event.getKeyCode();
        if (code != android.view.KeyEvent.KEYCODE_DPAD_DOWN
                && code != android.view.KeyEvent.KEYCODE_DPAD_UP) return false;
        if (event.getAction() == android.view.KeyEvent.ACTION_UP && event.getRepeatCount() == 0) {
            final long now = android.os.SystemClock.uptimeMillis();
            final boolean doublePress = code == android.view.KeyEvent.KEYCODE_DPAD_UP;
            final long last = doublePress ? gcWheelLastDouble : gcWheelLastSingle;
            if (now - last >= 650 && gcStylusWheelKeys.size() < 12) {
                gcStylusWheelKeys.offer(doublePress ? "D" : "S");
                if (doublePress) gcWheelLastDouble = now;
                else gcWheelLastSingle = now;
            }
        }
        return true;
    }

    private final java.util.concurrent.atomic.AtomicInteger gcDialogAction = new java.util.concurrent.atomic.AtomicInteger();
    private volatile boolean gcDialogActive;
    private final java.util.HashSet<Integer> gcDialogKeys = new java.util.HashSet<>();
    public int gcUnsavedDialog(boolean active) {
        boolean justOpened = active && !gcDialogActive;
        gcDialogActive = active;
        if (justOpened) {
            // Restore hardware keyboard focus on each modal opening, as in
            // the device-tested WordCraft/DeckCraft confirmation dialog.
            runOnUiThread(() -> {
                android.view.Window window = getWindow();
                if (window != null && window.getDecorView() != null) {
                    window.getDecorView().setFocusableInTouchMode(true);
                    window.getDecorView().requestFocus();
                }
            });
            android.util.Log.i("GridCraftDCS", "modal_focus_requested");
        }
        // Never drain queued D/C/S when closing the dialog.
        if (!active) return 0;
        return gcDialogAction.getAndSet(0);
    }
    // GC_ANDROID_CTRL_Q_V1: capture from both Activity and hidden IME host.
    // Never force finish(): SheetApp.request_quit owns the Save/D/C flow.
    private final java.util.concurrent.atomic.AtomicBoolean gcQuitPending =
            new java.util.concurrent.atomic.AtomicBoolean();
    public boolean gcTakeQuitShortcut() { return gcQuitPending.getAndSet(false); }
    public boolean gcHandleQuitShortcut(android.view.KeyEvent event) {
        if (event == null || gcDialogActive || event.getKeyCode() != android.view.KeyEvent.KEYCODE_Q
                || !event.isCtrlPressed() || event.isShiftPressed()
                || event.isAltPressed() || event.isMetaPressed()) return false;
        if (event.getAction() == android.view.KeyEvent.ACTION_DOWN
                && event.getRepeatCount() == 0) gcQuitPending.set(true);
        return true; // consume both down/up and prevent 'q' from entering a cell
    }

    // GC_ANDROID_SAVE_AS_SHORTCUT_V1: Ctrl+Shift+S is a separate,
    // one-shot command. Never intercept unmodified S or the modal D/C/S keys.
    // Activity and IME host can both observe one key: the atomic latch coalesces it.
    // GC_ANDROID_CTRL_Z_V1 — one physical chord, exactly one workbook Undo.
    // IME and Activity routes can both see one KeyEvent; latch key-down once,
    // consume paired key-up and never leak literal 'z' into the active cell.
    private final java.util.concurrent.atomic.AtomicBoolean gcUndoPending =
            new java.util.concurrent.atomic.AtomicBoolean();
    private final java.util.concurrent.atomic.AtomicBoolean gcUndoChordHeld =
            new java.util.concurrent.atomic.AtomicBoolean();
    public boolean gcTakeUndoShortcut() { return gcUndoPending.getAndSet(false); }
    public boolean gcHandleUndoShortcut(android.view.KeyEvent event) {
        if (event == null || event.getKeyCode() != android.view.KeyEvent.KEYCODE_Z) return false;
        if (event.getAction() == android.view.KeyEvent.ACTION_UP) {
            return gcUndoChordHeld.getAndSet(false) || (event.isCtrlPressed()
                && !event.isShiftPressed() && !event.isAltPressed() && !event.isMetaPressed());
        }
        if (gcDialogActive || !event.isCtrlPressed() || event.isShiftPressed()
                || event.isAltPressed() || event.isMetaPressed()) return false;
        if (event.getAction() == android.view.KeyEvent.ACTION_DOWN) {
            if (event.getRepeatCount() == 0 &&
                    gcUndoChordHeld.compareAndSet(false, true)) gcUndoPending.set(true);
            return true;
        }
        return false;
    }

    private final java.util.concurrent.atomic.AtomicBoolean gcSaveAsPending =
            new java.util.concurrent.atomic.AtomicBoolean();
    public boolean gcTakeSaveAsShortcut() { return gcSaveAsPending.getAndSet(false); }
    public boolean gcHandleSaveAsShortcut(android.view.KeyEvent event) {
        if (event == null || gcDialogActive
                || event.getKeyCode() != android.view.KeyEvent.KEYCODE_S
                || !event.isCtrlPressed() || !event.isShiftPressed()
                || event.isAltPressed() || event.isMetaPressed()) return false;
        if (event.getAction() == android.view.KeyEvent.ACTION_DOWN
                && event.getRepeatCount() == 0) gcSaveAsPending.set(true);
        return true; // consume down/up; never enter a literal S in a worksheet
    }

    private final java.util.concurrent.atomic.AtomicBoolean gcClosePending = new java.util.concurrent.atomic.AtomicBoolean();
    public boolean gcTakeCloseShortcut() { return gcClosePending.getAndSet(false); }
    private final java.util.concurrent.atomic.AtomicBoolean gcEscapePending = new java.util.concurrent.atomic.AtomicBoolean();
    // GC_ANDROID_ESCAPE_NOT_BACK_V2
    public boolean gcEditorEscape(boolean active) {
        return gcEscapePending.getAndSet(false);
    }
    public boolean gcHandleEscape(android.view.KeyEvent event) {
        if (event == null) return false;
        int code = event.getKeyCode();
        // OEM keyboards may remap Escape to BACK with another scan code.
        android.view.InputDevice device = event.getDevice();
        boolean mappedEscape = code == android.view.KeyEvent.KEYCODE_BACK
                && (event.getScanCode() == 1
                    || (device != null && device.isExternal()));
        if (code != android.view.KeyEvent.KEYCODE_ESCAPE && !mappedEscape) return false;
        gcLastHardwareEscape = android.os.SystemClock.uptimeMillis();
        gcBackGesture.reset();
        gcEdgeTouch.reset();
        if (event.getAction() == android.view.KeyEvent.ACTION_DOWN
                && event.getRepeatCount() == 0 && event.hasNoModifiers()) {
            gcEscapePending.set(true);
        }
        return true; // consume both down and up, never trigger system Back
    }
    // GC_SYSTEM_BACK_MINIMIZE_V1 / GC_EDGE_FALLBACK_V4:
    // Never background for an unqualified key or bare Back callback.
    private android.window.OnBackInvokedCallback gcSystemBackCallback;
    private volatile long gcLastHardwareEscape = -10000L;
    private final GcBackGesture gcBackGesture = new GcBackGesture();
    private final GcEdgeTouch gcEdgeTouch = new GcEdgeTouch();

    private static final class GcBackGesture {
        private boolean physical;
        private int edge = -1;
        synchronized void reset() { physical = false; edge = -1; }
        synchronized void start(int swipeEdge, float x, float y, float width, float height, float band) {
            reset();
            if ((swipeEdge == 0 || swipeEdge == 1) && Float.isFinite(x) && Float.isFinite(y)
                    && y > 0 && y < height && x >= 0 && x <= width
                    && (swipeEdge == 0 ? x <= band : x >= width - band)) {
                edge = swipeEdge;
                physical = true;
            }
        }
        synchronized void progress(int swipeEdge, float x, float y, float progress,
                float width, float height, float band) {
            // Some OEMs keep touchX fixed or omit onBackStarted entirely.
            if (!physical && Float.isFinite(progress) && progress > 0) {
                start(swipeEdge, x, y, width, height, band);
            }
        }
        synchronized boolean commit() {
            boolean accepted = physical && edge >= 0;
            reset();
            return accepted;
        }
    }

    // Passive single-finger evidence for OEMs that omit predictive Back progress.
    // A raw gesture is only used together with a committed OS Back callback.
    private static final class GcEdgeTouch {
        private int edge = -1;
        private float x0, y0;
        private long downAt, evidenceAt = -1;
        synchronized void reset() { edge = -1; evidenceAt = -1; }
        synchronized void down(float x, float y, float width, float band, long now) {
            reset();
            if (!Float.isFinite(x) || !Float.isFinite(y)) return;
            if (x >= 0 && x <= band) edge = 0;
            else if (x <= width && x >= width - band) edge = 1;
            if (edge >= 0) { x0 = x; y0 = y; downAt = now; }
        }
        synchronized void motion(float x, float y, float slop, long now) {
            if (edge < 0 || now - downAt > 1600 || !Float.isFinite(x) || !Float.isFinite(y)) {
                reset(); return;
            }
            float inward = edge == 0 ? x - x0 : x0 - x;
            float vertical = Math.abs(y - y0);
            if (vertical > slop * 3 && vertical > inward) { reset(); return; }
            if (inward >= slop && inward >= vertical * 1.4f) evidenceAt = now;
        }
        synchronized void end(boolean systemCancel, long now) {
            // The OS may cancel delivery immediately at its own gesture slop.
            // A fresh edge down followed by CANCEL is accepted only if the OS
            // also commits Back. A normal tap/up never manufactures evidence.
            if (systemCancel && edge >= 0 && now - downAt <= 1600) evidenceAt = now;
            edge = -1;
        }
        synchronized boolean take(long now) {
            boolean accepted = evidenceAt >= 0 && now >= evidenceAt && now - evidenceAt <= 1000;
            reset();
            return accepted;
        }
    }

    private void gcObserveEdgeTouch(android.view.MotionEvent event) {
        if (event == null) return;
        int action = event.getActionMasked();
        if (action == android.view.MotionEvent.ACTION_CANCEL) {
            gcEdgeTouch.end(true, android.os.SystemClock.uptimeMillis()); return;
        }
        if (event.getPointerCount() != 1
                || event.getToolType(0) != android.view.MotionEvent.TOOL_TYPE_FINGER
                || !event.isFromSource(android.view.InputDevice.SOURCE_TOUCHSCREEN)) {
            gcEdgeTouch.reset(); return;
        }
        android.view.View decor = getWindow().getDecorView();
        float density = getResources().getDisplayMetrics().density;
        long now = android.os.SystemClock.uptimeMillis();
        int[] origin = {0, 0};
        decor.getLocationOnScreen(origin);
        float x = event.getRawX() - origin[0], y = event.getRawY() - origin[1];
        if (action == android.view.MotionEvent.ACTION_DOWN) {
            gcEdgeTouch.down(x, y, decor.getWidth(), 24f * density, now);
        } else if (action == android.view.MotionEvent.ACTION_MOVE) {
            gcEdgeTouch.motion(x, y, 8f * density, now);
        } else if (action == android.view.MotionEvent.ACTION_UP) {
            gcEdgeTouch.motion(x, y, 8f * density, now);
            gcEdgeTouch.end(false, now);
        }
    }

    private void gcCommitSystemBack() {
        long now = android.os.SystemClock.uptimeMillis();
        boolean predictive = gcBackGesture.commit();
        boolean touch = gcEdgeTouch.take(now);
        // Only actual touch evidence can authorize backgrounding.
        if (now - gcLastHardwareEscape > 350L && (predictive || touch)) {
            android.util.Log.d(TAG, "GridCraft Back: confirmed finger edge gesture");
            gcMinimizeForSystemBack();
        } else {
            if (now - gcLastHardwareEscape > 350L) gcEscapePending.set(true);
            android.util.Log.d(TAG, "GridCraft Back: no confirmed edge swipe; task retained");
        }
    }

    private void gcInstallSystemBackMinimize() {
        if (gcSystemBackCallback != null) return;
        if (android.os.Build.VERSION.SDK_INT >= 34) {
            gcSystemBackCallback = new android.window.OnBackAnimationCallback() {
                @Override public void onBackStarted(android.window.BackEvent event) {
                    android.view.View decor = getWindow().getDecorView();
                    gcBackGesture.start(event.getSwipeEdge(), event.getTouchX(), event.getTouchY(),
                            decor.getWidth(), decor.getHeight(),
                            96f * getResources().getDisplayMetrics().density);
                }
                @Override public void onBackProgressed(android.window.BackEvent event) {
                    android.view.View decor = getWindow().getDecorView();
                    gcBackGesture.progress(event.getSwipeEdge(), event.getTouchX(), event.getTouchY(),
                            event.getProgress(), decor.getWidth(), decor.getHeight(),
                            96f * getResources().getDisplayMetrics().density);
                }
                @Override public void onBackCancelled() {
                    gcBackGesture.reset();
                    gcEdgeTouch.reset();
                }
                @Override public void onBackInvoked() { gcCommitSystemBack(); }
            };
        } else if (android.os.Build.VERSION.SDK_INT >= 33) {
            gcSystemBackCallback = this::gcCommitSystemBack;
        }
        if (android.os.Build.VERSION.SDK_INT >= 33 && gcSystemBackCallback != null) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, gcSystemBackCallback);
        }
    }

    // QWEA0 LightSourceController adapted to a single native GameActivity.
    // Only active lenses renew this short lease. All registration runs on the UI thread.
    private volatile long gcLensUntil;
    private volatile int gcLensVector = (8660 << 16) | 5000;
    private android.hardware.SensorManager gcLensManager;
    private final android.os.Handler gcLensHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private final android.hardware.SensorEventListener gcTilt = new android.hardware.SensorEventListener() {
        float x = .866f, y = .5f;
        public void onAccuracyChanged(android.hardware.Sensor sensor,int accuracy) {}
        public void onSensorChanged(android.hardware.SensorEvent event) {
            float a=event.values[0], b=event.values[1], u=a, v=b;
            switch (getWindowManager().getDefaultDisplay().getRotation()) {
                case android.view.Surface.ROTATION_90: u=-b; v=a; break;
                case android.view.Surface.ROTATION_180: u=-a; v=-b; break;
                case android.view.Surface.ROTATION_270: u=b; v=-a; break;
            }
            float len=(float)Math.hypot(u,v);
            float tilt=len>.5f ? Math.min(1f,len/android.hardware.SensorManager.GRAVITY_EARTH) : 0f;
            float tx=.866f*(1f-tilt)-tilt*u/Math.max(.5f,len);
            float ty=.5f*(1f-tilt)+tilt*v/Math.max(.5f,len);
            float norm=(float)Math.hypot(tx,ty);
            if (!(norm>.0001f)) return;
            x+=.14f*(tx/norm-x); y+=.14f*(ty/norm-y);
            norm=(float)Math.hypot(x,y);
            x/=norm; y/=norm;
            gcLensVector=(Math.round(x*10000f)<<16)|(Math.round(y*10000f)&65535);
        }
    };
    private void gcStopLens() {
        gcLensHandler.removeCallbacks(gcLensLease);
        if (gcLensManager!=null) gcLensManager.unregisterListener(gcTilt);
        gcLensManager=null;
    }
    private final Runnable gcLensLease = new Runnable() {
        public void run() {
            if (isDestroyed() || isFinishing() || !hasWindowFocus() ||
                android.os.SystemClock.uptimeMillis()>=gcLensUntil) { gcStopLens(); return; }
            if (gcLensManager==null) {
                android.hardware.SensorManager sm=(android.hardware.SensorManager)getSystemService(android.content.Context.SENSOR_SERVICE);
                if (sm==null) return;
                android.hardware.Sensor sensor=sm.getDefaultSensor(android.hardware.Sensor.TYPE_GRAVITY);
                if(sensor==null) sensor=sm.getDefaultSensor(android.hardware.Sensor.TYPE_ACCELEROMETER);
                if(sensor==null || !sm.registerListener(gcTilt,sensor,android.hardware.SensorManager.SENSOR_DELAY_UI)) return;
                gcLensManager=sm;
            }
            gcLensHandler.postDelayed(this,350);
        }
    };
    public int gcGlassLight() {
        long now=android.os.SystemClock.uptimeMillis();
        if (gcLensUntil-now < 360) {
            gcLensUntil=now+850;
            gcLensHandler.removeCallbacks(gcLensLease);
            gcLensHandler.post(gcLensLease);
        }
        return gcLensVector;
    }

    private void gcRemoveSystemBackMinimize() {
        gcStopLens();
        if (android.os.Build.VERSION.SDK_INT >= 33 && gcSystemBackCallback != null) {
            getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(gcSystemBackCallback);
            gcSystemBackCallback = null;
        }
    }

    private void gcMinimizeForSystemBack() {
        if (isFinishing() || isDestroyed()) return;
        // Normally the IME consumes Back first. If it is still visible,
        // hide it without closing or altering the current workbook/editor.
        if (android.os.Build.VERSION.SDK_INT >= 30 && getWindow() != null) {
            android.view.WindowInsets insets = getWindow().getDecorView().getRootWindowInsets();
            if (insets != null && insets.isVisible(android.view.WindowInsets.Type.ime())) {
                imeHide();
                return;
            }
        }
        // Never finish the Activity: its existing onDestroy ends the process.
        // If Android rejects moving the task, leave the workbook in place.
        if (!moveTaskToBack(true)) android.util.Log.w(TAG, "GridCraft Back: task could not move to background");
    }

    @Override public void onBackPressed() {
        // Legacy Back must also have fresh finger-edge evidence.
        gcCommitSystemBack();
    }

    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        if (gcHandleEscape(event)) return true;
        if (gcStylusWheelIntercept(event)) return true;
        if (gcHandleQuitShortcut(event)) return true;
        if (gcHandleSaveAsShortcut(event)) return true;
        if (gcHandleUndoShortcut(event)) return true;
        if (event != null && (event.getFlags() & android.view.KeyEvent.FLAG_SOFT_KEYBOARD) == 0) {
            int code = event.getKeyCode();
            if (gcDialogKeys.contains(code)) {
                if (event.getAction() == android.view.KeyEvent.ACTION_UP) gcDialogKeys.remove(code);
                return true;
            }
            if (!gcDialogActive && code == android.view.KeyEvent.KEYCODE_W
                    && event.isCtrlPressed() && !event.isAltPressed() && !event.isMetaPressed()) {
                if (event.getAction() == android.view.KeyEvent.ACTION_DOWN) {
                    gcDialogKeys.add(code);
                    if (event.getRepeatCount() == 0) gcClosePending.set(true);
                }
                return true;
            }
            int action = code == android.view.KeyEvent.KEYCODE_D ? 1 : code == android.view.KeyEvent.KEYCODE_C ? 2 : code == android.view.KeyEvent.KEYCODE_S ? 3 : 0;
            if (gcDialogActive && action != 0 && event.hasNoModifiers()) {
                // Consume both key down and up even across modal transitions.
                if (event.getAction() == android.view.KeyEvent.ACTION_DOWN) {
                    gcDialogKeys.add(code);
                    if (event.getRepeatCount() == 0) gcDialogAction.compareAndSet(0, action);
                }
                return true;
            }
        }

        return super.dispatchKeyEvent(event);
    }
