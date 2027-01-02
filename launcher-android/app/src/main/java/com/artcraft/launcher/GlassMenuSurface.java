package com.artcraft.launcher;

import android.app.Activity;
import android.view.View;
import android.view.Window;
import android.graphics.drawable.GradientDrawable;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;

/** PhotoCraft's filtered backdrop and edge lens, scoped to the launcher's own window. */
final class GlassMenuSurface {
    private static final ExecutorService FILTER = Executors.newSingleThreadExecutor();
    private final Activity activity;
    private final boolean dark, clear;
    private int revision;
    private GlassTilt tilt;

    GlassMenuSurface(Activity activity, String mode, boolean dark) {
        this.activity=activity;
        this.dark=dark;
        clear="clear".equals(mode);
    }

    static String normalize(String mode) {
        return "regular".equals(mode)||"clear".equals(mode)?mode:"standard";
    }
    static String label(String mode) {
        switch(normalize(mode)){
            case "regular": return "Liquid Glass – Regular";
            case "clear": return "Liquid Glass – Clear";
            default: return "Standard";
        }
    }

    private int dp(float value) {
        return Math.max(1,Math.round(value*activity.getResources().getDisplayMetrics().density));
    }

    private GradientDrawable overlay(boolean realBackdrop){
        int[] colors;
        if(dark){
            colors=!realBackdrop?new int[]{0xff292c32,0xff191b20,0xff202329}:
                clear?new int[]{0x880a0a0a,0x98050505,0x90090909}:
                      new int[]{0xbf202020,0xcc121212,0xc51a1a1a};
        }else{
            colors=!realBackdrop?new int[]{0xfff8fafc,0xffe8edf3,0xffdfe6ee}:
                clear?new int[]{0xc3ffffff,0xaaf5f8fb,0xacffffff}:
                      new int[]{0xe2ffffff,0xc2f6faff,0xd7ffffff};
        }
        GradientDrawable d=new GradientDrawable(GradientDrawable.Orientation.TL_BR,colors);
        d.setCornerRadius(dp(20));
        d.setStroke(dp(1),dark?0x48ffffff:0xaaffffff);
        return d;
    }

    void attach(View target, Window dialog) {
        if(dialog!=null) dialog.setBackgroundDrawable(overlay(false));
        else target.setBackground(overlay(false));
        Runnable sample=()->capture(target, dialog, ++revision);
        target.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob)->{
            if(r-l!=or-ol || b-t!=ob-ot){
                revision++;
                v.removeCallbacks(sample);
                v.post(sample);
            }
        });
        target.post(sample);
    }

    private void capture(View list, Window window, int ticket) {
        if (android.os.Build.VERSION.SDK_INT < 26 || ticket!=revision || !list.isAttachedToWindow()) return;
        final int w=list.getWidth(), h=list.getHeight();
        if (w<=0 || h<=0) return;
        int[] xy=new int[2], origin=new int[2];
        list.getLocationOnScreen(xy);
        activity.getWindow().getDecorView().getLocationOnScreen(origin);
        int x=xy[0]-origin[0], y=xy[1]-origin[1];
        if (x<0 || y<0) return;
        try {
            int step=Math.max(Math.max(2,dp(2)),(Math.max(w,h)+639)/640);
        android.graphics.Bitmap bmp=android.graphics.Bitmap.createBitmap(Math.max(2,w/step),
                Math.max(2,h/step),android.graphics.Bitmap.Config.ARGB_8888);
            android.view.PixelCopy.request(activity.getWindow(),new android.graphics.Rect(x,y,x+w,y+h),bmp,
                status -> {
                    if (status!=android.view.PixelCopy.SUCCESS || ticket!=revision || !list.isAttachedToWindow()
                            || list.getWidth()!=w || list.getHeight()!=h) return;
                    pcSmoothBackdrop(bmp, clear, () -> {
                        if (ticket!=revision || !list.isAttachedToWindow() || list.getWidth()!=w || list.getHeight()!=h) return;
                        android.graphics.BitmapShader photo=new android.graphics.BitmapShader(bmp,
                                android.graphics.Shader.TileMode.CLAMP,android.graphics.Shader.TileMode.CLAMP);
                        android.graphics.Matrix m=new android.graphics.Matrix();
                        m.setScale((float)w/bmp.getWidth(),(float)h/bmp.getHeight());
                        photo.setLocalMatrix(m);
                        float[] corners=new float[8];
                        java.util.Arrays.fill(corners,(float)dp(20));
                        android.graphics.drawable.ShapeDrawable plate=new android.graphics.drawable.ShapeDrawable(
                            new android.graphics.drawable.shapes.RoundRectShape(corners,null,null));
                        plate.getPaint().setFilterBitmap(true);
                        plate.getPaint().setAntiAlias(true);
                        plate.getPaint().setShader(photo);
                        if (android.os.Build.VERSION.SDK_INT>=33 && list.isHardwareAccelerated()) {
                            try {
                                android.graphics.RuntimeShader lens=new android.graphics.RuntimeShader(
                                    "uniform shader scene; uniform float2 lightDir; uniform float2 size; uniform float rad;"+
                                    "half4 main(float2 p){float2 v=p-size*0.5;float2 q=abs(v)-size*0.5+rad;"+
                                    "float2 a=max(q,float2(0.0));float d=length(a)+min(max(q.x,q.y),0.0)-rad;"+
                                    "float2 n=length(a)>0.001?sign(v)*a/max(length(a),0.001):"+
                                    "(q.x>q.y?float2(sign(v.x),0.0):float2(0.0,sign(v.y)));"+
                                    "float t=clamp(-d/24.0,0.0,1.0);float k=(1.0/pow(1.0+4.0*t,2.0)-0.04)/0.96;"+
                                    "float2 off=-n*k*min(72.0,size.x*0.28);half4 c=scene.eval(p+off);"+
                                    "c.r=scene.eval(p+off*(1.0-0.02*k)).r;c.b=scene.eval(p+off*(1.0+0.02*k)).b;"+
                                    "float spec=pow(abs(dot(n,lightDir)),4.5)*max(0.0,1.0-abs(d+1.0)/2.0);"+
                                    "return half4(c.rgb+half3(spec*0.68),1.0);}");
                                lens.setInputShader("scene",photo);
                                lens.setFloatUniform("size",(float)w,(float)h);
                                lens.setFloatUniform("rad",(float)dp(20));
                                lens.setFloatUniform("lightDir",0.866f,0.5f);
                                if (tilt==null) tilt=new GlassTilt(activity,list);
                                tilt.shader=lens;
                                plate.getPaint().setShader(lens);
                            } catch (RuntimeException unsupported) { /* retain filtered bitmap */ }
                        }
                        int[] now=new int[2];
                        list.getLocationOnScreen(now);
                        if (now[0]!=xy[0] || now[1]!=xy[1]) return;
                        android.graphics.drawable.LayerDrawable glass=new android.graphics.drawable.LayerDrawable(
                            new android.graphics.drawable.Drawable[]{plate,overlay(true)});
                        if (window!=null) window.setBackgroundDrawable(glass);
                        else list.setBackground(glass);
                    });
                },new android.os.Handler(android.os.Looper.getMainLooper()));
        } catch (RuntimeException | OutOfMemoryError ignored) { /* retain tint */ }
    }

    private static void pcSmoothBackdrop(android.graphics.Bitmap bitmap, boolean clear, Runnable apply) {
        FILTER.execute(() -> {
            try {
            int w=bitmap.getWidth(), h=bitmap.getHeight(), radius=clear ? 3 : 5;
            int[] pixels=new int[w*h], scratch=new int[w*h];
            bitmap.getPixels(pixels,0,w,0,0,w,h);
            for (int i=0;i<3;i++) {
                pcBlurRows(pixels,scratch,w,h,radius);
                pcBlurRows(scratch,pixels,h,w,radius);
            }
            bitmap.setPixels(pixels,0,w,0,0,w,h);
            new android.os.Handler(android.os.Looper.getMainLooper()).post(apply);
            } catch (OutOfMemoryError ignored) { /* retain opaque coat */ }
        });
    }

    // Transpose on write, so the next pass filters the other axis.
    static void pcBlurRows(int[] src,int[] dst,int width,int height,int radius) {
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
}
