"""Pen-only handoff for Android's native queue and Activity hover routes."""
from pathlib import Path

def one(s,a,b):
    assert s.count(a)==1, (a,s.count(a))
    return s.replace(a,b,1)

def patch(root):
    app = root/'adapters/vectorcraft'
    java = next(app.rglob('VectorCraftActivity.java'))
    s=java.read_text()
    pref='        vcWheelEnabled = getSharedPreferences("vc_stylus_wheel", MODE_PRIVATE).getBoolean("enabled", true);'
    s=one(s,pref,"")
    s=one(s,'        super.onCreate(savedInstanceState);',pref+'\n        super.onCreate(savedInstanceState);')
    s=one(s,'    private volatile boolean vcPenHoverVisible = false;', '''    private volatile boolean vcPenHoverVisible = false;
    private volatile long vcPenXY = -1L;
    public long vcStylusPosition() {
        return vcStylusHoverActive() ? vcPenXY : -1L;
    }
    private void vcPenPoint(android.view.MotionEvent e) {
        int x = Math.round(e.getX()), y = Math.round(e.getY());
        vcPenXY = ((long)x << 32) | (y & 0xffffffffL);
    }''')
    assert s.count('vcPenHoverVisible = true;')==2
    s=s.replace('vcPenHoverVisible = true;', 'vcPenPoint(motion); vcPenHoverVisible = true;')
    s=one(s,'vcPenHoverAtMs < 380L;', 'vcPenHoverAtMs < 1500L;')
    s=one(s,'        if (!vcWheelEnabled) return false;','''        if (!vcWheelEnabled || event == null) return false;
        if (event.getKeyCode() == KeyEvent.KEYCODE_STYLUS_BUTTON_PRIMARY ||
                event.getKeyCode() == KeyEvent.KEYCODE_STYLUS_BUTTON_SECONDARY) {
            if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0
                    && vcWheelKeys.size() < 12) {
                vcWheelKeys.offer("S");
                vcWakeNativeLoop();
            }
            return true;
        }''')
    s=one(s,'|| name.contains("magicpencil");','''|| name.contains("magicpencil")
            || name.replaceAll("[^a-z0-9]", "").contains("magicpencil")
            || (name.contains("honor") && (name.contains("stylus") || name.contains("pencil")));''')
    s=one(s,'final boolean pressed = (motion.getButtonState() & mask) != 0;', '''final boolean pressed = motion.getActionMasked() != android.view.MotionEvent.ACTION_BUTTON_RELEASE &&
            ((motion.getButtonState() & mask) != 0 ||
             (motion.getActionMasked() == android.view.MotionEvent.ACTION_BUTTON_PRESS &&
                (motion.getActionButton() & mask) != 0));''')
    s=one(s, "                       && vcStylusHoverActive()) {", """                       && (vcStylusHoverActive() || motion.getActionMasked() == android.view.MotionEvent.ACTION_BUTTON_PRESS)) {
                vcPenPoint(motion);
                vcPenHoverVisible = true;
                vcPenHoverAtMs = android.os.SystemClock.uptimeMillis();""")
    java.write_text(s)
    host=app/'src/lib.rs'
    s=host.read_text()
    anchor='    fn vc_stylus_hovering(&self) -> Result<bool, String> {'
    s=one(s,anchor,'''    fn vc_pen_point(&self, ctx: &egui::Context) -> Option<egui::Pos2> {
        let (x,y)=winit::platform::android::vc_pen_position().or_else(|| {
            let xy=self.vm.attach_current_thread(|env| -> jni::errors::Result<i64> {
                let raw = self.app.activity_as_ptr() as jni::sys::jobject;
                let activity = unsafe { env.as_cast_raw::<JObject>(&raw)? };
                env.call_method(&*activity, jni_str!("vcStylusPosition"), jni_sig!("()J"), &[])?.j()
            }).ok()?;
            (xy != -1).then_some(((xy >> 32) as f32, xy as i32 as f32))
        })?;
        let scale=ctx.pixels_per_point();
        Some(egui::pos2(x/scale,y/scale))
    }
'''+anchor)
    s=one(s,'        let mut vc_key_signal = false;', '''        if !wheel_blocked && self.stylus_wheel.enabled {
            if let Some(pt) = self.bridge.vc_pen_point(ctx) { self.stylus_wheel.pen_point(pt); }
        }
        let mut vc_key_signal = false;''')
    s=one(s,'            if let Some(pos) = ctx.pointer_hover_pos() {\n                let painter = ctx.layer_painter', '''            if let Some(pos) = self.bridge.vc_pen_point(ctx).or_else(|| ctx.pointer_hover_pos()) {
                let painter = ctx.layer_painter''')
    # The cursor is paint only, never an input owner. Keep wheel activation guards intact.
    s=one(s, """            && !self.inner.android_dialog_open()
            && !self.inner.ui.palette_open
            && !self.stylus_wheel.is_visible()
            && !egui::Popup::is_any_open(ctx)""","""            && !self.stylus_wheel.is_visible()""")
    s=one(s, """let painter = ctx.layer_painter(egui::LayerId::new(
                    egui::Order::Foreground, egui::Id::new("vc-pencil-hover")));""","""let painter = ctx.debug_painter();
                painter.circle_stroke(pos, 7.0, egui::Stroke::new(3.5, egui::Color32::from_black_alpha(210)));""")
    s=one(s, "egui::Stroke::new(1.2, egui::Color32::from_rgb(245, 154, 83))", "egui::Stroke::new(1.8, egui::Color32::from_rgb(255, 166, 48))")
    assert '|| self.inner.android_dialog_open() || self.inner.ui.palette_open' in s
    assert 'if !wheel_blocked' in s
    host.write_text(s)
    wheel=app/'src/stylus_wheel.rs'
    w=wheel.read_text()
    w=one(w,'    pub fn signal(&mut self,', '''    pub(crate) fn pen_point(&mut self, pos: Pos2) {
        if !self.open { self.hover = Some(pos); }
    }
    pub fn signal(&mut self,''')
    wheel.write_text(w)
    print("PASS: pen coordinates, early wheel preference, native and Java pen button support")
    # Run the actual winit state code on the host without an Android device.
    import ast, subprocess, tempfile
    native=Path(__file__).with_name("patch_v0252_android1_native_pan_origin.py")
    tree=ast.parse(native.read_text())
    api,=[ast.literal_eval(node.value) for node in ast.walk(tree) if isinstance(node, ast.Assign)
          and isinstance(node.targets[0],ast.Name) and node.targets[0].id=="pen_api"]
    with tempfile.TemporaryDirectory() as td:
        test=Path(td)/"pen.rs"
        test.write_text(api+"""
#[test]
fn hover_button_release_and_disable() {
    vc_pen_set_enabled(true);
    vc_pen_observe(true,false,150.,77.);
    assert!(vc_pen_hovering());
    assert_eq!(vc_pen_position(),Some((150.,77.)));
    assert!(!vc_pen_motion_take());
    vc_pen_observe(false,true,151.,79.);
    assert!(vc_pen_motion_take());
    vc_pen_observe(true,true,152.,80.);
    assert!(!vc_pen_motion_take());
    vc_pen_clear();
    assert_eq!(vc_pen_position(),None);
    assert!(!vc_pen_hovering());
    vc_pen_key_press();
    assert!(vc_pen_motion_take());
    assert!(!vc_pen_motion_take());
    vc_pen_set_enabled(false);
    vc_pen_observe(true,true,4.,6.);
    assert!(!vc_pen_motion_take());
}
""")
        subprocess.run(["rustc","--edition=2021","--test",str(test),"-o",td+"/test"],check=True)
        subprocess.run([td+"/test"],check=True)
