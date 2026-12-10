"""Build 31: PhotoCraft-style live filename preview and CADCraft-style Escape/Back separation."""
from pathlib import Path

def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f"Build 31 anchor drift: {old!r}")
    return s.replace(old, new, 1)

def patch(root: Path):
    activity = root / "adapters/vectorcraft/java/com/artcraft/vectorcraft/VectorCraftActivity.java"
    java = activity.read_text()
    anchor = "    /** A format is chosen before ACTION_CREATE_DOCUMENT fixes its MIME type. */"
    java = once(java, anchor, r'''    // The live preview and the SAF request use one filename calculation.
    private static String vcSaveFilename(String raw, String[] extensions, int selected) {
        String entered = raw.trim();
        if (entered.isEmpty() || entered.equals(".") || entered.equals("..") ||
                entered.indexOf('/') >= 0 || entered.indexOf('\\') >= 0) return null;
        String lower = entered.toLowerCase(Locale.ROOT);
        for (String known : extensions) {
            String suffix = "." + known.toLowerCase(Locale.ROOT);
            if (lower.endsWith(suffix)) {
                entered = entered.substring(0, entered.length() - suffix.length());
                break;
            }
        }
        if (entered.trim().isEmpty() || entered.equals(".") || entered.equals("..")) return null;
        return safeName(entered + "." + extensions[selected]);
    }

''' + anchor)
    java = once(java, '''                content.addView(title);
                vcSaveLabel(content, "File name", text, 18);''', '''                content.addView(title);
                TextView description = new TextView(this);
                description.setText("Name your file and select a format, then choose where to store it.");
                description.setTextSize(14);
                description.setTextColor(Color.rgb(174, 174, 174));
                content.addView(description);
                vcSaveLabel(content, "File name", text, 14);''')
    java = once(java, '''                content.addView(format, new android.widget.LinearLayout.LayoutParams(-1, vcDp(44)));
                format.setOnClickListener''', '''                content.addView(format, new android.widget.LinearLayout.LayoutParams(-1, vcDp(44)));
                TextView preview = new TextView(this);
                preview.setTextSize(12);
                preview.setTextColor(Color.rgb(174, 174, 174));
                android.widget.LinearLayout.LayoutParams previewParams = new android.widget.LinearLayout.LayoutParams(-1, -2);
                previewParams.topMargin = vcDp(8);
                content.addView(preview, previewParams);
                Runnable refreshPreview = () -> {
                    String name = vcSaveFilename(nameInput.getText().toString(), extensions, selected[0]);
                    preview.setText(name == null ? "Enter a valid file name" : "File to save: " + name);
                    preview.setTextColor(name == null ? accent : Color.rgb(174, 174, 174));
                };
                nameInput.addTextChangedListener(new android.text.TextWatcher() {
                    @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
                    @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                        refreshPreview.run();
                    }
                    @Override public void afterTextChanged(android.text.Editable s) {}
                });
                refreshPreview.run();
                format.setOnClickListener''')
    java = once(java, '''                        format.setText(labels[selected[0]] + "  ▾");
                        return true;''', '''                        format.setText(labels[selected[0]] + "  ▾");
                        refreshPreview.run();
                        return true;''')
    begin = java.index("                choose.setOnClickListener(v -> {")
    end = java.index("                    vcSelectedSaveExtensions.put(id, ext);", begin)
    assert "String name = safeName(entered" in java[begin:end]
    java = java[:begin] + '''                choose.setOnClickListener(v -> {
                    String name = vcSaveFilename(nameInput.getText().toString(), extensions, selected[0]);
                    if (name == null) {
                        nameInput.setError("Enter a valid file name");
                        return;
                    }
                    String ext = extensions[selected[0]];
''' + java[end:]
    # On Android 14+ only a confirmed left/right predictive Back gesture can
    # minimize. On legacy Android retain Back but suppress physical-key fallback.
    java = once(java, '''    @Override
    public void onBackPressed() {
        vcMoveTaskToBackground();
    }

    private void vcRegisterBackCallback() {
        if (android.os.Build.VERSION.SDK_INT >= 33 && vcBackCallback == null) {
            vcBackCallback = this::vcMoveTaskToBackground;
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, vcBackCallback);
        }
    }''', '''    private long vcLastPhysicalBack = -10000L;

    private void vcLegacyBack() {
        if (android.os.SystemClock.uptimeMillis() - vcLastPhysicalBack > 600L)
            vcMoveTaskToBackground();
    }

    @Override
    public void onBackPressed() {
        if (android.os.Build.VERSION.SDK_INT < 34) vcLegacyBack();
    }

    private void vcRegisterBackCallback() {
        if (android.os.Build.VERSION.SDK_INT >= 34 && vcBackCallback == null) {
            vcBackCallback = new android.window.OnBackAnimationCallback() {
                private boolean edgeStarted;
                @Override public void onBackStarted(android.window.BackEvent event) {
                    int edge = event.getSwipeEdge();
                    edgeStarted = edge == android.window.BackEvent.EDGE_LEFT ||
                        edge == android.window.BackEvent.EDGE_RIGHT;
                }
                @Override public void onBackProgressed(android.window.BackEvent event) {}
                @Override public void onBackCancelled() { edgeStarted = false; }
                @Override public void onBackInvoked() {
                    boolean confirmed = edgeStarted;
                    edgeStarted = false;
                    if (confirmed) {
                        Log.i(TAG, "VECTORCRAFT_EDGE_BACK_CONFIRMED");
                        vcMoveTaskToBackground();
                    }
                }
            };
        } else if (android.os.Build.VERSION.SDK_INT >= 33 && vcBackCallback == null) {
            vcBackCallback = this::vcLegacyBack;
        }
        if (android.os.Build.VERSION.SDK_INT >= 33 && vcBackCallback != null) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, vcBackCallback);
        }
    }''')
    # NativeActivity handles the physical key in its NDK queue first. Prevent
    # the Java fallback from dispatching an unhandled Escape as system Back.
    java = once(java, "    public boolean dispatchKeyEvent(KeyEvent event) {", """    public boolean dispatchKeyEvent(KeyEvent event) {
        if (event != null && event.getKeyCode() == KeyEvent.KEYCODE_ESCAPE) {
            vcLastPhysicalBack = android.os.SystemClock.uptimeMillis();
            // NativeActivity consumes NDK-delivered ESC separately. When the
            // focused IME host sends a Java-dispatched physical ESC instead,
            // deliver the key to the editor through the existing input queue.
            if (imeWanted && !event.isCtrlPressed() && !event.isAltPressed()
                    && !event.isMetaPressed()) {
                if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0) {
                    // Pair the press/release before exiting changes IME focus.
                    imeEvents.offer("xD");
                    imeEvents.offer("xU");
                }
            }
            return true;
        }
        if (event != null && event.getKeyCode() == KeyEvent.KEYCODE_BACK && event.getDeviceId() > 0) {
            vcLastPhysicalBack = android.os.SystemClock.uptimeMillis();
            return true;
        }""")
    assert java.count("moveTaskToBack(true);") == 1
    assert java.count("vcSaveFilename(nameInput.getText().toString(), extensions, selected[0])") == 2
    assert "KEYCODE_ESCAPE) return false;" in java  # existing native Save As dialog Escape listener
    assert "vcRequestSave(id, name, mimeFor(name));" in java
    assert "Color.rgb(255, 159, 0)" in java and "Color.rgb(45, 0, 0)" in java
    native = root / "vendor/android-activity/src/native_activity/mod.rs"
    code = native.read_text()
    code = once(code, "            if let Some(ndk_event) = queue.pre_dispatch(ndk_event) {", """            if let Some(ndk_event) = queue.pre_dispatch(ndk_event) {
                // VECTORCRAFT_ESCAPE_HANDLED: deliver normally to winit/egui,
                // but do not let an unhandled Escape become Android Back.
                let vc_escape = match &ndk_event {
                    ndk::event::InputEvent::KeyEvent(key) => unsafe {
                        ndk_sys::AKeyEvent_getKeyCode(key.ptr().as_ptr()) == 111
                    },
                    _ => false,
                };""")
    code = once(code, "queue.finish_event(ndk_event, handled == InputStatus::Handled);",
                "queue.finish_event(ndk_event, vc_escape || handled == InputStatus::Handled);")
    bridge = root / "adapters/vectorcraft/src/ime_bridge.rs"
    rust = bridge.read_text()
    rust = once(rust, "        match tag {", """        match tag {
            // An unmodified Java-dispatched physical ESC is a key, not an IME commit.
            'x' if payload == "D" || payload == "U" => Some(egui::Event::Key {
                key: egui::Key::Escape,
                physical_key: Some(egui::Key::Escape),
                pressed: payload == "D",
                repeat: false,
                modifiers: egui::Modifiers::NONE,
            }),""")
    rust = once(rust, "                            if matches!(&event, egui::Event::Text(_)) {",
        """                            if matches!(&event, egui::Event::Text(_) | egui::Event::Key {
                                key: egui::Key::Escape, physical_key: Some(egui::Key::Escape), ..
                            }) {""")
    assert 'imeEvents.offer("xD");' in java and 'imeEvents.offer("xU");' in java
    activity.write_text(java)
    native.write_text(code)
    bridge.write_text(rust)
    print("PASS: PhotoCraft-style live Save As filename preview shares exact SAF filename calculation; Escape delivered to editor without Android Back fallback; confirmed left/right gesture preserved")
