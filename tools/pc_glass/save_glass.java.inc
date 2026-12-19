    private boolean pcGlassForSave() {
        try (java.io.FileInputStream in = new java.io.FileInputStream(
                new File(appStorageDir(), "photocraft-glass-v1"))) {
            return in.read() == 'o' && in.read() == 'n' && in.read() == -1;
        } catch (java.io.IOException | SecurityException ignored) {
            return false;
        }
    }

    private void pcSaveGlass(AlertDialog dialog, Window window) {
        window.setDimAmount(0.26f);
        GradientDrawable tint = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[] {0xb1384759, 0xa5131922, 0xb724303f});
        tint.setCornerRadius(pcDp(14));
        tint.setStroke(pcDp(1), 0x88e6f6ff);
        window.setBackgroundDrawable(tint);
        // Prefer compositor blur when supported. Otherwise sample only this
        // activity's own native surface, once, with no storage or permissions.
        if (android.os.Build.VERSION.SDK_INT >= 31 && getWindowManager().isCrossWindowBlurEnabled()) {
            window.setBackgroundBlurRadius(pcDp(24));
            return;
        }
        if (android.os.Build.VERSION.SDK_INT < 26) return;
        android.view.View panel = window.getDecorView();
        Runnable sampleAfterLayout = () -> {
            if (!dialog.isShowing() || !panel.isLaidOut()) return;
            int[] xy = new int[2], origin = new int[2];
            panel.getLocationOnScreen(xy);
            getWindow().getDecorView().getLocationOnScreen(origin);
            int x = xy[0]-origin[0], y = xy[1]-origin[1];
            int w = panel.getWidth(), h = panel.getHeight();
            if (w <= 0 || h <= 0 || x < 0 || y < 0) return;
            android.graphics.Bitmap sample = android.graphics.Bitmap.createBitmap(
                    Math.max(2,w/Math.max(1,pcDp(10))), Math.max(2,h/Math.max(1,pcDp(10))),
                    android.graphics.Bitmap.Config.ARGB_8888);
            try {
                android.view.PixelCopy.request(getWindow(), new android.graphics.Rect(x,y,x+w,y+h),
                    sample, status -> {
                        if (status != android.view.PixelCopy.SUCCESS || !dialog.isShowing()
                                || panel.getWidth()!=w || panel.getHeight()!=h) return;
                        android.graphics.BitmapShader shader = new android.graphics.BitmapShader(sample,
                                android.graphics.Shader.TileMode.CLAMP,android.graphics.Shader.TileMode.CLAMP);
                        android.graphics.Matrix scale = new android.graphics.Matrix();
                        scale.setScale((float)w/sample.getWidth(),(float)h/sample.getHeight());
                        shader.setLocalMatrix(scale);
                        float[] radii = new float[8];
                        java.util.Arrays.fill(radii,(float)pcDp(14));
                        android.graphics.drawable.ShapeDrawable photo = new android.graphics.drawable.ShapeDrawable(
                            new android.graphics.drawable.shapes.RoundRectShape(radii,null,null));
                        photo.getPaint().setShader(shader);
                        photo.getPaint().setFilterBitmap(true);
                        photo.getPaint().setAntiAlias(true);
                        window.setBackgroundDrawable(new android.graphics.drawable.LayerDrawable(
                            new android.graphics.drawable.Drawable[]{photo,tint}));
                    },new android.os.Handler(android.os.Looper.getMainLooper()));
            } catch (IllegalArgumentException | IllegalStateException unavailable) {
                // Keep the translucent rim if the activity lost its surface.
            }
        };
        if (panel.isLaidOut() && !panel.isLayoutRequested()) panel.post(sampleAfterLayout);
        else panel.addOnLayoutChangeListener(new android.view.View.OnLayoutChangeListener() {
            @Override public void onLayoutChange(android.view.View v,int l,int t,int r,int b,int ol,int ot,int oright,int ob) {
                v.removeOnLayoutChangeListener(this);
                v.post(sampleAfterLayout);
            }
        });
    }
