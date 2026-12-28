    private static final int PC_ART_PICK = 28673;
    private final java.util.concurrent.atomic.AtomicReference<String> pcArtResult =
            new java.util.concurrent.atomic.AtomicReference<>("CANCEL");
    private volatile String pcSharedArt;
    private final java.util.concurrent.atomic.AtomicBoolean pcAwaitImage = new java.util.concurrent.atomic.AtomicBoolean();
    private final java.util.concurrent.atomic.AtomicReference<String> pcAutoArt = new java.util.concurrent.atomic.AtomicReference<>();
    private volatile boolean pcAwaitText;
    private static boolean pcArtFormat(String mime) {
        return "image/png".equals(mime) || "image/jpeg".equals(mime) || "image/webp".equals(mime);
    }
    private static String pcArtInfo(File file) {
        android.graphics.BitmapFactory.Options options = new android.graphics.BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        android.graphics.BitmapFactory.decodeFile(file.getAbsolutePath(), options);
        int w=options.outWidth, h=options.outHeight;
        if (!pcArtFormat(options.outMimeType) || w<=0 || h<=0 || (long)w*h>48000000L
                || file.length()>67108864L) return "INVALID";
        return "ART:" + w + ":" + h + ":" + file.getAbsolutePath();
    }
    private void pcPickArt(int resultCode, Intent data) {
        Uri uri = data == null ? null : data.getData();
        if (resultCode != RESULT_OK || uri == null || !"content".equals(uri.getScheme())) {
            pcArtResult.set("CANCEL");
            return;
        }
        io.execute(() -> {
            File tmp = null;
            try {
                String mime = getContentResolver().getType(uri);
                if (!pcArtFormat(mime)) throw new java.io.IOException();
                tmp = File.createTempFile("pc_art_", "image/png".equals(mime) ? ".png" :
                        ("image/webp".equals(mime) ? ".webp" : ".jpg"), getCacheDir());
                try (InputStream in = getContentResolver().openInputStream(uri);
                     FileOutputStream out = new FileOutputStream(tmp)) {
                    byte[] buf = new byte[65536];
                    int n, bytes=0;
                    while ((n=in.read(buf))!=-1) {
                        if ((bytes+=n)>67108864) throw new java.io.IOException();
                        out.write(buf,0,n);
                    }
                }
                String result=pcArtInfo(tmp);
                if (!result.startsWith("ART:")) throw new java.io.IOException();
                pcArtResult.set(result);
            } catch (Exception e) {
                if (tmp!=null) tmp.delete();
                pcArtResult.set("INVALID");
            }
        });
    }
    private final java.util.concurrent.atomic.AtomicReference<String> pcPosterInbox =
            new java.util.concurrent.atomic.AtomicReference<>();

    private void pcReceivePoster(android.content.Intent intent) {
        if (intent == null || !android.content.Intent.ACTION_SEND.equals(intent.getAction())
                || !"text/plain".equals(intent.getType())) return;
        pcPosterInbox.set(null);
        try {
            String text = intent.getStringExtra(android.content.Intent.EXTRA_TEXT);
            if (text != null && text.length() <= 16384) {
                pcPosterInbox.set(text);
                if (!pcAwaitText) android.widget.Toast.makeText(this, "AI Assistant → Gemini Chat → Load shared text",
                        android.widget.Toast.LENGTH_LONG).show();
            }
        } catch (RuntimeException ignored) { }
    }

    public String pcPosterExchange(String action) {
        try {
            if ("CACHE".equals(action)) return getCacheDir().getAbsolutePath();
            if (action.startsWith("CHECK:")) {
                String name=action.substring(6);
                if (!name.matches("pc_gen_[0-9]+[.](png|jpg|webp)")) return "INVALID";
                return pcArtInfo(new File(getCacheDir(),name));
            }
            if ("DISARM".equals(action)) {
                pcAwaitImage.set(false);
                pcAwaitText=false;
                return "DONE";
            }
            if ("NEXT_IMAGE".equals(action)) {
                String art=pcAutoArt.getAndSet(null);
                return art==null ? "WAIT" : art;
            }
            if ("NEXT_TEXT".equals(action)) {
                String reply=pcPosterInbox.getAndSet(null);
                if (reply==null) return "WAIT";
                pcAwaitText=false;
                return "DATA:"+reply;
            }
            if ("LOAD".equals(action)) return getSharedPreferences("pc_ai",MODE_PRIVATE).getString("visibility","01");
            if (action.startsWith("SAVE:")) {
                getSharedPreferences("pc_ai",MODE_PRIVATE).edit().putString("visibility",action.substring(5)).apply();
                return "SAVED";
            }
            if ("PICK".equals(action)) {
                pcArtResult.set("WAIT");
                runOnUiThread(() -> {
                    try {
                        Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                        picker.addCategory(Intent.CATEGORY_OPENABLE);
                        picker.setType("image/*");
                        picker.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"image/png","image/jpeg","image/webp"});
                        startActivityForResult(picker, PC_ART_PICK);
                    } catch (RuntimeException e) { pcArtResult.set("INVALID"); }
                });
                return "WAIT";
            }
            if ("POLL".equals(action)) return pcArtResult.get();
            if ("LAST".equals(action)) return pcSharedArt==null ? "MISSING" : pcSharedArt;
            String text = null;
            if ("SHARE".equals(action)) {
                text = pcPosterInbox.getAndSet(null);
            } else {
                android.content.ClipboardManager clipboard = (android.content.ClipboardManager)
                        getSystemService(android.content.Context.CLIPBOARD_SERVICE);
                boolean image=action.startsWith("IMAGE:");
                boolean layout=action.startsWith("PLAN:");
                if (image || layout) {
                    pcAutoArt.set(null);
                    pcPosterInbox.set(null);
                    pcAwaitImage.set(image);
                    pcAwaitText=layout;
                    action="COPY:"+action.substring(image ? 6 : 5);
                }
                if (action.startsWith("COPY:")) {
                    clipboard.setPrimaryClip(android.content.ClipData.newPlainText("Poster prompt",action.substring(5)));
                    try {
                        startActivity(new android.content.Intent(android.content.Intent.ACTION_VIEW,
                                android.net.Uri.parse("https://gemini.google.com/app")));
                        return "OK";
                    } catch (RuntimeException ignored) { return "COPIED"; }
                }
                if ("PASTE".equals(action)) {
                    android.content.ClipData clip = clipboard.getPrimaryClip();
                    if (clip != null && clip.getItemCount() > 0) {
                        CharSequence value = clip.getItemAt(0).getText();
                        if (value != null && value.length() <= 16384) text = value.toString();
                    }
                }
            }
            if (text != null && (text.trim().startsWith("{") || text.trim().startsWith("```")))
                return "DATA:" + text;
        } catch (RuntimeException ignored) { pcAwaitImage.set(false); pcAwaitText=false; }
        return "EMPTY";
    }
