package com.artcraft.launcher;

import android.app.Activity;
import android.app.Application;
import android.hardware.*;
import android.os.Bundle;
import android.view.Surface;
import android.view.View;

/** One gravity listener per visible glass popup. Never re-capture the backdrop on tilt. */
final class GlassTilt implements SensorEventListener, Application.ActivityLifecycleCallbacks,
        View.OnAttachStateChangeListener {
    private final Activity owner;
    private final View target;
    private final SensorManager manager;
    private final Sensor gravity;
    private boolean active, disposed;
    private float angle = 0.524f;
    android.graphics.RuntimeShader shader;

    GlassTilt(Activity owner, View target) {
        this.owner = owner;
        this.target = target;
        manager = owner.getSystemService(SensorManager.class);
        gravity = manager == null ? null : manager.getDefaultSensor(Sensor.TYPE_GRAVITY);
        if (gravity == null) return;
        target.addOnAttachStateChangeListener(this);
        if (target.isAttachedToWindow()) onViewAttachedToWindow(target);
    }
    public void onViewAttachedToWindow(View v) {
        if (disposed) return;
        owner.getApplication().registerActivityLifecycleCallbacks(this);
        start();
    }
    private void start() {
        if (!active && !disposed && target.isShown())
            active = manager.registerListener(this, gravity, 80000);
    }
    private void stop() {
        if (active) manager.unregisterListener(this);
        active = false;
    }
    public void onViewDetachedFromWindow(View v) {
        if (disposed) return;
        disposed = true;
        stop();
        target.removeOnAttachStateChangeListener(this);
        owner.getApplication().unregisterActivityLifecycleCallbacks(this);
        shader = null;
    }
    public void onSensorChanged(SensorEvent event) {
        if (!active || shader == null || !target.isShown() || target.getDisplay() == null) return;
        float x = event.values[0], y = event.values[1];
        switch (target.getDisplay().getRotation()) {
            case Surface.ROTATION_90: x = -event.values[1]; y = event.values[0]; break;
            case Surface.ROTATION_180: x = -x; y = -y; break;
            case Surface.ROTATION_270: x = event.values[1]; y = -event.values[0]; break;
        }
        float delta = 0.524f + 0.075f*x - 0.045f*y - angle;
        if (Math.abs(delta) < 0.035f) return;
        angle += delta * 0.4f;
        shader.setFloatUniform("lightDir", (float)Math.cos(angle), (float)Math.sin(angle));
        target.invalidate();
    }
    public void onAccuracyChanged(Sensor s,int a) {}
    public void onActivityPaused(Activity a) { if (a == owner) stop(); }
    public void onActivityResumed(Activity a) { if (a == owner) start(); }
    public void onActivityDestroyed(Activity a) { if (a == owner) onViewDetachedFromWindow(target); }
    public void onActivityCreated(Activity a,Bundle b) {}
    public void onActivityStarted(Activity a) {}
    public void onActivityStopped(Activity a) {}
    public void onActivitySaveInstanceState(Activity a,Bundle b) {}
}
