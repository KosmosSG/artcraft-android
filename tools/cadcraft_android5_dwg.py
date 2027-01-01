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

    private int cadGlassMode() {
        String base=System.getenv("XDG_CONFIG_HOME");
        if (base==null) base=System.getenv("HOME");
        java.io.File dir=base==null ? getFilesDir() : new java.io.File(base);
        java.io.File pref=new java.io.File(dir,"artcraft-panel-style.v1");
        if (!pref.exists()) return 0;
        try(java.io.FileInputStream in=new java.io.FileInputStream(pref)){
            int mode=in.read();
            return mode=='2'?2:mode=='1'?1:0;
        } catch(java.io.IOException | SecurityException ignored){return 0;}
    }
    private boolean saveDark;
    private boolean workspaceDark(boolean fallback) {
        String dir=System.getenv("XDG_CONFIG_HOME");
        if (dir==null) dir=System.getenv("HOME");
        java.io.File path=new java.io.File(dir==null ? getFilesDir() : new java.io.File(dir),"artcraft-panel-style.theme");
        try (java.io.FileInputStream in=new java.io.FileInputStream(path)) {
            int value=in.read();
            return value=='1' || (value!='0' && fallback);
        } catch (java.io.IOException | SecurityException unavailable) { return fallback; }
    }
    private void pcWatchGlass(android.view.View target, boolean clear, android.view.Window window) {
        target.getViewTreeObserver().addOnPreDrawListener(new android.view.ViewTreeObserver.OnPreDrawListener() {
            final int[] xy=new int[2];
            int x,y,width,height;
            Runnable capture=() -> pcFormatBackdrop(target,clear,window);
            @Override public boolean onPreDraw() {
                target.getLocationOnScreen(xy);
                if (width!=target.getWidth() || height!=target.getHeight() || x!=xy[0] || y!=xy[1]) {
                    width=target.getWidth(); height=target.getHeight(); x=xy[0]; y=xy[1];
                    target.removeCallbacks(capture);
                    target.post(capture);
                }
                return true;
            }
        });
    }

    private android.graphics.drawable.GradientDrawable pcFormatTint(boolean clear) {
        android.graphics.drawable.GradientDrawable tint = new android.graphics.drawable.GradientDrawable(android.graphics.drawable.GradientDrawable.Orientation.TL_BR,
                !saveDark ? (clear ? new int[]{0x99ffffff,0xbbeef4fa,0xaaf8fbff} : new int[]{0xdfffffff,0xe5eaf1fa,0xe0f8fbff}) : clear ? new int[]{0x680a0a0a,0x80050505,0x72090909}
                      : new int[]{0xbf202020,0xcc121212,0xc51a1a1a});
        tint.setCornerRadius(cadDp(12));
        tint.setStroke(cadDp(1),saveDark ? 0x66ffffff : 0x55394962);
        return tint;
    }

    // Spinner owns a separate popup window. Sample the app surface once at its
    // actual location after layout. Never include the keyboard or other apps.
    private void pcFormatBackdrop(android.view.View list, boolean clear, android.view.Window window) {
        if (android.os.Build.VERSION.SDK_INT < 26 || !list.isAttachedToWindow()) return;
        final int w=list.getWidth(), h=list.getHeight();
        if (w<=0 || h<=0) return;
        int[] xy=new int[2], origin=new int[2];
        list.getLocationOnScreen(xy);
        getWindow().getDecorView().getLocationOnScreen(origin);
        int x=xy[0]-origin[0], y=xy[1]-origin[1];
        if (x<0 || y<0) return;
        int step=Math.max(2,cadDp(2));
        android.graphics.Bitmap bmp=android.graphics.Bitmap.createBitmap(Math.max(2,w/step),
                Math.max(2,h/step),android.graphics.Bitmap.Config.ARGB_8888);
        try {
            android.view.PixelCopy.request(getWindow(),new android.graphics.Rect(x,y,x+w,y+h),bmp,
                status -> {
                    if (status!=android.view.PixelCopy.SUCCESS || !list.isAttachedToWindow()
                            || list.getWidth()!=w || list.getHeight()!=h) return;
                    pcSmoothBackdrop(bmp, clear, () -> {
                        if (!list.isAttachedToWindow() || list.getWidth()!=w || list.getHeight()!=h) return;
                        android.graphics.BitmapShader photo=new android.graphics.BitmapShader(bmp,
                                android.graphics.Shader.TileMode.CLAMP,android.graphics.Shader.TileMode.CLAMP);
                        android.graphics.Matrix m=new android.graphics.Matrix();
                        m.setScale((float)w/bmp.getWidth(),(float)h/bmp.getHeight());
                        photo.setLocalMatrix(m);
                        float[] corners=new float[8];
                        java.util.Arrays.fill(corners,(float)cadDp(12));
                        android.graphics.drawable.ShapeDrawable plate=new android.graphics.drawable.ShapeDrawable(
                            new android.graphics.drawable.shapes.RoundRectShape(corners,null,null));
                        plate.getPaint().setFilterBitmap(true);
                        plate.getPaint().setAntiAlias(true);
                        plate.getPaint().setShader(photo);
                        if (android.os.Build.VERSION.SDK_INT>=33 && list.isHardwareAccelerated()) {
                            try {
                                android.graphics.RuntimeShader lens=new android.graphics.RuntimeShader(
                                    "uniform shader scene; uniform float2 size; uniform float rad;"+
                                    "half4 main(float2 p){float2 v=p-size*0.5;float2 q=abs(v)-size*0.5+rad;"+
                                    "float2 a=max(q,float2(0.0));float d=length(a)+min(max(q.x,q.y),0.0)-rad;"+
                                    "float2 n=length(a)>0.001?sign(v)*a/max(length(a),0.001):"+
                                    "(q.x>q.y?float2(sign(v.x),0.0):float2(0.0,sign(v.y)));"+
                                    "float t=clamp(-d/24.0,0.0,1.0);float k=(1.0/pow(1.0+4.0*t,2.0)-0.04)/0.96;"+
                                    "float2 off=-n*k*min(72.0,size.x*0.28);half4 c=scene.eval(p+off);"+
                                    "c.r=scene.eval(p+off*(1.0-0.02*k)).r;c.b=scene.eval(p+off*(1.0+0.02*k)).b;"+
                                    "float spec=pow(abs(dot(n,float2(0.866,0.5))),4.5)*max(0.0,1.0-abs(d+1.0)/2.0);"+
                                    "return half4(c.rgb+half3(spec*0.68),1.0);}");
                                lens.setInputShader("scene",photo);
                                lens.setFloatUniform("size",(float)w,(float)h);
                                lens.setFloatUniform("rad",(float)cadDp(12));
                                plate.getPaint().setShader(lens);
                            } catch (RuntimeException unsupported) { /* retain filtered bitmap */ }
                        }
                        int[] now=new int[2];
                        list.getLocationOnScreen(now);
                        if (now[0]!=xy[0] || now[1]!=xy[1]) return;
                        android.graphics.drawable.LayerDrawable glass=new android.graphics.drawable.LayerDrawable(
                            new android.graphics.drawable.Drawable[]{plate,pcFormatTint(clear)});
                        if (window!=null) window.setBackgroundDrawable(glass);
                        else list.setBackground(glass);
                    });
                },new android.os.Handler(android.os.Looper.getMainLooper()));
        } catch (IllegalArgumentException | IllegalStateException ignored) { /* retain tint */ }
    }
    private android.graphics.drawable.StateListDrawable pcSaveButtons(boolean primary) {
        android.graphics.drawable.StateListDrawable states = new android.graphics.drawable.StateListDrawable();
        states.addState(new int[]{-android.R.attr.state_enabled},cadSaveSurface(0x24000000,0x28ffffff,22));
        states.addState(new int[]{android.R.attr.state_pressed},cadSaveSurface(0x52ffffff,0xccffffff,22));
        states.addState(new int[]{android.R.attr.state_focused},cadSaveSurface(0x39ffffff,0xffffffff,22));
        states.addState(new int[]{android.R.attr.state_hovered},cadSaveSurface(0x32ffffff,0x99ffffff,22));
        states.addState(new int[]{},cadSaveSurface(primary ? 0xffb52e49 : 0x38000000,
                primary ? 0xffb52e49 : (saveDark ? 0xc0ffffff : 0x88394962),22));
        return states;
    }

    // Filter the small PixelCopy buffer off the UI thread. Never blur labels or controls.
    private static void pcSmoothBackdrop(android.graphics.Bitmap bitmap, boolean clear, Runnable apply) {
        android.os.AsyncTask.THREAD_POOL_EXECUTOR.execute(() -> {
            int w=bitmap.getWidth(), h=bitmap.getHeight(), radius=clear ? 4 : 6;
            int[] pixels=new int[w*h], scratch=new int[w*h];
            bitmap.getPixels(pixels,0,w,0,0,w,h);
            for (int i=0;i<3;i++) {
                pcBlurRows(pixels,scratch,w,h,radius);
                pcBlurRows(scratch,pixels,h,w,radius);
            }
            bitmap.setPixels(pixels,0,w,0,0,w,h);
            new android.os.Handler(android.os.Looper.getMainLooper()).post(apply);
        });
    }

    // Transpose on write, so the next pass filters the other axis.
    private static void pcBlurRows(int[] src,int[] dst,int width,int height,int radius) {
        int count=2*radius+1;
        for (int y=0;y<height;y++) {
            int base=y*width, r=0, g=0, b=0;
            for (int x=-radius;x<width+radius;x++) {
                int add=src[base+Math.max(0,Math.min(width-1,x))];
                r+=(add>>>16)&255;
                g+=(add>>>8)&255;
                b+=add&255;
                if (x<radius) continue;
                dst[(x-radius)*height+y]=0xff000000 | (((r+radius)/count)<<16)
                        | (((g+radius)/count)<<8) | ((b+radius)/count);
                int sub=src[base+Math.max(0,x-2*radius)];
                r-=(sub>>>16)&255;
                g-=(sub>>>8)&255;
                b-=sub&255;
            }
        }
    }
    private void pcShowFormats(android.widget.Spinner anchor, String[] labels, boolean clear) {
        if (!anchor.isAttachedToWindow()) return;
        android.widget.ScrollView scroll=new android.widget.ScrollView(this);
        scroll.setBackground(pcFormatTint(clear));
        scroll.setOutlineProvider(new ViewOutlineProviderForFormats());
        scroll.setClipToOutline(true);
        scroll.setOverScrollMode(android.view.View.OVER_SCROLL_NEVER);
        android.widget.LinearLayout rows=new android.widget.LinearLayout(this);
        rows.setOrientation(android.widget.LinearLayout.VERTICAL);
        rows.setPadding(0,cadDp(4),0,cadDp(4));
        scroll.addView(rows);
        android.graphics.Rect visible=new android.graphics.Rect();
        anchor.getWindowVisibleDisplayFrame(visible);
        int[] loc=new int[2];
        anchor.getLocationOnScreen(loc);
        int room=Math.max(visible.bottom-loc[1]-anchor.getHeight(),loc[1]-visible.top);
        int height=Math.min(cadDp(8+48*Math.min(7,labels.length)),Math.max(cadDp(48),room-cadDp(6)));
        android.widget.PopupWindow popup=new android.widget.PopupWindow(scroll,anchor.getWidth(),height,true);
        popup.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(android.graphics.Color.TRANSPARENT));
        popup.setOutsideTouchable(true);
        popup.setElevation(cadDp(8));
        popup.setInputMethodMode(android.widget.PopupWindow.INPUT_METHOD_NEEDED);
        int current=Math.max(0,anchor.getSelectedItemPosition());
        for (int i=0;i<labels.length;i++) {
            final int index=i;
            android.widget.TextView row=new android.widget.TextView(this);
            row.setSingleLine(true);
            row.setEllipsize(android.text.TextUtils.TruncateAt.END);
            row.setTextSize(16);
            row.setGravity(android.view.Gravity.CENTER_VERTICAL);
            row.setFocusable(true);
            row.setSelected(i==current);
            if (android.os.Build.VERSION.SDK_INT>=26) row.setDefaultFocusHighlightEnabled(false);
            pcFormatRow(row,i==current,labels[i]);
            row.setOnClickListener(v -> { anchor.setSelection(index); popup.dismiss(); });
            row.setOnKeyListener((v,key,event) -> {
                if (key!=android.view.KeyEvent.KEYCODE_ESCAPE) return false;
                if (event.getAction()==android.view.KeyEvent.ACTION_UP) popup.dismiss();
                return true;
            });
            rows.addView(row,new android.widget.LinearLayout.LayoutParams(android.widget.LinearLayout.LayoutParams.MATCH_PARENT,cadDp(48)));
        }
        android.view.View.OnAttachStateChangeListener listener=new android.view.View.OnAttachStateChangeListener() {
            public void onViewAttachedToWindow(android.view.View v) {}
            public void onViewDetachedFromWindow(android.view.View v) { popup.dismiss(); }
        };
        anchor.addOnAttachStateChangeListener(listener);
        popup.setOnDismissListener(() -> anchor.removeOnAttachStateChangeListener(listener));
        pcWatchGlass(scroll,clear,null);
        popup.showAsDropDown(anchor);
        scroll.post(() -> {
            if (!popup.isShowing()) return;
            android.view.View chosen=rows.getChildAt(current);
            if (!scroll.isInTouchMode()) chosen.requestFocus();
            scroll.scrollTo(0,Math.max(0,chosen.getTop()-(scroll.getHeight()-chosen.getHeight())/2));
        });
    }

    private final class ViewOutlineProviderForFormats extends android.view.ViewOutlineProvider {
        @Override public void getOutline(android.view.View v,android.graphics.Outline outline) {
            outline.setRoundRect(0,0,v.getWidth(),v.getHeight(),cadDp(12));
        }
    }

    private android.graphics.drawable.Drawable pcMenuHighlight(int fill, int edge) {
        return new android.graphics.drawable.InsetDrawable(
                cadSaveSurface(fill,edge,7),cadDp(5),cadDp(2),cadDp(5),cadDp(2));
    }

    private void pcFormatRow(android.widget.TextView item, boolean chosen, String label) {
        android.graphics.drawable.StateListDrawable states = new android.graphics.drawable.StateListDrawable();
        for (int state : new int[]{android.R.attr.state_pressed,android.R.attr.state_hovered,
                android.R.attr.state_focused}) {
            states.addState(new int[]{state}, pcMenuHighlight(
                    state == android.R.attr.state_pressed ? 0x52ffffff : 0x32ffffff,0x66ffffff));
        }
        states.addState(new int[]{},pcMenuHighlight(chosen ? 0x46585960 : 0,chosen ? 0x86ffffff : 0));
        item.setBackgroundTintList(null);
        item.setBackground(states);
        if (item instanceof android.widget.CheckedTextView)
            ((android.widget.CheckedTextView)item).setCheckMarkDrawable(null);
        android.text.SpannableString row = new android.text.SpannableString("✓  " + label);
        if (!chosen) row.setSpan(new android.text.style.ForegroundColorSpan(android.graphics.Color.TRANSPARENT),
                0,1,android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        item.setText(row);
        item.setContentDescription(label);
        item.setTextColor(saveDark ? 0xffffffff : 0xff151521);
        item.setPadding(cadDp(15),cadDp(10),cadDp(12),cadDp(10));
    }

    private void showCadSaveAsDialog(long id, String stem, int initial) {
        if (stem.trim().isEmpty()) stem = "Drawing1";
        final boolean dark = workspaceDark(!lightTheme);
        saveDark=dark;
        final int material=cadGlassMode();
        final boolean glass=material!=0;
        final int panel = dark ? 0xff202020 : 0xfffafafa;
        final int field = glass ? (dark ? 0x54000000 : 0x85ffffff) : dark ? 0xff2b2b2b : 0xffeeeeee;
        final int border = glass ? (dark ? 0x58ffffff : 0x55394962) : dark ? 0xff414141 : 0xffc9c9c9;
        final int fg = dark ? 0xffe5e5e5 : 0xff222222;
        final int accent = dark ? 0xffb52e49 : 0xffb52e49;
        android.app.Dialog dialog = new android.app.Dialog(this);
        dialog.requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
        android.widget.LinearLayout body = new android.widget.LinearLayout(this);
        body.setOrientation(android.widget.LinearLayout.VERTICAL);
        body.setPadding(cadDp(22), cadDp(18), cadDp(22), cadDp(16));
        if (!glass) body.setBackground(cadSaveSurface(panel, border, 10));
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
        android.widget.Spinner formats = glass ? new android.widget.Spinner(this, android.widget.Spinner.MODE_DIALOG) {
            @Override public boolean performClick() { pcShowFormats(this,labels,material==2); return true; }
        } : new android.widget.Spinner(this, android.widget.Spinner.MODE_DROPDOWN);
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
        if (!glass) formats.setPopupBackgroundDrawable(cadSaveSurface(panel, border, 5));
        if (!glass) formats.setDropDownWidth(-1);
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
        cancel.setBackground(glass ? pcSaveButtons(false) : cadSaveSurface(field, border, 5));
        android.widget.Button choose = new android.widget.Button(this);
        choose.setText("Choose location");
        choose.setAllCaps(false);
        choose.setTextColor(android.graphics.Color.WHITE);
        choose.setBackground(glass ? pcSaveButtons(true) : cadSaveSurface(accent, accent, 5));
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
                if (glass) {
                    android.view.Window win=dialog.getWindow();
                    win.setDimAmount(0.48f);
                    win.setBackgroundDrawable(pcFormatTint(material==2));
                    pcWatchGlass(win.getDecorView(),material==2,win);
                } else dialog.getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(android.graphics.Color.TRANSPARENT));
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
    marker = "#[unsafe(no_mangle)]\npub extern \"system\" fn Java_com_artcraft_cadcraft_candidate_1glass2701_CadCraftActivity_cadWheelButtonNative("
    jni = '''#[unsafe(no_mangle)]
pub extern "system" fn Java_com_artcraft_cadcraft_candidate_1glass2701_CadCraftActivity_cadSetDwgWorkerPath(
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
