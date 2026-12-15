    private volatile long gcLensUntil;
    private volatile int gcLensVector = (8660 << 16) | 5000;
    private android.hardware.SensorManager gcLensManager;
    private final android.os.Handler gcLensHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private final android.hardware.SensorEventListener gcTilt = new android.hardware.SensorEventListener() {
        float x = .866f, y = .5f;
        public void onAccuracyChanged(android.hardware.Sensor sensor,int accuracy) {}
        public void onSensorChanged(android.hardware.SensorEvent event) {
            float a=event.values[0], b=event.values[1], u=a, v=b;
            switch (getWindowManager().getDefaultDisplay().getRotation()) {
                case android.view.Surface.ROTATION_90: u=-b; v=a; break;
                case android.view.Surface.ROTATION_180: u=-a; v=-b; break;
                case android.view.Surface.ROTATION_270: u=b; v=-a; break;
            }
            float len=(float)Math.hypot(u,v);
            float tilt=len>.5f ? Math.min(1f,len/android.hardware.SensorManager.GRAVITY_EARTH) : 0f;
            float tx=.866f*(1f-tilt)-tilt*u/Math.max(.5f,len);
            float ty=.5f*(1f-tilt)+tilt*v/Math.max(.5f,len);
            float norm=(float)Math.hypot(tx,ty);
            if (!(norm>.0001f)) return;
            x+=.14f*(tx/norm-x); y+=.14f*(ty/norm-y);
            norm=(float)Math.hypot(x,y);
            x/=norm; y/=norm;
            gcLensVector=(Math.round(x*10000f)<<16)|(Math.round(y*10000f)&65535);
        }
    };
    private void gcStopLens() {
        gcLensHandler.removeCallbacks(gcLensLease);
        if (gcLensManager!=null) gcLensManager.unregisterListener(gcTilt);
        gcLensManager=null;
    }
    private final Runnable gcLensLease = new Runnable() {
        public void run() {
            if (isDestroyed() || isFinishing() || !hasWindowFocus() ||
                android.os.SystemClock.uptimeMillis()>=gcLensUntil) { gcStopLens(); return; }
            if (gcLensManager==null) {
                android.hardware.SensorManager sm=(android.hardware.SensorManager)getSystemService(android.content.Context.SENSOR_SERVICE);
                if (sm==null) return;
                android.hardware.Sensor sensor=sm.getDefaultSensor(android.hardware.Sensor.TYPE_GRAVITY);
                if(sensor==null) sensor=sm.getDefaultSensor(android.hardware.Sensor.TYPE_ACCELEROMETER);
                if(sensor==null || !sm.registerListener(gcTilt,sensor,android.hardware.SensorManager.SENSOR_DELAY_UI)) return;
                gcLensManager=sm;
            }
            gcLensHandler.postDelayed(this,350);
        }
    };
    public int gcGlassLight() {
        long now=android.os.SystemClock.uptimeMillis();
        if (gcLensUntil-now < 360) {
            gcLensUntil=now+850;
            gcLensHandler.removeCallbacks(gcLensLease);
            gcLensHandler.post(gcLensLease);
        }
        return gcLensVector;
    }
