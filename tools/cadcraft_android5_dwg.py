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

    # Replace Android.4's stock single-choice AlertDialog with CADCraft-styled cards.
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
    private void showCadSaveAsDialog(long id, String stem, int initial) {
        boolean light = lightTheme;
        int ink = light ? 0xFF1D2026 : 0xFFF1F2F4;
        int muted = light ? 0xFF68707C : 0xFFADB3BC;
        int surface = light ? 0xFFFFFFFF : 0xFF25282E;
        int selectedSurface = light ? 0xFFFFF4F6 : 0xFF35272B;
        int outline = light ? 0xFFE3E6EA : 0xFF41464F;
        int accent = 0xFFD13153;
        int[] choice = { initial };
        float density = getResources().getDisplayMetrics().density;
        int pad = (int)(20 * density);
        android.widget.LinearLayout body = new android.widget.LinearLayout(this);
        body.setOrientation(android.widget.LinearLayout.VERTICAL);
        body.setPadding(pad, pad, pad, (int)(8 * density));
        android.graphics.drawable.GradientDrawable panel = new android.graphics.drawable.GradientDrawable();
        panel.setColor(surface); panel.setCornerRadius(24 * density);
        panel.setStroke(Math.max(1, (int)density), outline);
        body.setBackground(panel);
        android.widget.TextView title = new android.widget.TextView(this);
        title.setText("Save Drawing As"); title.setTextColor(ink); title.setTextSize(22);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        body.addView(title);
        android.widget.TextView subtitle = new android.widget.TextView(this);
        subtitle.setText("Choose your preferred drawing format.");
        subtitle.setTextColor(muted); subtitle.setTextSize(14);
        android.widget.LinearLayout.LayoutParams subLp = new android.widget.LinearLayout.LayoutParams(-1, -2);
        subLp.topMargin = (int)(5 * density); subLp.bottomMargin = (int)(18 * density);
        body.addView(subtitle, subLp);
        boolean wide = getResources().getConfiguration().orientation ==
            android.content.res.Configuration.ORIENTATION_LANDSCAPE &&
            getResources().getConfiguration().smallestScreenWidthDp >= 600;
        android.widget.LinearLayout cards = new android.widget.LinearLayout(this);
        cards.setOrientation(wide ? android.widget.LinearLayout.HORIZONTAL : android.widget.LinearLayout.VERTICAL);
        body.addView(cards);
        String[] exts = {"DWG", "DXF"};
        String[] desc = {"AutoCAD drawing", "Drawing exchange format"};
        android.widget.LinearLayout[] cardViews = new android.widget.LinearLayout[2];
        Runnable refresh = () -> {
            for (int i = 0; i < 2; i++) {
                android.graphics.drawable.GradientDrawable bg = new android.graphics.drawable.GradientDrawable();
                bg.setColor(choice[0] == i ? selectedSurface : surface);
                bg.setCornerRadius(16 * density);
                bg.setStroke(Math.max(1, (int)(choice[0] == i ? 1.5f * density : density)),
                    choice[0] == i ? accent : outline);
                cardViews[i].setBackground(bg);
            }
        };
        for (int i = 0; i < 2; i++) {
            final int index = i;
            android.widget.LinearLayout card = new android.widget.LinearLayout(this);
            card.setGravity(android.view.Gravity.CENTER_VERTICAL);
            card.setOrientation(android.widget.LinearLayout.HORIZONTAL);
            card.setPadding((int)(14*density), (int)(13*density), (int)(12*density), (int)(13*density));
            android.widget.TextView icon = new android.widget.TextView(this);
            icon.setText(exts[i]); icon.setTextColor(0xFFFFFFFF); icon.setTextSize(12);
            icon.setTypeface(null, android.graphics.Typeface.BOLD);
            icon.setGravity(android.view.Gravity.CENTER);
            android.graphics.drawable.GradientDrawable badge = new android.graphics.drawable.GradientDrawable();
            badge.setColor(accent); badge.setCornerRadius(8*density); icon.setBackground(badge);
            card.addView(icon, new android.widget.LinearLayout.LayoutParams((int)(48*density),(int)(38*density)));
            android.widget.LinearLayout copy = new android.widget.LinearLayout(this);
            copy.setOrientation(android.widget.LinearLayout.VERTICAL);
            android.widget.TextView label = new android.widget.TextView(this);
            label.setText(exts[i] + "  ·  " + desc[i]); label.setTextColor(ink); label.setTextSize(14);
            label.setTypeface(null, android.graphics.Typeface.BOLD);
            android.widget.TextView detail = new android.widget.TextView(this);
            detail.setText(i == 0 ? "Editable CAD drawing" : "Compatible text-based CAD");
            detail.setTextColor(muted); detail.setTextSize(12);
            copy.addView(label); copy.addView(detail);
            android.widget.LinearLayout.LayoutParams cp = new android.widget.LinearLayout.LayoutParams(0,-2,1);
            cp.leftMargin = (int)(12*density); card.addView(copy, cp);
            android.widget.TextView mark = new android.widget.TextView(this);
            mark.setText("✓"); mark.setTextColor(accent); mark.setTextSize(18);
            card.addView(mark);
            cardViews[i] = card;
            android.widget.LinearLayout.LayoutParams lp = new android.widget.LinearLayout.LayoutParams(
                wide ? 0 : -1, -2, wide ? 1 : 0);
            if (wide && i == 1) lp.leftMargin = (int)(10*density);
            if (!wide && i == 1) lp.topMargin = (int)(10*density);
            cards.addView(card, lp);
            card.setOnClickListener(v -> { choice[0] = index; refresh.run(); });
            card.setFocusable(true); card.setClickable(true);
        }
        refresh.run();
        android.app.AlertDialog dialog = new android.app.AlertDialog.Builder(this)
            .setView(body)
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Continue", null)
            .create();
        dialog.setOnCancelListener(d -> enqueueCancel(id, "save"));
        dialog.setOnShowListener(d -> {
            android.widget.Button cancel = dialog.getButton(android.app.AlertDialog.BUTTON_NEGATIVE);
            android.widget.Button next = dialog.getButton(android.app.AlertDialog.BUTTON_POSITIVE);
            cancel.setTextColor(accent);
            next.setTextColor(0xFFFFFFFF);
            android.graphics.drawable.GradientDrawable fill = new android.graphics.drawable.GradientDrawable();
            fill.setColor(accent); fill.setCornerRadius(12*density); next.setBackground(fill);
            android.graphics.drawable.GradientDrawable border = new android.graphics.drawable.GradientDrawable();
            border.setColor(surface); border.setCornerRadius(12*density); border.setStroke(Math.max(1,(int)density),outline);
            cancel.setBackground(border);
            cancel.setOnClickListener(v -> { dialog.dismiss(); enqueueCancel(id, "save"); });
            next.setOnClickListener(v -> {
                dialog.dismiss();
                cadStartSave(id, stem + (choice[0] == 0 ? ".dwg" : ".dxf"));
            });
        });
        dialog.setOnKeyListener((d, keyCode, event) -> {
            if (keyCode != KeyEvent.KEYCODE_ESCAPE) return false;
            if (event.getAction() == KeyEvent.ACTION_UP) dialog.cancel();
            return true;
        });
        dialog.show();
        android.view.Window window = dialog.getWindow();
        if (window != null) {
            window.setBackgroundDrawableResource(android.R.color.transparent);
            window.setLayout(Math.min((int)(620*density),
                getResources().getDisplayMetrics().widthPixels - (int)(32*density)), -2);
        }
    }

'''
    s = once(s, "    private void cadStartSave(long id, String name) {", dialog +
             "    private void cadStartSave(long id, String name) {", "premium Save As method")
    java.write_text(s)

    # Configure the shared craft-dwg worker from the Activity JNI entry point.
    bridge = source / "crates/cadcraft-android-updater-bridge/src/lib.rs"
    b = bridge.read_text()
    marker = "#[unsafe(no_mangle)]\npub extern \"system\" fn Java_com_artcraft_cadcraft_candidatev0210a6_CadCraftActivity_cadWheelButtonNative("
    jni = '''#[unsafe(no_mangle)]
pub extern "system" fn Java_com_artcraft_cadcraft_candidatev0210a6_CadCraftActivity_cadSetDwgWorkerPath(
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
    shell.write_text(once(sh, anchor, block + anchor, "Android worker build step"))

    # Keep the existing selector logic and Escape handling; the professional dialog is
    # installed above. The worker is mandatory for advertising DWG read/write.
    print("CADCraft Android.5: isolated ARM64 craft-dwg worker, offline packaging, and premium Save As dialog installed.")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--reference", required=True, type=Path)
    a = p.parse_args()
    patch(a.source, a.reference)
