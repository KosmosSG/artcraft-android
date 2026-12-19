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
            if let Some(reason) = wheel_block_reason {
                self.stylus_wheel.notify(reason);
                ctx.request_repaint();
            }''')
    # Use the same last-pass overlay ownership as upstream keyboard shortcuts.
    # A workspace panel in the icon column is modeless, even with a popup rank.
    s=one(s,'''        let wheel_blocked = self.inner.session.active().is_none()
            || self.inner.session.tool_wants_text() || ctx.text_edit_focused()
            || self.inner.android_dialog_open() || self.inner.ui.palette_open
            || egui::Popup::is_any_open(ctx);''','''        let wheel_block_reason = self.inner.android_pen_block_reason(ctx);
        let wheel_blocked = wheel_block_reason.is_some();''')
    ui=root/"source/vectorcraft/crates/ui-egui/src"
    lib=ui/"lib.rs"
    api=lib.read_text()
    assert "self.dialog_open(OpenFilter::Modal, false)" in api
    assert "flyouts || !panel_docking::panel_layer(self, e.id)" in api
    api+='''
impl VectorcraftApp {
    /// Dock panel flyouts leave commands available. Real modal dialogs, command
    /// palettes, active text fields and dropdowns keep exclusive input.
    #[cfg(any(target_os = "android", test))]
    #[doc(hidden)]
    pub fn android_pen_block_reason(&self, ctx: &egui::Context) -> Option<&'static str> {
        if self.session.active().is_none() {
            Some("Open a document to use the stylus wheel.")
        } else if self.dialog_has_keys() || self.ui.palette_open || egui::Popup::is_any_open(ctx) {
            Some("Close the menu or dialog to use the stylus wheel.")
        } else if self.session.tool_wants_text() || ctx.text_edit_focused() {
            Some("Finish editing text to use the stylus wheel.")
        } else {
            None
        }
    }
}
'''
    lib.write_text(api)
    tests=ui/"panel_docking/tests.rs"
    tests.write_text(tests.read_text()+'''
#[test]
fn android_pen_align_flyout_keeps_wheel_available() {
    let mut h = Harness::new();
    assert_eq!(h.app.android_pen_block_reason(&h.ctx), None);
    h.click(h.icon("transform").expect("Transform icon").center());
    h.frames(2);
    h.click(h.tab("align").expect("Align tab").center());
    h.frames(2);
    assert_eq!(flyout_tab(&h.layout(), "transform").as_deref(), Some("align"));
    assert!(h.app.ui.open_panel.is_some());
    assert!(h.app.any_dialog_open(), "reproduce the previous broad popup check");
    assert_eq!(h.app.android_pen_block_reason(&h.ctx), None);
    h.app.ui.palette_open = true;
    assert!(h.app.android_pen_block_reason(&h.ctx).is_some());
}

#[test]
fn android_pen_text_field_blocks_wheel_until_canvas_focus() {
    let mut h = Harness::new();
    h.app.run("window.panel", json!({"panel": "layers"})).unwrap();
    h.frames(3);
    let field = h.text_field("Search layers").expect("Layers search");
    h.click(field);
    h.frames(2);
    assert!(h.app.android_pen_block_reason(&h.ctx).is_some());
    let canvas = h.canvas();
    h.click(canvas.right_bottom() - vec2(20.0,20.0));
    h.frames(2);
    assert_eq!(h.app.android_pen_block_reason(&h.ctx),None);
}

#[test]
fn android_pen_modal_still_blocks_wheel() {
    let mut h = Harness::new();
    crate::menus::invoke(&mut h.app, "view.rotate", json!({}));
    assert!(h.app.android_pen_block_reason(&h.ctx).is_some());
}
''')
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
