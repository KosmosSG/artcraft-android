from pathlib import Path
import subprocess
import json

PIN = "c81dc5608eb54a4c3ab3894ac1bc4401a1c1befe"

def once(s, anchor, new):
    if s.count(anchor)!=1:
        raise ValueError(f"egui bridge anchor drift: {anchor[:85]}")
    return s.replace(anchor,new,1)

def extract(s,a,b):
    start=s.index(a)
    return s[start:s.index(b,start)]

def patch(root):
    fork=root.parent/"egui-source"
    assert subprocess.check_output(["git","-C",str(fork),"rev-parse","HEAD"],text=True).strip()==PIN
    ui=(fork/"crates/egui-winit/src/lib.rs").read_text()
    path=root/"vendor/egui-winit/src/lib.rs"
    code=path.read_text()
    anchor="/// Update the given viewport info"
    code=once(code,anchor,extract(ui,"/// The inner size and outer position of a window",anchor)+anchor)
    anchor="pub fn create_winit_window_attributes("
    code=once(code,anchor,"""pub fn create_winit_window_attributes_with_startup_notify(
    egui_ctx: &egui::Context,
    viewport_builder: ViewportBuilder,
    _startup_notify: bool,
) -> winit::window::WindowAttributes {
    create_winit_window_attributes(egui_ctx, viewport_builder)
}

"""+anchor)
    anchor="/// Handles the integration between egui and a winit Window."
    code=once(code,anchor,extract(ui,"/// A token captured with a native key press.",anchor)+anchor)
    anchor="    egui_input: egui::RawInput,"
    code=once(code,anchor,anchor+"\n    native_key_tokens: Vec<NativeKeyToken>,")
    anchor="            egui_input,"
    code=once(code,anchor,anchor+"\n            native_key_tokens: Vec::new(),")
    anchor="    pub fn egui_input_mut(&mut self) -> &mut egui::RawInput {"
    code=once(code,anchor,anchor+"\n        self.native_key_tokens.clear();")
    anchor="    pub fn take_egui_input(&mut self, window: &Window) -> egui::RawInput {"
    code=once(code,anchor,extract(ui,anchor,"    fn take_input(&mut self, window: &Window)")+ "    fn take_input(&mut self, window: &Window) -> egui::RawInput {")
    methods=extract(ui,"    /// Handles a window event and captures a token","    /// Call this when there is a new event.")
    code=once(code,"impl State {","impl State {\n"+methods)
    code=once(code,"        taskbar: _taskbar,", "        taskbar: _taskbar,\n        tool_window: _,")
    code=once(code,"impl State {","""impl State {
    /// Respect the app's hover gate while keeping continuous drag redraws.
    pub fn mouse_motion_needs_repaint(&self) -> bool {
        self.any_pointer_button_down || self.simulate_touch_screen ||
            self.pointer_pos_in_points.is_none_or(|pos|
                self.egui_ctx.pointer_move_needs_pass(self.viewport_id, Some(pos), pos))
    }
""")
    path.write_text(code)
    # Update the renderer and its screenshot queue as a unit. Drop the old
    # Surface before claiming another native Android window connection.
    gpu=root/"vendor/egui-wgpu/src"
    files=["lib.rs","capture.rs","winit.rs","renderer.rs","egui.wgsl"]
    for f in files:
        s=(fork/"crates/egui-wgpu/src"/f).read_text()
        if f=="winit.rs":
            start=s.index("        let surface = self.instance.create_surface(Arc::clone(window))?;",s.index("    fn recreate_surface("))
            end=s.index("        Ok(())",start)
            block=s[start:end]
            for field in ("window_width","window_height","resizing"):
                block=once(block,"old_state."+field,field)
            s=s[:start]+"""        let (window_width, window_height, resizing) =
            (old_state.window_width, old_state.window_height, old_state.resizing);
        log::info!("egui-wgpu: dropping the lost surface of {viewport_id:?} (Android)");
        drop(old_state);
"""+block+s[end:]
            for fcn in ("has_surface","set_window_checked","set_viewport_transparent","init_render_state_without_surface","viewport_transparent"):
                assert "fn "+fcn+"(" in s
        (gpu/f).write_text(s)
    report=root.parent/"candidate-build-diagnostics/eframe-api-port.json"
    report.parent.mkdir(exist_ok=True)
    report.write_text(json.dumps(dict(egui_pin=PIN,android_lost_surface_guard=True,gpu_sources=files,native_key_tokens=True)))
    print("PASS: pinned eframe geometry, visibility, checked surface and transparency APIs staged; Android input and lost-surface guards retained")

if __name__=="__main__":
    root=Path("reference")
    # The legacy rstar 0.12 workaround breaks upstream's rstar 0.14.
    builder=root/"lib/build-common.sh"
    sh=builder.read_text()
    block=extract(sh,"    # Fix rstar 0.12 API","    # Fix quick-xml into_inner() API")
    builder.write_text(once(sh,block,""))
    patch(root)
