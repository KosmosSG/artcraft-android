"""CADCraft Android.5: offline DWG worker and premium Save As dialog."""
import argparse
from pathlib import Path

def once(text, old, new, label):
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"CADCraft Android.5 anchor changed ({label}): found {n}")
    return text.replace(old, new, 1)

def patch(source: Path, reference: Path):
    # The worker is a small executable built for Android ARM64. It speaks the
    # official craft-dwg stdin/stdout protocol and runs from Android's installed native library directory.
    worker = source / "apps/cadcraft-dwg-worker"
    (worker / "src").mkdir(parents=True, exist_ok=True)
    (worker / "Cargo.toml").write_text('''[package]
name = "cadcraft-dwg-worker"
version.workspace = true
edition.workspace = true
license.workspace = true
rust-version.workspace = true

[dependencies]
cadcraft-io = { path = "../../crates/io" }
''')
    (worker / "src/main.rs").write_text('''fn main() {
    match cadcraft_io::dwg_worker::serve_if_asked() {
        Some(code) => std::process::exit(code),
        None => std::process::exit(2),
    }
}
''')
    bridge_manifest = worker.parent.parent / "crates/cadcraft-android-updater-bridge/Cargo.toml"
    manifest = bridge_manifest.read_text()
    manifest = once(manifest, 'jni = "0.21"\n', 'jni = "0.21"\ncadcraft-io = { path = "../io" }\n',
                    "Android JNI worker dependency")
    bridge_manifest.write_text(manifest)

    # Android installs the ARM64 worker in its read-only native library directory.
    java = reference / "templates/android/SafActivity.java"
    s = java.read_text()
    s = once(s, "    private static final String TAG = \"__TAG__\";\n",
        "    private static final String TAG = \"__TAG__\";\n"
        "    private native void cadSetDwgWorkerPath(String path);\n",
        "worker JNI declaration")
    anchor = "    protected void onCreate(Bundle savedInstanceState) {\n        super.onCreate(savedInstanceState);"
    replacement = """    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // CADCRAFT_DWG_WORKER: configure the installed native executable.
        installCadDwgWorker();"""
    if anchor not in s:
        anchor = "    @Override\n    protected void onCreate(Bundle savedInstanceState) {\n        super.onCreate(savedInstanceState);"
        replacement = """    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // CADCRAFT_DWG_WORKER: configure the installed native executable.
        installCadDwgWorker();"""
    s = once(s, anchor, replacement, "Activity startup")
    method = r'''
    public String cadDwgWorkerPath() {
        File worker = new File(getApplicationInfo().nativeLibraryDir, "libcadcraft_dwg_worker.so");
        return worker.isFile() && worker.canExecute() ? worker.getAbsolutePath() : "";
    }

    private void installCadDwgWorker() {
        File worker = new File(getApplicationInfo().nativeLibraryDir, "libcadcraft_dwg_worker.so");
        try {
            if (!worker.isFile() || !worker.canExecute()) {
                throw new java.io.IOException("The installed DWG converter is unavailable");
            }
            cadSetDwgWorkerPath(worker.getAbsolutePath());
        } catch (Throwable error) {
            Log.e(TAG, "Offline DWG conversion worker unavailable", error);
        }
    }

'''
    s = once(s, "    public void safRequestSave(long id, String suggestedName) {", method +
             "    public void safRequestSave(long id, String suggestedName) {", "worker installer method")

    # Replace Android.4's selector with the EffectCraft-style compact dropdown and filename.
    old = '''                new android.app.AlertDialog.Builder(this)
                    .setTitle("Save As")
                    .setSingleChoiceItems(new String[] {
                        "AutoCAD Drawing (*.dwg)", "Drawing Exchange Format (*.dxf)"
                    }, selection[0], (dialog, which) -> selection[0] = which)
                    .setNegativeButton("Cancel", (dialog, which) -> enqueueCancel(id, "save"))
                    .setPositiveButton("Continue", (dialog, which) ->
                        cadStartSave(id, stem + (selection[0] == 0 ? ".dwg" : ".dxf")))
                    .setOnCancelListener(dialog -> enqueueCancel(id, "save"))
                    .show();'''
    s = once(s, old, "                showCadSaveAsDialog(id, stem, selection[0]);", "Save As selector")
    dialog = r'''
    private static String cadDrawingExtension(String name) {
        String lower = name.toLowerCase(java.util.Locale.ROOT);
        return lower.endsWith(".dwg") ? ".dwg" : lower.endsWith(".dxf") ? ".dxf" : "";
    }

    private String cadSaveName(String input, int format) {
        String raw = input.trim();
        String suffix;
        while (!(suffix = cadDrawingExtension(raw)).isEmpty()) {
            raw = raw.substring(0, raw.length() - suffix.length()).trim();
        }
        if (raw.isEmpty() || raw.equals(".") || raw.equals("..") || !safeName(raw).equals(raw)) return "";
        return raw + (format == 1 ? ".dxf" : ".dwg");
    }

    private int cadDp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void cadCancelSave(long id) {
        requestIds.remove(REQ_SAVE);
        suggestedNames.remove(id);
        enqueueCancel(id, "save");
    }

    // Compact desktop-inspired dialog. Android's native provider picker is step two.
    private android.graphics.drawable.GradientDrawable cadSaveSurface(int fill, int stroke, int radius) {
        android.graphics.drawable.GradientDrawable bg = new android.graphics.drawable.GradientDrawable();
        bg.setColor(fill);
        bg.setCornerRadius(cadDp(radius));
        bg.setStroke(cadDp(1), stroke);
        return bg;
    }

    private void showCadSaveAsDialog(long id, String stem, int initial) {
        if (stem.trim().isEmpty()) stem = "Drawing1";
        boolean dark = !lightTheme;
        final int panel = dark ? 0xff202020 : 0xfffafafa;
        final int field = dark ? 0xff2b2b2b : 0xffeeeeee;
        final int border = dark ? 0xff414141 : 0xffc9c9c9;
        final int fg = dark ? 0xffe5e5e5 : 0xff222222;
        final int accent = dark ? 0xffb52e49 : 0xffb52e49;
        android.app.Dialog dialog = new android.app.Dialog(this);
        dialog.requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
        android.widget.LinearLayout body = new android.widget.LinearLayout(this);
        body.setOrientation(android.widget.LinearLayout.VERTICAL);
        body.setPadding(cadDp(22), cadDp(18), cadDp(22), cadDp(16));
        body.setBackground(cadSaveSurface(panel, border, 10));
        body.setFocusableInTouchMode(true);

        android.widget.TextView title = new android.widget.TextView(this);
        title.setText("Save As");
        title.setTextColor(fg);
        title.setTextSize(22);
        body.addView(title);

        android.widget.TextView fileLabel = new android.widget.TextView(this);
        fileLabel.setText("File name");
        fileLabel.setTextColor(fg);
        fileLabel.setTextSize(13);
        fileLabel.setPadding(0, cadDp(16), 0, cadDp(5));
        body.addView(fileLabel);
        android.widget.EditText filename = new android.widget.EditText(this);
        filename.setSingleLine(true);
        filename.setText(stem);
        filename.setHint("Drawing1");
        filename.setTextColor(fg);
        filename.setHintTextColor(dark ? 0xffaaaaaa : 0xff777777);
        filename.setTextSize(14);
        filename.setBackground(cadSaveSurface(field, border, 5));
        filename.setPadding(cadDp(10), 0, cadDp(10), 0);
        filename.setSelectAllOnFocus(true);
        filename.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_DONE);
        filename.setContentDescription("Drawing file name");
        body.addView(filename, new android.widget.LinearLayout.LayoutParams(-1, cadDp(40)));

        android.widget.TextView formatLabel = new android.widget.TextView(this);
        formatLabel.setText("File format");
        formatLabel.setTextColor(fg);
        formatLabel.setTextSize(13);
        formatLabel.setPadding(0, cadDp(14), 0, cadDp(5));
        body.addView(formatLabel);

        String[] labels = {"AutoCAD Drawing (.dwg)", "Drawing Exchange Format (.dxf)"};
        android.widget.Spinner formats = new android.widget.Spinner(this, android.widget.Spinner.MODE_DROPDOWN);
        android.widget.ArrayAdapter<String> adapter = new android.widget.ArrayAdapter<String>(
                this, android.R.layout.simple_spinner_item, labels) {
            @Override public android.view.View getView(int pos, android.view.View convert, android.view.ViewGroup parent) {
                android.widget.TextView text = (android.widget.TextView) super.getView(pos, convert, parent);
                text.setText(labels[pos] + "  ▾");
                text.setTextColor(fg);
                text.setTextSize(14);
                text.setGravity(android.view.Gravity.CENTER_VERTICAL);
                text.setPadding(cadDp(10), 0, cadDp(10), 0);
                return text;
            }
            @Override public android.view.View getDropDownView(int pos, android.view.View convert, android.view.ViewGroup parent) {
                android.widget.TextView text = (android.widget.TextView) super.getDropDownView(pos, convert, parent);
                text.setTextColor(fg);
                text.setTextSize(14);
                text.setBackgroundColor(panel);
                text.setMinHeight(cadDp(44));
                text.setGravity(android.view.Gravity.CENTER_VERTICAL);
                return text;
            }
        };
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        formats.setAdapter(adapter);
        formats.setSelection(initial);
        formats.setBackground(cadSaveSurface(field, border, 5));
        formats.setPopupBackgroundDrawable(cadSaveSurface(panel, border, 5));
        formats.setDropDownWidth(-1);
        formats.setContentDescription("Drawing file format");
        body.addView(formats, new android.widget.LinearLayout.LayoutParams(-1, cadDp(40)));

        android.widget.TextView preview = new android.widget.TextView(this);
        preview.setTextColor(fg);
        preview.setTextSize(13);
        preview.setPadding(0, cadDp(8), 0, 0);
        body.addView(preview);
        Runnable refreshName = () -> {
            String resolved = cadSaveName(filename.getText().toString(), formats.getSelectedItemPosition());
            preview.setText(resolved.isEmpty() ? "Enter a valid drawing file name" : "File to save: " + resolved);
        };
        filename.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) { refreshName.run(); }
            public void afterTextChanged(android.text.Editable s) {}
        });
        formats.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            public void onItemSelected(android.widget.AdapterView<?> parent, android.view.View item, int position, long rowId) { refreshName.run(); }
            public void onNothingSelected(android.widget.AdapterView<?> parent) { refreshName.run(); }
        });
        refreshName.run();

        android.widget.LinearLayout footer = new android.widget.LinearLayout(this);
        footer.setGravity(android.view.Gravity.END | android.view.Gravity.CENTER_VERTICAL);
        footer.setPadding(0, cadDp(18), 0, 0);
        android.widget.Button cancel = new android.widget.Button(this);
        cancel.setText("Cancel");
        cancel.setAllCaps(false);
        cancel.setTextColor(fg);
        cancel.setBackground(cadSaveSurface(field, border, 5));
        android.widget.Button choose = new android.widget.Button(this);
        choose.setText("Choose location");
        choose.setAllCaps(false);
        choose.setTextColor(android.graphics.Color.WHITE);
        choose.setBackground(cadSaveSurface(accent, accent, 5));
        choose.setPadding(cadDp(16), 0, cadDp(16), 0);
        footer.addView(cancel, new android.widget.LinearLayout.LayoutParams(cadDp(88), cadDp(40)));
        android.widget.LinearLayout.LayoutParams action = new android.widget.LinearLayout.LayoutParams(-2, cadDp(40));
        action.leftMargin = cadDp(10);
        footer.addView(choose, action);
        body.addView(footer);

        android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        scroll.setFillViewport(true);
        scroll.addView(body);
        dialog.setContentView(scroll);
        dialog.setOnCancelListener(d -> cadCancelSave(id));
        dialog.setCanceledOnTouchOutside(false);
        cancel.setOnClickListener(v -> dialog.cancel());
        choose.setOnClickListener(v -> {
            String resolved = cadSaveName(filename.getText().toString(), formats.getSelectedItemPosition());
            if (resolved.isEmpty()) {
                filename.setError("Enter a valid drawing file name");
                return;
            }
            dialog.dismiss();
            cadStartSave(id, resolved);
        });
        filename.setOnEditorActionListener((v, actionId, event) -> {
            if (actionId == android.view.inputmethod.EditorInfo.IME_ACTION_DONE) {
                choose.performClick();
                return true;
            }
            return false;
        });
        dialog.setOnKeyListener((d, key, event) -> {
            if (key == KeyEvent.KEYCODE_ESCAPE) {
                if (event.getAction() == KeyEvent.ACTION_UP) dialog.cancel();
                return true;
            }
            return false;
        });
        dialog.setOnShowListener(d -> {
            if (dialog.getWindow() != null) {
                dialog.getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(android.graphics.Color.TRANSPARENT));
                dialog.getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN
                    | android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
                int width = Math.min(cadDp(400), getResources().getDisplayMetrics().widthPixels - cadDp(32));
                dialog.getWindow().setLayout(width, android.view.WindowManager.LayoutParams.WRAP_CONTENT);
            }
            body.requestFocus();
        });
        dialog.show();
    }

'''
    s = once(s, "    private void cadStartSave(long id, String name) {", dialog +
             "    private void cadStartSave(long id, String name) {", "premium Save As method")

    # Keep Android navigation gestures available in both Java and the Rust shell.
    # Hide only the status bar, retaining the edge-to-edge canvas and navigation.
    s = once(s, 'controller.hide(WindowInsets.Type.systemBars());',
             'controller.hide(WindowInsets.Type.statusBars());\n                controller.show(WindowInsets.Type.navigationBars());',
             "CADCraft enable system gesture navigation")
    s = once(s, '                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION\n',
             '', "CADCraft legacy navigation visibility")
    # A system-confirmed left/right swipe can start and commit without progress
    # callbacks on some OEM builds. Cancellation always clears the confirmation.
    # Physical keys stay in app.
    s = once(s, '''        if (android.os.Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,
                this::cadMoveTaskToBackground);
        }''', '''        if (android.os.Build.VERSION.SDK_INT >= 34) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,
                new android.window.OnBackAnimationCallback() {
                    private boolean edgeStarted;
                    @Override public void onBackStarted(android.window.BackEvent event) {
                        int edge = event.getSwipeEdge();
                        edgeStarted = edge == android.window.BackEvent.EDGE_LEFT ||
                            edge == android.window.BackEvent.EDGE_RIGHT;
                    }
                    @Override public void onBackProgressed(android.window.BackEvent event) {
                        // A genuine edge start is enough; do not require OEM progress delivery.
                    }
                    @Override public void onBackCancelled() { edgeStarted = false; }
                    @Override public void onBackInvoked() {
                        boolean confirmed = edgeStarted;
                        edgeStarted = false;
                        if (confirmed) {
                            Log.i(TAG, "CADCRAFT_EDGE_BACK_CONFIRMED");
                            cadMoveTaskToBackground();
                        }
                    }
                });
        } else if (android.os.Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,
                this::cadLegacyBack);
        }''', "gesture-confirmed back")
    s = once(s, '''    @Override
    public void onBackPressed() {
        cadMoveTaskToBackground();
    }''', '''    private long cadLastPhysicalBack = -10000L;
    private void cadNotePhysicalBack(KeyEvent event) {
        if (event != null && (event.getKeyCode() == KeyEvent.KEYCODE_ESCAPE ||
                (event.getKeyCode() == KeyEvent.KEYCODE_BACK && event.getDeviceId() > 0))) {
            cadLastPhysicalBack = android.os.SystemClock.uptimeMillis();
        }
    }
    private void cadLegacyBack() {
        if (android.os.SystemClock.uptimeMillis() - cadLastPhysicalBack > 600)
            cadMoveTaskToBackground();
    }
    @Override
    public void onBackPressed() {
        if (android.os.Build.VERSION.SDK_INT < 34) cadLegacyBack();
    }''', "physical back guard")
    for route in ("Activity.dispatchKeyEvent", "Activity.onKeyDown", "Activity.onKeyUp",
                  "InputView.onKeyDown", "InputView.onKeyUp"):
        anchor = 'if (cadStylusIntercept(event, "' + route + '")) return true;'
        s = once(s, anchor, 'cadNotePhysicalBack(event);\n        ' + anchor, route)
    # Never overwrite an Android document with empty or disguised DXF bytes.
    s = once(s, '''            Uri uri = Uri.parse(uriText);
            // Use plain "w" mode''', '''            Uri uri = Uri.parse(uriText);
            File staged = new File(path);
            if (path.toLowerCase(java.util.Locale.ROOT).endsWith(".dwg")) {
                byte[] header = new byte[6];
                try (java.io.DataInputStream in = new java.io.DataInputStream(new FileInputStream(staged))) {
                    if (staged.length() < 256) return "ERROR: DWG conversion did not produce a complete drawing";
                    in.readFully(header);
                }
                if (header[0] != 'A' || header[1] != 'C' ||
                    header[2] < '0' || header[2] > '9' || header[3] < '0' || header[3] > '9' ||
                    header[4] < '0' || header[4] > '9' || header[5] < '0' || header[5] > '9')
                    return "ERROR: Refusing to save non-DWG content as a DWG drawing";
            }
            // Use plain "w" mode''', "DWG commit header guard")
    s = once(s, 'getContentResolver().openOutputStream(uri, "w");',
             'getContentResolver().openOutputStream(uri, "wt");', "truncate on commit")

    java.write_text(s)

    # Configure the shared craft-dwg worker from the Activity JNI entry point.
    bridge = source / "crates/cadcraft-android-updater-bridge/src/lib.rs"
    b = bridge.read_text()
    marker = "#[unsafe(no_mangle)]\npub extern \"system\" fn Java_com_artcraft_cadcraft_candidatev0221a1_CadCraftActivity_cadWheelButtonNative("
    jni = '''#[unsafe(no_mangle)]
pub extern "system" fn Java_com_artcraft_cadcraft_candidatev0221a1_CadCraftActivity_cadSetDwgWorkerPath(
    mut env: jni::JNIEnv<'_>,
    _activity: JObject<'_>,
    path: JString<'_>,
) {
    let Ok(path) = env.get_string(&path) else { return };
    let path: String = path.into();
    if path.is_empty() { return; }
    cadcraft_io::dwg_worker::use_worker(
        std::path::PathBuf::from(path),
        vec![cadcraft_io::dwg_worker::WORKER_ARG.into()],
    );
}

'''
    if marker not in b:
        raise SystemExit("DWG worker JNI insertion anchor changed")
    bridge.write_text(b.replace(marker, jni + marker, 1))

    # Package the executable with the native libraries, extracted by Android at install.
    # Android 10+ prohibits exec from writable app home directories.
    generator = reference / "lib/android_project.py"
    g = generator.read_text()
    g = once(g, "useLegacyPackaging = false", "useLegacyPackaging = true\\n            keepDebugSymbols += ['**/libcadcraft_dwg_worker.so']", "extract native worker and preserve executable ELF")
    compile(g, str(generator), "exec")
    generator.write_text(g)
    # Builder compiles the isolated worker after cargo-ndk has created jniLibs.
    shell = reference / "lib/build-common.sh"
    sh = shell.read_text()
    anchor = 'GRADLE_JDK="$(find_gradle_jdk || true)"'
    block = '''# CADCRAFT_DWG_WORKER: ship the upstream craft-dwg stdin/stdout worker for offline conversion.
echo "  -> building the isolated ARM64 DWG conversion worker"
cargo ndk -t arm64-v8a -P "$MIN_SDK" build --manifest-path "$ROOT/$SRC/Cargo.toml" \
  -p cadcraft-dwg-worker --release
WORKER_BIN="$CARGO_TARGET_DIR/aarch64-linux-android/release/cadcraft-dwg-worker"
[[ -s "$WORKER_BIN" ]] || fail "CADCraft ARM64 DWG worker was not built"
readelf -h "$WORKER_BIN" | grep -F 'AArch64'
readelf -lW "$WORKER_BIN" | grep -F '/system/bin/linker64'
NATIVE_DIR="$ANDROID_DIR/jniLibs/arm64-v8a"
mkdir -p "$NATIVE_DIR"
install -m 755 "$WORKER_BIN" "$NATIVE_DIR/libcadcraft_dwg_worker.so"

'''

    # Initialize the exact codec used by the app, on its own native thread.
    sh = once(sh, "fn install_cadcraft_io() {", r'''fn cad_configure_dwg_worker(app: &AndroidApp) {
    let vm = unsafe { JavaVM::from_raw(app.vm_as_ptr() as *mut _) };
    let result = vm.attach_current_thread(|env| -> jni::errors::Result<String> {
        let raw = app.activity_as_ptr() as jni::sys::jobject;
        let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
        let path = env.call_method(&*activity, jni_str!("cadDwgWorkerPath"),
            jni_sig!("()Ljava/lang/String;"), &[])?.l()?;
        if path.is_null() { return Ok(String::new()); }
        Ok(JString::cast_local(env, path)?.try_to_string(env)?)
    });
    match result {
        Ok(path) if !path.is_empty() && std::path::Path::new(&path).is_file() => {
            cadcraft_io::dwg_worker::use_worker(std::path::PathBuf::from(&path),
                vec![cadcraft_io::dwg_worker::WORKER_ARG.into()]);
            log::info!("CADCRAFT_DWG_READY: native converter configured");
        }
        Ok(_) => log::error!("CADCRAFT_DWG_UNAVAILABLE: converter is not installed or executable"),
        Err(error) => log::error!("CADCRAFT_DWG_UNAVAILABLE: {error}"),
    }
}

fn install_cadcraft_io() {''', "native DWG initialization")
    sh = once(sh, '    let saf_bridge = saf::Bridge::new(&android_app);',
              '    cad_configure_dwg_worker(&android_app);\n    let saf_bridge = saf::Bridge::new(&android_app);',
              "configure before opening drawings")
    # Keep the navigation bar visible: the generic Rust immersive refresh would
    # otherwise hide it again after Java enables it, swallowing the first swipe.
    sh = once(sh, '0x0000_0100 | 0x0000_0002 | 0x0000_0004 | 0x0000_0200 | 0x0000_0400 | 0x0000_1000;',
              '0x0000_0100 | 0x0000_0004 | 0x0000_0200 | 0x0000_0400 | 0x0000_1000;',
              "CADCraft preserve system navigation in Rust")
    # The shared shell must not exit for keyboard-generated BrowserBack events.
    sh = once(sh, '            self.back_pending = true;\n            log::info!("Android: back press mapped to Escape");',
              '            self.back_pending = false;\n            log::info!("CADCraft: keyboard back mapped to Escape only");',
              "remove shell exit path")

    # v0.22.1 requires the Craft context before the first pass, followed by per-frame input and UI.
    sh = once(sh, '            install_cadcraft_io();', '            cadcraft_ui_egui::framework::install(&cc.egui_ctx, false, None)?;\\n            install_cadcraft_io();', 'install runtime')
    sh = once(sh, '{persist_hook}        {inner_hook}', '{persist_hook}        {inner_hook}\n        self.inner.before_input(ctx);', 'prepare input')
    sh = once(sh, '        {inner_ui}', '        cadcraft_ui_egui::framework::before_ui(ui.ctx(), &*frame);\n        {inner_ui}', 'prepare frame')
    sh = once(sh, '{quit_check}    }}', '{quit_check}        self.inner.close_path(ctx);\n    }}', 'close lifecycle')
    shell.write_text(once(sh, anchor, block + anchor, "Android worker build step"))


    io_source = source / "crates/io/src/lib.rs"
    io = io_source.read_text()
    io = once(io, '    let d = match (Format::from_path(name), ext(name).as_str()) {',
        '''    if ext(name) == "dwg" {
        return Err(IoError::Format("The file is empty, incomplete, or does not contain a valid DWG header. Save the drawing again from a valid source.".to_string()));
    }
    let d = match (Format::from_path(name), ext(name).as_str()) {''', "invalid DWG error")
    io_source.write_text(io)

    # Keep the existing selector logic and Escape handling; the professional dialog is
    # installed above. The worker is mandatory for advertising DWG read/write.
    print("CADCraft Android.5: isolated ARM64 craft-dwg worker, offline packaging, and premium Save As dialog installed.")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--reference", required=True, type=Path)
    a = p.parse_args()
    patch(a.source, a.reference)
