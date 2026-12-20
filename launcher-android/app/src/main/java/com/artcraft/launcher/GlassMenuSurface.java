package com.artcraft.launcher;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.RenderEffect;
import android.graphics.Shader;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.ImageView;

/**
 * Native menu glass: a bounded, one-shot image of this Activity's own content,
 * blurred on API 31+, overlaid with light optical tint and a highlight rim.
 * No screen recording, external capture, network, or persistent bitmap.
 * Deliberately not the egui/WGPU renderer used by GridCraft.
 */
final class GlassMenuSurface extends FrameLayout {
    private final View backdrop;
    private final ImageView image;
    private final View coat;
    private final boolean clear, dark;
    private boolean released;
    private boolean attempted;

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

    GlassMenuSurface(Context context,View backdrop,View controls,String mode,boolean dark) {
        super(context);
        this.backdrop=backdrop;
        this.dark=dark;
        clear="clear".equals(normalize(mode));
        setBackground(round(dark?0xff191b20:0xffe8edf3,Color.TRANSPARENT));
        setClipToOutline(true);
        image=new ImageView(context);
        image.setScaleType(ImageView.ScaleType.FIT_XY);
        image.setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        addView(image,new LayoutParams(-1,-1));
        coat=new View(context);
        coat.setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        coat.setBackground(overlay(false));
        addView(coat,new LayoutParams(-1,-1));
        addView(controls,new LayoutParams(-1,-1));
        View rim=new View(context);
        rim.setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        rim.setBackground(round(Color.TRANSPARENT,dark?0x50ffffff:0x85ffffff));
        addView(rim,new LayoutParams(-1,-1));
    }

    private int dp(float value){return Math.max(1,Math.round(value*getResources().getDisplayMetrics().density));}
    private GradientDrawable round(int color,int stroke){
        GradientDrawable d=new GradientDrawable();
        d.setColor(color);d.setCornerRadius(dp(20));d.setStroke(dp(1),stroke);
        return d;
    }
    private GradientDrawable overlay(boolean realBackdrop){
        int[] colors;
        if(dark){
            colors=!realBackdrop?new int[]{0xff292c32,0xff191b20,0xff202329}:
                clear?new int[]{0x9933373e,0xa00e1015,0x95212529}:
                      new int[]{0xcf2b2f35,0xd513151a,0xcb202329};
        }else{
            colors=!realBackdrop?new int[]{0xfff8fafc,0xffe8edf3,0xffdfe6ee}:
                clear?new int[]{0xc3ffffff,0xaaf5f8fb,0xacffffff}:
                      new int[]{0xe2ffffff,0xc2f6faff,0xd7ffffff};
        }
        GradientDrawable d=new GradientDrawable(GradientDrawable.Orientation.TL_BR,colors);
        d.setCornerRadius(dp(20));
        return d;
    }

    void captureOnce(){
        if(released||attempted)return;
        if(getWidth()==0||getHeight()==0){
            addOnLayoutChangeListener(new OnLayoutChangeListener(){
                @Override public void onLayoutChange(View v,int l,int t,int r,int b,int ol,int ot,int oright,int ob){
                    if(r<=l||b<=t)return;
                    removeOnLayoutChangeListener(this);
                    post(GlassMenuSurface.this::captureOnce);
                }
            });
            return;
        }
        attempted=true;
        if(Build.VERSION.SDK_INT<31||!isHardwareAccelerated()||backdrop.getWidth()==0||backdrop.getHeight()==0)return;
        Bitmap bitmap=null;
        try{
            int[] p=new int[2],q=new int[2];
            getLocationOnScreen(p);backdrop.getLocationOnScreen(q);
            // Only the popup-sized crop, with a bounded 1536 px long side.
            float scale=Math.min(1.0f,1536f/Math.max(getWidth(),getHeight()));
            int w=Math.max(1,(int)Math.ceil(getWidth()*scale));
            int h=Math.max(1,(int)Math.ceil(getHeight()*scale));
            bitmap=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);
            bitmap.eraseColor(dark?0xff15171a:0xffe8f0ed);
            Canvas canvas=new Canvas(bitmap);
            canvas.scale(scale,scale);
            canvas.translate(q[0]-p[0],q[1]-p[1]);
            backdrop.draw(canvas);
            image.setImageBitmap(bitmap);
            applyBlur();
            coat.setBackground(overlay(true));
        }catch(RuntimeException|OutOfMemoryError e){
            image.setImageDrawable(null);
            coat.setBackground(overlay(false));
            // Do not recycle a bitmap that may already be referenced by RenderThread.
        }
    }

    @android.annotation.TargetApi(31)
    private void applyBlur(){
        image.setRenderEffect(RenderEffect.createBlurEffect(dp(clear?10:16),dp(clear?10:16),Shader.TileMode.CLAMP));
    }
    void release(){
        released=true;
        image.setImageDrawable(null);
        if(Build.VERSION.SDK_INT>=31)clearBlur();
    }
    @android.annotation.TargetApi(31)
    private void clearBlur(){image.setRenderEffect(null);}
}
