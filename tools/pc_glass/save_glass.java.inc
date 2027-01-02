    private boolean pcGlassForSave() {
        if (!new File(appStorageDir(), "photocraft-glass-v1").exists()) return false;
        try (java.io.FileInputStream in = new java.io.FileInputStream(
                new File(appStorageDir(), "photocraft-glass-v1"))) {
            return in.read() == 'o' && in.read() == 'n' && in.read() == -1;
        } catch (java.io.IOException | SecurityException ignored) {
            return false;
        }
    }

    private void pcSaveGlass(AlertDialog dialog, Window window) {
        window.setDimAmount(0.48f);
        final boolean clear = pcClearMaterial();
        window.setBackgroundDrawable(pcFormatTint(false));
        // Some devices report cross-window blur support but only composite the tint.
        // Always filter our own activity surface, even with compositor blur enabled.
        if (android.os.Build.VERSION.SDK_INT >= 31 && getWindowManager().isCrossWindowBlurEnabled())
            window.setBackgroundBlurRadius(pcDp(20));
        pcWatchGlass(window.getDecorView(), clear, window);
    }

    // Recapture only after geometry changes, including keyboard-induced moves.
    private void pcWatchGlass(View target, boolean clear, Window window) {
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

    private boolean pcClearMaterial() {
        File path = new File(appStorageDir(), "photocraft-glass-v1.material");
        try (java.io.FileInputStream in = new java.io.FileInputStream(path)) {
            return in.read() != 'r';
        } catch (java.io.IOException | SecurityException ignored) { return true; }
    }

    private GradientDrawable pcFormatTint(boolean clear) {
        GradientDrawable tint = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                clear ? new int[]{0x680a0a0a,0x80050505,0x72090909}
                      : new int[]{0xbf202020,0xcc121212,0xc51a1a1a});
        tint.setCornerRadius(pcDp(12));
        tint.setStroke(pcDp(1),0x48ffffff);
        return tint;
    }

    // Spinner owns a separate popup window. Sample the app surface once at its
    // actual location after layout. Never include the keyboard or other apps.
    private void pcFormatBackdrop(View list, boolean clear, Window window) {
        if (android.os.Build.VERSION.SDK_INT < 26 || !list.isAttachedToWindow()) return;
        final int w=list.getWidth(), h=list.getHeight();
        if (w<=0 || h<=0) return;
        int[] xy=new int[2], origin=new int[2];
        list.getLocationOnScreen(xy);
        getWindow().getDecorView().getLocationOnScreen(origin);
        int x=xy[0]-origin[0], y=xy[1]-origin[1];
        if (x<0 || y<0) return;
        int step=Math.max(2,pcDp(2));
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
                        java.util.Arrays.fill(corners,(float)pcDp(12));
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
                                lens.setFloatUniform("rad",(float)pcDp(12));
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

    // Avoid the vendor Spinner ListView selector, including its checked/hover overlay.
    private void pcShowFormats(Spinner anchor) {
        if (!anchor.isAttachedToWindow()) return;
        android.widget.ScrollView scroll=new android.widget.ScrollView(this);
        scroll.setBackground(pcFormatTint(false));
        scroll.setOutlineProvider(new ViewOutlineProviderForFormats());
        scroll.setClipToOutline(true);
        scroll.setOverScrollMode(View.OVER_SCROLL_NEVER);
        LinearLayout rows=new LinearLayout(this);
        rows.setOrientation(LinearLayout.VERTICAL);
        rows.setPadding(0,pcDp(4),0,pcDp(4));
        scroll.addView(rows);
        android.graphics.Rect visible=new android.graphics.Rect();
        anchor.getWindowVisibleDisplayFrame(visible);
        int[] loc=new int[2];
        anchor.getLocationOnScreen(loc);
        int room=Math.max(visible.bottom-loc[1]-anchor.getHeight(),loc[1]-visible.top);
        int height=Math.min(pcDp(8+48*Math.min(7,SAVE_FORMATS.length)),Math.max(pcDp(48),room-pcDp(6)));
        android.widget.PopupWindow popup=new android.widget.PopupWindow(scroll,anchor.getWidth(),height,true);
        popup.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
        popup.setOutsideTouchable(true);
        popup.setElevation(pcDp(8));
        popup.setInputMethodMode(android.widget.PopupWindow.INPUT_METHOD_NEEDED);
        int current=Math.max(0,anchor.getSelectedItemPosition());
        for (int i=0;i<SAVE_FORMATS.length;i++) {
            final int index=i;
            TextView row=new TextView(this);
            row.setSingleLine(true);
            row.setEllipsize(android.text.TextUtils.TruncateAt.END);
            row.setTextSize(16);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setFocusable(true);
            row.setSelected(i==current);
            if (android.os.Build.VERSION.SDK_INT>=26) row.setDefaultFocusHighlightEnabled(false);
            pcFormatRow(row,i==current,SAVE_FORMATS[i]);
            row.setOnClickListener(v -> { anchor.setSelection(index); popup.dismiss(); });
            row.setOnKeyListener((v,key,event) -> {
                if (key!=KeyEvent.KEYCODE_ESCAPE) return false;
                if (event.getAction()==KeyEvent.ACTION_UP) popup.dismiss();
                return true;
            });
            rows.addView(row,new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,pcDp(48)));
        }
        View.OnAttachStateChangeListener listener=new View.OnAttachStateChangeListener() {
            public void onViewAttachedToWindow(View v) {}
            public void onViewDetachedFromWindow(View v) { popup.dismiss(); }
        };
        anchor.addOnAttachStateChangeListener(listener);
        popup.setOnDismissListener(() -> anchor.removeOnAttachStateChangeListener(listener));
        pcWatchGlass(scroll,pcClearMaterial(),null);
        popup.showAsDropDown(anchor);
        scroll.post(() -> {
            if (!popup.isShowing()) return;
            View chosen=rows.getChildAt(current);
            if (!scroll.isInTouchMode()) chosen.requestFocus();
            scroll.scrollTo(0,Math.max(0,chosen.getTop()-(scroll.getHeight()-chosen.getHeight())/2));
        });
    }

    private final class ViewOutlineProviderForFormats extends android.view.ViewOutlineProvider {
        @Override public void getOutline(View v,android.graphics.Outline outline) {
            outline.setRoundRect(0,0,v.getWidth(),v.getHeight(),pcDp(12));
        }
    }

    private android.graphics.drawable.Drawable pcMenuHighlight(int fill, int edge) {
        return new android.graphics.drawable.InsetDrawable(
                pcRounded(fill,edge,7),pcDp(5),pcDp(2),pcDp(5),pcDp(2));
    }

    private void pcFormatRow(TextView item, boolean chosen, String label) {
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
        if (!chosen) row.setSpan(new android.text.style.ForegroundColorSpan(Color.TRANSPARENT),
                0,1,android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        item.setText(row);
        item.setContentDescription(label);
        item.setTextColor(Color.WHITE);
        item.setPadding(pcDp(15),pcDp(10),pcDp(12),pcDp(10));
    }

    private android.graphics.drawable.StateListDrawable pcSaveButtons(boolean primary) {
        android.graphics.drawable.StateListDrawable states = new android.graphics.drawable.StateListDrawable();
        states.addState(new int[]{-android.R.attr.state_enabled},pcRounded(0x24000000,0x28ffffff,22));
        states.addState(new int[]{android.R.attr.state_pressed},pcRounded(0x52ffffff,0xccffffff,22));
        states.addState(new int[]{android.R.attr.state_focused},pcRounded(0x39ffffff,0xffffffff,22));
        states.addState(new int[]{android.R.attr.state_hovered},pcRounded(0x32ffffff,0x99ffffff,22));
        states.addState(new int[]{},pcRounded(primary ? 0xff1976d2 : 0x38000000,
                primary ? 0xff3596ea : 0xc0ffffff,22));
        return states;
    }

    // Filter the small PixelCopy buffer off the UI thread. Never blur labels or controls.
    private static void pcSmoothBackdrop(android.graphics.Bitmap bitmap, boolean clear, Runnable apply) {
        android.os.AsyncTask.THREAD_POOL_EXECUTOR.execute(() -> {
            int w=bitmap.getWidth(), h=bitmap.getHeight(), radius=clear ? 3 : 5;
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
