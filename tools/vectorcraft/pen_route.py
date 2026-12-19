from pathlib import Path
import subprocess, tempfile
from pen_input import one

def patch(root, test=True):
    lib=Path(__file__).with_name("pen_button.rs")
    if test:
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["rustc","--edition=2021","--test","--cfg",'feature="native-activity"',str(lib),"-o",d+"/pen"],check=True)
            subprocess.run([d+"/pen"],check=True)
    target=root/"tools/stylus_native.rs"
    assert 'fn vc_stylus_native_capture(' in target.read_text()
    target.write_text(lib.read_text())
    hook=root/"tools/patch_android8_wheel_touch.py"
    h=hook.read_text()
    h=one(h,'if crate::vc_stylus_native_capture(id, code, action, repeat) {','''let source = unsafe { ndk_sys::AInputEvent_getSource(raw) } as i32;
                    if crate::vc_stylus_native_capture(id, code, action, repeat, source) {''')
    anchor="                if let ndk::event::InputEvent::KeyEvent(ref key) = ndk_event {"
    h=one(h,anchor,'''                if let ndk::event::InputEvent::MotionEvent(ref motion) = ndk_event {
                    let raw=motion.ptr().as_ptr();
                    let id=unsafe { ndk_sys::AInputEvent_getDeviceId(raw) };
                    let action=unsafe { ndk_sys::AMotionEvent_getAction(raw) } & 255;
                    let source=unsafe { ndk_sys::AInputEvent_getSource(raw) } as i32;
                    let tool=if unsafe { ndk_sys::AMotionEvent_getPointerCount(raw) }>0 {
                        unsafe { ndk_sys::AMotionEvent_getToolType(raw,0) }
                    } else { 0 };
                    let pen=matches!(tool,2|4) || source & 0xc000 != 0;
                    if pen && matches!(action,7|9|11) {crate::vc_hover_device(id);}
                    if action==11 && pen {
                        let mask=unsafe { ndk_sys::AMotionEvent_getButtonState(raw) };
                        if mask & (2|32|64)!=0 && crate::vc_stylus_native_capture(id,20,0,0,source) {
                            queue.finish_event(ndk_event,true);
                            return true;
                        }
                    }
                }
'''+anchor)
    hook.write_text(h)
    app=root/"adapters/vectorcraft"
    j=next(app.rglob("VectorCraftActivity.java"))
    s=j.read_text()
    s=one(s,"    public String vcStylusDeviceIds() {",'''    // Only an explicit pairing request can select a separate pen remote.
    public String vcPenRemotes() {
        StringBuilder ids = new StringBuilder();
        for (int id : android.view.InputDevice.getDeviceIds()) {
            android.view.InputDevice d = android.view.InputDevice.getDevice(id);
            if (id <= 0 || d == null || d.isVirtual() ||
                d.getKeyboardType() == android.view.InputDevice.KEYBOARD_TYPE_ALPHABETIC ||
                d.supportsSource(android.view.InputDevice.SOURCE_MOUSE) ||
                d.supportsSource(android.view.InputDevice.SOURCE_TOUCHPAD)) continue;
            if (ids.length() > 0) ids.append(',');
            ids.append(id);
        }
        return ids.toString();
    }
    public String vcStylusDeviceIds() {''')
    s=one(s,'if (d == null || !vcIsMagicPencil(d)) return false;', '''if (!vcIsMagicPencil(d) && (event.getSource() & 0xc000) == 0) return false;''')
    a=s.index("    private boolean vcStylusIntercept(KeyEvent event)")
    b=s.index("    private final java.util.concurrent.atomic.AtomicLong vcTraceActivityKeys",a)
    part=one(s[a:b],"if (event.getAction() == KeyEvent.ACTION_UP && event.getRepeatCount() == 0) {","""if ((event.getAction() == KeyEvent.ACTION_DOWN || event.getAction() == KeyEvent.ACTION_UP)
                && event.getRepeatCount() == 0) {""")
    j.write_text(s[:a]+part+s[b:])
    host=app/"src/lib.rs"
    s=host.read_text()
    begin=s.index("    fn vc_stylus_device_ids(")
    end=s.index("    fn vc_document_changed(",begin)
    s=s[:begin]+s[begin:end].replace("vc_stylus_device_ids","vc_pen_remotes").replace("vcStylusDeviceIds","vcPenRemotes")+s[begin:]
    s=one(s,'        if menu & 512 != 0 {','''        if menu & 1024 != 0 {
            if self.stylus_wheel.enabled || self.bridge.vc_stylus_set_enabled(true).is_ok() {
                self.stylus_wheel.toggle(true,ui.ctx());
                android_activity::vc_stylus_configure(true,&self.bridge.vc_stylus_device_ids().unwrap_or_default());
                android_activity::vc_button_pair(&self.bridge.vc_pen_remotes().unwrap_or_default());
                self.stylus_wheel.notify("Hover over canvas and press pen button within 15s");
            }
        }
        if menu & 512 != 0 {''')
    s=one(s,'        for code in android_activity::vc_stylus_native_take() {','''        for code in android_activity::vc_stylus_native_take() {
            if code == 100 {
                self.stylus_wheel.notify("Stylus button paired for this session");
                ctx.request_repaint();
                continue;
            }
            if wheel_blocked {
                self.stylus_wheel.notify("Pen detected. Close menus or finish editing first.");
                ctx.request_repaint();
            }''')
    host.write_text(s)
    wheel=app/"src/stylus_wheel.rs"
    w=one(wheel.read_text(),"    fn notify(&mut self,","    pub(crate) fn notify(&mut self,")
    wheel.write_text(w)
    menus=root/"source/vectorcraft/crates/ui-egui/src/menus.rs"
    m=menus.read_text()
    anchor='                if ui.button("Customization").clicked() {'
    m=one(m,anchor,'''                if ui.button("Pair Stylus Button").clicked() {
                    ANDROID_MENU_BITS.fetch_or(1024, std::sync::atomic::Ordering::AcqRel);
                    ui.close();
                }
'''+anchor)
    menus.write_text(m)
    print("PASS: installed press/release pen routing, device checks and session pairing")
