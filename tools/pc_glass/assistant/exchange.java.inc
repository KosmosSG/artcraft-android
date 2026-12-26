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
                android.widget.Toast.makeText(this, "AI Poster → Gemini Chat → Load shared text",
                        android.widget.Toast.LENGTH_LONG).show();
            }
        } catch (RuntimeException ignored) { }
    }

    public String pcPosterExchange(String action) {
        try {
            String text = null;
            if ("SHARE".equals(action)) {
                text = pcPosterInbox.getAndSet(null);
            } else {
                android.content.ClipboardManager clipboard = (android.content.ClipboardManager)
                        getSystemService(android.content.Context.CLIPBOARD_SERVICE);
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
        } catch (RuntimeException ignored) { }
        return "EMPTY";
    }
