"""Transplant the reconstructed production adapter onto the pinned new UI.
All paths are disposable. Keep baseline Java, JNI, updater, stylus and diagnostics.
"""
from pathlib import Path
from patch_v0252_android1_ime_lifecycle import patch as ime_lifecycle
from patch_v0252_android1_pointer_repaint import patch as pointer_repaint
from patch_v0253_eframe_apis import patch as eframe_apis
from patch_v0253_android_dialogs import patch as android_dialogs
from patch_v0253_save_preview_escape import patch as save_preview_escape
import argparse
import shutil
import subprocess
import re
from patch_v0252_android1_host_runtime import CHANGES
from patch_v0252_android1_canvas_input import patch as canvas_input
from patch_v0252_android1_native_pan_consumer import patch as pan_consumer
from patch_v0252_android1_performance import patch as performance
from bind_v0252_android1_craft_libs import bind as bind_craft

HERE = Path(__file__).resolve().parent

def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f"expected one migration anchor, got {s.count(old)}: {old[:100]!r}")
    return s.replace(old, new, 1)

def span(s, start, end, replacement):
    if s.count(start) != 1:
        raise ValueError(f"ambiguous span start {start!r}")
    i = s.index(start)
    j = s.index(end, i + len(start))
    return s[:i] + replacement + s[j:]

def host(root):
    path = root / "adapters/vectorcraft/src/lib.rs"
    s = path.read_text()
    for i in [0,1,2,3,4,6,7,8,9,11,16,17]:
        _, old, new = CHANGES[i]
        s = once(s, old, new)
    s = span(s, "/// A MIME type for an open dialog", "fn mime_for_name(", "")
    s = once(s, "        self.inner.logic(ctx);", "        self.host_files.pump(ctx);\n        self.inner.tick(ctx);\n        embed::logic(ctx, || self.inner.close_decision());")
    s = once(s, "        Box::new(move |_cc| {", CHANGES[15][2].split("            let mut app = VectorcraftApp::new(")[0].rstrip())
    s = once(s, "    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {", "    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {\n        embed::before_ui(ui.ctx(), _frame);")
    s = span(s, "        // Always consume the native provenance once per frame", "        // Compare immutable document UIDs", "")
    s = span(s, "        // The Android winit backend delivers precise two-finger / touchpad", "        // Trigger high-refresh redraws only during actual gestures", "        // Native packet-local remapping is applied in the pinned egui-winit callback.\n")
    s = once(s, "        self.inner.raw_input_hook(ctx, raw);", "        self.inner.raw_input(ctx, raw);")
    s = once(s, "    }\n\n    fn ui(&mut self, ui: &mut egui::Ui, _frame:", "        embed::before_input(ctx, |out| self.inner.frame_input(out));\n    }\n\n    fn ui(&mut self, ui: &mut egui::Ui, _frame:")
    s = once(s, 'self.inner.ui.dialog.as_ref()\n                .and_then(|d| d.fields.get("uid"))\n                .and_then(serde_json::Value::as_u64)', "self.inner.android_save_changes_uid()")
    s = once(s, 'self.inner.ui.dialog.as_ref()\n                    .map(|d| d.kind.as_str()).unwrap_or("none")', "self.inner.android_dialog_kind()")
    s = once(s, 'self.inner.ui.dialog.as_ref().is_some_and(|dialog|\n            dialog.kind == "saveChanges")', "self.inner.android_save_changes_open()")
    s = once(s, 'self.inner.ui.dialog.as_ref().is_some_and(|d| d.kind == "saveChanges")', "self.inner.android_save_changes_open()")
    assert s.count('self.inner.ui.dialog.as_ref().map(|d|d.kind.as_str()).unwrap_or("none")') == 2
    s = s.replace('self.inner.ui.dialog.as_ref().map(|d|d.kind.as_str()).unwrap_or("none")', "self.inner.android_dialog_kind()")
    s = once(s, "self.inner.ui.dialog.is_some()", "self.inner.android_dialog_open()")
    s = once(s, "self.inner.ui.dialog.is_none()", "!self.inner.android_dialog_open()")
    # Counters are diagnostics only; scoped callback identity is not a frame counter.
    s = once(s, "winit::platform::android::vc_glass_pan_total()", "winit::platform::android::vc_glass_pan_total()")
    assert "self.inner.ui.dialog" not in s and "self.inner.canvas_rect" not in s and "vc_glass_pan_take()" not in s
    for i in [18,19]:
        p, old, new = CHANGES[i]
        target = root / p
        target.write_text(once(target.read_text(), old, new))
    path.write_text(s)
    shutil.copyfile(HERE / "android_host_v0252.rs", path.with_name("android_host_v0252.rs"))
    print("PASS: protected adapter migrated, existing Java/JNI/IME/stylus and secure updater retained")

def port_tooling_trace(root, baseline):
    """Port diagnostic counters to v0.26.0's split preview pipeline.
    Keep upstream sampled previews, panic handling and commit/cancel semantics.
    """
    p = root / "source/vectorcraft/crates/engine/src/tooling.rs"
    s = p.read_text()
    old = (baseline / "crates/engine/src/tooling.rs").read_text()
    for name in ("TOOL_TEXT_CALLS", "EDIT_GENERATED", "EDIT_DEFERRED", "EDIT_ACCEPTED", "EDIT_REJECTED"):
        assert "android_typing_trace::" + name in old, "Missing baseline trace " + name
    s = once(s, "        let acts = self.with_tool_cx(view, |t, cx| t.text_input(cx, text));", """        let acts = self.with_tool_cx(view, |t, cx| {
            crate::android_typing_trace::bump(&crate::android_typing_trace::TOOL_TEXT_CALLS);
            t.text_input(cx, text)
        });""")
    s = once(s, "                Action::Preview(cmd, p) => {", """                Action::Preview(cmd, p) => {
                    if cmd == "text.editRange" { crate::android_typing_trace::bump(&crate::android_typing_trace::EDIT_GENERATED); }""")
    s = once(s, "                            it.preview = Some((cmd, p));", """                            if cmd == "text.editRange" { crate::android_typing_trace::bump(&crate::android_typing_trace::EDIT_DEFERRED); }
                            it.preview = Some((cmd, p));""")
    # The actual preview is now in run_preview rather than inline.
    start = s.index("    fn run_preview(")
    stop = s.index("\n    /// With Real-time Drawing off", start)
    part = s[start:stop]
    part = once(part, "            Ok(v) => {", """            Ok(v) => {
                if cmd == "text.editRange" { crate::android_typing_trace::bump(&crate::android_typing_trace::EDIT_ACCEPTED); }""")
    part = once(part, '            Err(e) => log::warn!("preview {cmd}: {e}"),', """            Err(e) => {
                if cmd == "text.editRange" {
                    crate::android_typing_trace::bump(&crate::android_typing_trace::EDIT_REJECTED);
                    ui.push(UiRequest::Status("Text edit rejected; copy Keyboard Diagnostics.".into()));
                }
                log::warn!("preview {cmd}: {e}");
            },""")
    s = s[:start] + part + s[stop:]
    # Real-time drawing disabled takes the deferred preview branch on Commit.
    start = s.index("                Action::Commit => {", s.index("    fn run_tool_actions("))
    stop = s.index("                Action::Cancel => {", start)
    part = s[start:stop]
    part = once(part, "                            Ok(v) => {", """                            Ok(v) => {
                                if cmd == "text.editRange" { crate::android_typing_trace::bump(&crate::android_typing_trace::EDIT_ACCEPTED); }""")
    part = once(part, "                            Err(e) => {", """                            Err(e) => {
                                if cmd == "text.editRange" {
                                    crate::android_typing_trace::bump(&crate::android_typing_trace::EDIT_REJECTED);
                                    ui.push(UiRequest::Status("Text edit rejected; copy Keyboard Diagnostics.".into()));
                                }""")
    s = s[:start] + part + s[stop:]
    assert "self.take_tool_panic()?;" in s and "self.sampled_preview" in s
    p.write_text(s)
    print("PASS: v0.26.0 tooling trace explicitly ported; new sampled preview pipeline retained")


def ui(root, baseline):
    src = root / "source/vectorcraft/crates/ui-egui/src"
    old = baseline / "crates/ui-egui/src"
    # Copy only clean three-way patches for trace and action IDs.
    for rel in ("crates/engine/src/lib.rs",
                "crates/ui-egui/src/menus/run.rs", "crates/ui-egui/src/menus/state.rs"):
        before = subprocess.check_output(["git","-C",str(baseline),"show","HEAD:"+rel])
        target = root / "source/vectorcraft" / rel
        import tempfile
        with tempfile.NamedTemporaryFile() as temp:
            temp.write(before); temp.flush()
            result = subprocess.run(["git","merge-file","-p",str(target),temp.name,str(baseline/rel)],capture_output=True)
        # Both versions insert a branch at the start of checked(). Keep Android
        # command checks first and keep the 0.26 dynamic-label rule for all other IDs.
        if rel.endswith("/menus/state.rs") and result.returncode == 1:
            merged = result.stdout.decode()
            conflict = re.search(r"(?ms)^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n", merged)
            if conflict and merged.count("<<<<<<< ") == 1:
                upstream, android = conflict.groups()
                assert upstream == '    if super::labels::flips_label(id) {\n        return None;\n'
                assert android.startswith('    #[cfg(target_os = "android")]\n    match id {')
                assert all("android.vectorcraft."+item in android for item in ("touchPad","stylusWheel","startupUpdates"))
                target.write_text(merged[:conflict.start()] + android + "    }\n" + upstream + merged[conflict.end():])
                continue
        if result.returncode != 0:
            # Keep conflicts visible rather than silently choosing an entire side.
            print(f"MERGE CONFLICT: {rel}", flush=True)
            for match in re.finditer(rb"(?ms)^<<<<<<< .*?^>>>>>>> [^\n]*", result.stdout):
                print(match.group().decode("utf-8", errors="replace"), flush=True)
            result.check_returncode()
        target.write_bytes(result.stdout)
    port_tooling_trace(root, baseline)
    shutil.copyfile(baseline / "crates/engine/src/android_typing_trace.rs", root / "source/vectorcraft/crates/engine/src/android_typing_trace.rs")
    menus = (old/"menus.rs").read_text()
    bridge = menus[menus.index("// Android-only one-shot requests"):menus.index("#[derive(Clone, Debug)]")]
    icon = menus[menus.index("// Compact Android top-left Vc menu"):menus.index('#[cfg(not(target_arch = "wasm32"))]\npub(crate) use bar::menu_open;')]
    icon = once(icon, "    let tree = tree::menu_tree_named(app.session.prefs.font_names_in_english);\n    if tree.iter().any(|(name, _)| *name == \"Vc\") {", "    {")
    wheel = menus[menus.index('#[cfg(target_os = "android")]\nstatic ANDROID_WHEEL_ENABLED:'):]
    path=src/"menus.rs"
    path.write_text(path.read_text()+"\n"+bridge+"\n"+icon+"\n"+wheel)
    p=src/"menus/state.rs"
    s=p.read_text()
    s=once(s,"pub(crate) fn why_off(app: &VectorcraftApp, id: &str) -> Option<Option<String>> {",'''pub(crate) fn why_off(app: &VectorcraftApp, id: &str) -> Option<Option<String>> {
    #[cfg(target_os = "android")]
    if matches!(id, "android.vectorcraft.fontImport" | "android.vectorcraft.fontFolder" |
        "android.vectorcraft.fontRefresh" | "android.vectorcraft.updates" |
        "android.vectorcraft.startupUpdates" | "android.vectorcraft.touchPad" |
        "android.vectorcraft.diagnostics" | "android.vectorcraft.keyboardDiagnostics" |
        "android.vectorcraft.stylusWheel" | "android.vectorcraft.stylusWheelCustomize") {
        return None;
    }''')
    p.write_text(s)
    p=src/"chrome.rs"
    s=p.read_text()
    s=once(s,"    if !matches!(WindowHost::of(ui.ctx()).frame(), Frame::Native) {",'''    #[cfg(target_os = "android")]
    {
        let ctx = ui.ctx().clone();
        let key = egui::Id::new("vc-android-brand-texture");
        let texture = ctx.data(|d| d.get_temp::<egui::TextureHandle>(key)).unwrap_or_else(|| {
            let tex = ctx.load_texture("vc-android-brand", (*brand::image()).clone(), egui::TextureOptions::LINEAR);
            ctx.data_mut(|d| d.insert_temp(key, tex.clone()));
            tex
        });
        let mark = ui.add(egui::Image::new((texture.id(), egui::vec2(18.,18.))).sense(egui::Sense::click()));
        menus::android_vc_menu(app, &mark);
    }
    #[cfg(not(target_os = "android"))]
    if !matches!(WindowHost::of(ui.ctx()).frame(), Frame::Native) {''')
    p.write_text(s)
    p=src/"menus/tree.rs"
    s=p.read_text()
    # Keep native menu tree, with the baseline's Android items registered in their normal locations.
    s=once(s,'                sub("Type Orientation", vec![c("Horizontal", "type.orientation.horizontal"), c("Vertical", "type.orientation.vertical")]),', '''                sub("Type Orientation", vec![c("Horizontal", "type.orientation.horizontal"), c("Vertical", "type.orientation.vertical")]),
                #[cfg(target_os = "android")]
                Sep,
                #[cfg(target_os = "android")]
                c("Import Font (.ttf / .otf)…", "android.vectorcraft.fontImport"),
                #[cfg(target_os = "android")]
                c("Select Shared Font Folder…", "android.vectorcraft.fontFolder"),
                #[cfg(target_os = "android")]
                c("Refresh Shared Fonts", "android.vectorcraft.fontRefresh"),''')
    s=once(s,'            let mut window_items = vec![\n                c("New Window", "window.newWindow"),','''            let mut window_items = vec![
                #[cfg(target_os = "android")]
                c("Touch Shortcut Pad", "android.vectorcraft.touchPad"),
                #[cfg(target_os = "android")]
                Sep,
                c("New Window", "window.newWindow"),''')
    s=once(s,'                c("Check for Updates…", "help.checkForUpdates"),','''                #[cfg(not(target_os = "android"))]
                c("Check for Updates…", "help.checkForUpdates"),
                #[cfg(target_os = "android")]
                c("Check for VectorCraft Updates", "android.vectorcraft.updates"),
                #[cfg(target_os = "android")]
                c("Check for Updates at Startup", "android.vectorcraft.startupUpdates"),
                #[cfg(target_os = "android")]
                c("Graphics Diagnostics…", "android.vectorcraft.diagnostics"),
                #[cfg(target_os = "android")]
                c("Keyboard Diagnostics…", "android.vectorcraft.keyboardDiagnostics"),''')
    p.write_text(s)
    p=src/"credits.rs"
    s=p.read_text()
    about=(old/"dialogs/about.rs").read_text()
    start=about.index('                3 => {\n')
    stop=about.index('                _ => about_tab(app, ui),',start)
    body=about[start:stop].splitlines()[1:-1]
    body="\n".join(line[16:] for line in body)
    s=once(s,"    let dialog = HostedAbout::new(about_info(app), credits());",'''    let dialog = HostedAbout::new(about_info(app), credits());
    #[cfg(target_os = "android")]
    let dialog = dialog.app_tab(about::AboutAppTab::new("updates", "Updates", android_updates_tab));''')
    p.write_text(s+'\n#[cfg(target_os = "android")]\nfn android_updates_tab(ui: &mut egui::Ui) {\n'+body+'\n}\n')
    p=src/"unsaved.rs"
    s=p.read_text()
    hosted = "h.open(HostedUnsavedChangesDialog::new(UnsavedChangesDialog::new(scope, name).remaining(remaining)));" in s
    if not hosted:
        s=once(s,"h.open(UnsavedChangesDialog::new(scope, name).remaining(remaining));",'''let dialog = UnsavedChangesDialog::new(scope, name).remaining(remaining);
        #[cfg(target_os = "android")]
        let dialog = dialog.document_wording(true);
        h.open(dialog);''')
    else:
        assert "use craft::ui::dialog::{HostedUnsavedChangesDialog, UnsavedChangesDialog};" in s
    base_len = len(s)
    s+='''

#[cfg(target_os = "android")]
impl VectorcraftApp {
    pub fn android_save_changes_open(&self) -> bool {
        self.closing.is_some() && self.dialogs().is_some_and(|d| d.with(|h| h.is_open::<UnsavedChangesDialog>()))
    }
    pub fn android_save_changes_uid(&self) -> Option<u64> {
        if self.android_save_changes_open() { self.session.active().map(|d| d.uid) } else { None }
    }
    pub fn android_dialog_kind(&self) -> &'static str {
        if self.android_save_changes_open() { "saveChanges" }
        else if self.android_dialog_open() { "other" } else { "none" }
    }
    pub fn android_owner_unsaved_key(&mut self, key: egui::Key) -> bool {
        if !self.android_save_changes_open() { return false; }
        let answer = match key {
            egui::Key::D => CloseAnswer::DontSave,
            egui::Key::C | egui::Key::Escape => CloseAnswer::Cancel,
            egui::Key::S => CloseAnswer::Save,
            _ => return false,
        };
        let Some(ctx) = self.ui_ctx.clone() else { return false; };
        let Some(dialogs) = self.dialogs() else { return false; };
        let accepted = dialogs.with(|h| {
            let Some(dialog) = h.get_mut::<UnsavedChangesDialog>() else { return false; };
            dialog.set_answer(answer);
            h.confirm::<UnsavedChangesDialog>(&ctx)
        });
        if accepted { pump(self, &ctx); }
        accepted
    }
}
'''
    if hosted:
        s = s[:base_len] + s[base_len:].replace("::<UnsavedChangesDialog>", "::<HostedUnsavedChangesDialog>")
    p.write_text(s)
    # Preserve the selected imported-text fallback without dropping new missing-font questions.
    p=root/"source/vectorcraft/crates/tools/src/text.rs"
    s=p.read_text()
    oldtext=(baseline/"crates/tools/src/text.rs").read_text()
    start=oldtext.index('        #[cfg(target_os = "android")]\n        let top_hit_parent')
    end=oldtext.index("        let lay = self.layout(t);",start)
    block=oldtext[start:end].split("        let Some(NodeKind::Text(t))")[0]
    assert "let text_id = h?.leaf" in block
    # Keep the new type_under and layout_point abstractions. Only the editable
    # imported-text hit fallback needs the mutable layout cache on Android.
    s=once(s,"        let (id, t) = Self::type_under(cx, p)?;\n        let local = Self::layout_point(cx, id, t, p)?;", """
        #[cfg(not(target_os = "android"))]
        let (id, t) = Self::type_under(cx, p)?;
        #[cfg(target_os = "android")]
        let (id, t) = {
        let opt = vectorcraft_doc::hit::HitOptions { type_path_only: false, area_type_interior: true, ..cx.hit_options() };
        let h = hit_test(cx.doc, p, opt);
""" + block + """
            (text_id, Self::text(cx, text_id)?)
        };
        let local = Self::layout_point(cx, id, t, p)?;""")
    p.write_text(s)
    print("PASS: baseline Vc menu, About update controls, native Save Changes and imported text lookup migrated")

def native(root):
    sh=root/"lib/build-common.sh"
    s=sh.read_text()
    s=once(s,'    python3 "$ROOT/tools/vectorcraft_glass_pan_source.py" "$SRC/vendor/winit" --winit',
              '    python3 "$ROOT/tools/patch_v0252_android1_native_pan_origin.py" "$SRC/vendor/winit"')
    for name in ("patch_v0252_android1_native_pan_origin.py","native_pan_origin_v0252.rs"):
        shutil.copyfile(HERE/name,root/"tools"/name)
    sh.write_text(s)
    # Only the actual backend dispatch may publish a token for the Java queue.
    # Do not write a separate, unsettled token from the Craft UI runtime.
    ime_lifecycle(root)
    pointer_repaint(root)
    # Upstream egui 0.37 adds the Windows-only tool_window viewport hint.
    # The Android builder has no such native window role; explicitly ignore
    # this field while retaining all other fields and input/lifecycle patches.
    vendor = root / "vendor/egui-winit/src/lib.rs"
    code = vendor.read_text()
    code = once(code, "        taskbar: _taskbar,\n",
                "        taskbar: _taskbar,\n        tool_window: _, // Windows-only viewport hint; Android ignores it.\n")
    vendor.write_text(code)
    print("PASS: egui v0.26.0 pinned viewport tool_window compatibility staged")
    eframe_apis(root)

def back_to_background(root):
    """Candidate-only Android Back handling; leave Ctrl+Q and native shutdown intact."""
    activity = root / "adapters/vectorcraft/java/com/artcraft/vectorcraft/VectorCraftActivity.java"
    java = activity.read_text()
    assert "void onBackPressed(" not in java, "Review existing Back handler"
    assert "registerOnBackInvokedCallback(" not in java, "Review existing Back callback"
    declaration = "public final class VectorCraftActivity extends NativeActivity {"
    java = once(java, declaration, declaration + """
    // API 33+ system Back (both edges); API 32 and below use onBackPressed.
    private android.window.OnBackInvokedCallback vcBackCallback;

    private void vcMoveTaskToBackground() {
        // No finish, quit command, or document-close operation.
        moveTaskToBack(true);
    }

    @Override
    public void onBackPressed() {
        vcMoveTaskToBackground();
    }

    private void vcRegisterBackCallback() {
        if (android.os.Build.VERSION.SDK_INT >= 33 && vcBackCallback == null) {
            vcBackCallback = this::vcMoveTaskToBackground;
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, vcBackCallback);
        }
    }

    private void vcAllowSystemEdgeBack() {
        if (android.os.Build.VERSION.SDK_INT >= 29) {
            View decor = getWindow().getDecorView();
            decor.setSystemGestureExclusionRects(java.util.Collections.emptyList());
            View content = decor.findViewById(android.R.id.content);
            if (content != null) content.setSystemGestureExclusionRects(java.util.Collections.emptyList());
        }
    }

    private void vcUnregisterBackCallback() {
        if (android.os.Build.VERSION.SDK_INT >= 33 && vcBackCallback != null) {
            getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(vcBackCallback);
            vcBackCallback = null;
        }
    }
""")
    java = once(java, "        super.onCreate(savedInstanceState);",
                "        super.onCreate(savedInstanceState);\n        vcRegisterBackCallback();\n        getWindow().getDecorView().post(this::vcAllowSystemEdgeBack);")
    java = once(java, "    protected void onDestroy() {",
                "    protected void onDestroy() {\n        vcUnregisterBackCallback();")
    # Android 13+ requires the opt-in on the generated Activity manifest.
    # Limit to the candidate's Java Activity, not any other builder application.
    generator = root / "lib/android_project.py"
    source = generator.read_text()
    manifest_anchor = '        for key, attr in ACTIVITY_ATTRS:'
    source = once(source, manifest_anchor, '''        if android_meta.get("package") == "com.artcraft.vectorcraft" and activity.get("name") in (".VectorCraftActivity", "com.artcraft.vectorcraft.VectorCraftActivity"):
            attrs.append('android:enableOnBackInvokedCallback="true"')
''' + manifest_anchor)
    assert java.count("moveTaskToBack(true);") == 1
    assert "PRIORITY_OVERLAY" not in java
    assert java.count("vcRegisterBackCallback();") == 1
    assert java.count("vcUnregisterBackCallback();") == 1
    activity.write_text(java)
    generator.write_text(source)
    print("PASS: VectorCraft Back moves task to background; API 33 callback and legacy fallback")


def stylus_wheel(root, baseline):
    wheel = root / "adapters/vectorcraft/src/stylus_wheel.rs"
    source = once(wheel.read_text(), "        let theme = vectorcraft_ui_egui::theme::Tokens::get(&ctx);\n", "")
    source = once(source, "vectorcraft_ui_egui::theme::Tokens::get(ui.ctx())", "ui.visuals()")
    palette = {
        "dark": "dark_mode", "panel": "panel_fill", "input": "extreme_bg_color",
        "input_border": "widgets.noninteractive.bg_stroke.color",
        "text": "text_color()", "text_dim": "weak_text_color()",
    }
    source = re.sub(r"\btheme\.(\w+)", lambda m: "theme." + palette[m[1]], source)
    wheel.write_text(once(source, "vectorcraft_ui_egui::icons::paint(", "vectorcraft_ui_egui::icons::paint_android_wheel("))

    # Keep the approved command artwork, including separate black/white arrow fills.
    ui = root / "source/vectorcraft/crates/ui-egui/src"
    # The upstream UI declares its SVG loader only for tests. The wheel also
    # installs it at Android startup, using the same workspace pin and features.
    manifest = ui.parent / "Cargo.toml"
    android_dependencies = """[target.'cfg(target_os = "android")'.dependencies]
egui_extras = { workspace = true }

"""
    manifest.write_text(once(manifest.read_text(), "[dev-dependencies]", android_dependencies + "[dev-dependencies]"))
    assets = ui / "android_wheel_icons"
    assets.mkdir()
    names = re.search(r'const ICONS: \[&str; 12\] = \[([^\]]+)\];', source)
    commands = re.findall(r'"([\w-]+)"', names[1])
    assert len(set(commands)) == 12
    arms = []
    for name in [*commands, "dc-arrow-fill"]:
        svg = (baseline / "assets/icons" / (name + ".svg")).read_text()
        svg = re.sub(r'stroke-width="[^"]+"', 'stroke-width="1.6"', svg.replace("currentColor", "white"))
        (assets / (name + ".svg")).write_text(svg)
        arms.append(f'        "{name}" => egui::include_image!("android_wheel_icons/{name}.svg"),')
    icons = ui / "icons.rs"
    icons.write_text(icons.read_text() + """
#[cfg(target_os = "android")]
pub use egui_extras::install_image_loaders as install_android_wheel_loaders;

pub fn paint_android_wheel(ui: &egui::Ui, name: &str, rect: egui::Rect, tint: egui::Color32) {
    let image = match name {
""" + "\n".join(arms) + """
        _ => return,
    };
    let fill = match name {
        "dc-selection" => Some(egui::Color32::BLACK),
        "dc-direct" => Some(egui::Color32::WHITE),
        _ => None,
    };
    if let Some(color) = fill {
        egui::Image::new(egui::include_image!("android_wheel_icons/dc-arrow-fill.svg"))
            .tint(color).fit_to_exact_size(rect.size()).paint_at(ui, rect);
    }
    egui::Image::new(image).tint(tint).fit_to_exact_size(rect.size()).paint_at(ui, rect);
}
""")
    host = root / "adapters/vectorcraft/src/lib.rs"
    anchor = "            let ctx = &cc.egui_ctx;"
    host.write_text(once(host.read_text(), anchor, anchor + "\n            vectorcraft_ui_egui::icons::install_android_wheel_loaders(ctx);"))


def device_regressions(root):
    """Android-only corrections from the owner's build #9 device feedback."""
    activity = root / "adapters/vectorcraft/java/com/artcraft/vectorcraft/VectorCraftActivity.java"
    java = activity.read_text()
    # Immersive sticky hides navigation and makes the first edge swipe reveal
    # system bars instead of delivering Back. Keep the status bar hidden but
    # let Android own the system navigation gesture area.
    java = once(java, "controller.hide(WindowInsets.Type.systemBars());",
        "controller.hide(WindowInsets.Type.statusBars());\n                controller.show(WindowInsets.Type.navigationBars());")
    java = once(java, "WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE",
        "WindowInsetsController.BEHAVIOR_DEFAULT")
    # Earlier Android overlays insert lifecycle work after the fullscreen call.
    # Scope the patch to the actual focus callback, not an adjacent comment.
    focus = re.search(r"(?m)^    public void onWindowFocusChanged\(boolean \w+\) \{", java)
    if focus is None:
        raise ValueError("Reconstructed Activity missing focus callback")
    stop = re.search(r"(?m)^    \}", java[focus.end():])
    if stop is None:
        raise ValueError("Cannot delimit Activity focus callback")
    end = focus.end() + stop.end()
    body = java[focus.start():end]
    body = once(body, "            applyImmersiveFullscreen();",
                "            applyImmersiveFullscreen();\n            vcAllowSystemEdgeBack();")
    java = java[:focus.start()] + body + java[end:]
    java = once(java, "View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY\n                            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE\n                            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION\n                            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN\n                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION\n                            | View.SYSTEM_UI_FLAG_FULLSCREEN",
        "View.SYSTEM_UI_FLAG_LAYOUT_STABLE\n                            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN\n                            | View.SYSTEM_UI_FLAG_FULLSCREEN")
    # Activity dispatch is a second passive observer when MagicOS delivers
    # hover to the window rather than the SurfaceView listener.
    java = once(java,
        """        if ((action == android.view.MotionEvent.ACTION_BUTTON_PRESS
                || action == android.view.MotionEvent.ACTION_BUTTON_RELEASE)
                && vcStylusHoverActive()) {
            vcObserveStylusHoverButton(motion);
        }""",
        """        if (motion.getPointerCount() > 0 &&
                (motion.getToolType(0) == android.view.MotionEvent.TOOL_TYPE_STYLUS ||
                 motion.getToolType(0) == android.view.MotionEvent.TOOL_TYPE_ERASER)) {
            if (action == android.view.MotionEvent.ACTION_HOVER_ENTER ||
                action == android.view.MotionEvent.ACTION_HOVER_MOVE) {
                vcPenHoverVisible = true;
                vcPenHoverAtMs = android.os.SystemClock.uptimeMillis();
                vcObserveStylusHoverButton(motion);
                vcWakeNativeLoop();
            } else if (action == android.view.MotionEvent.ACTION_HOVER_EXIT) {
                vcPenHoverVisible = false;
                vcPenHoverButtonHeld = false;
                vcWakeNativeLoop();
            } else if ((action == android.view.MotionEvent.ACTION_BUTTON_PRESS ||
                        action == android.view.MotionEvent.ACTION_BUTTON_RELEASE)
                       && vcStylusHoverActive()) {
                vcObserveStylusHoverButton(motion);
            }
        }""")
    activity.write_text(java)

    chrome = root / "source/vectorcraft/crates/ui-egui/src/chrome.rs"
    src = chrome.read_text()
    src = once(src, '        let mark = ui.add(egui::Image::new((texture.id(), egui::vec2(18.,18.))).sense(egui::Sense::click()));',
        '''        let (rect, mark) = ui.allocate_exact_size(egui::vec2(26., 32.), egui::Sense::click());
        let icon_rect = egui::Rect::from_center_size(rect.center(), egui::vec2(18., 18.));
        egui::Image::new((texture.id(), egui::vec2(18., 18.))).paint_at(ui, icon_rect);''')
    chrome.write_text(src)

    # D/C/S button hints, not a change to the existing modal answer routing.
    dcs = root / "source/craft-libs/crates/ui-panels/src/dialog/unsaved.rs"
    src = dcs.read_text()
    src = once(src, '                let reply = match answer {',
        '''                let reply = if cfg!(target_os = "android") && self.document_wording && self.scope != CloseScope::Revert {
                    match answer {
                        CloseAnswer::Save => Reply::new(Label::from("(S) Save"), DialogRole::Accept),
                        CloseAnswer::DontSave => Reply::new(Label::from("(D) Don't Save"), DialogRole::Alternate).chord(Chord::new(Mods::CMD, Key::D)),
                        CloseAnswer::Cancel => Reply::new(Label::from("(C) Cancel"), DialogRole::Cancel),
                    }
                } else { match answer {''')
    src = once(src, '                };\n                (answer, reply)', '                } };\n                (answer, reply)')
    if "document_wording: bool" not in src:
        src = once(src, 'cfg!(target_os = "android") && self.document_wording && self.scope != CloseScope::Revert', 'cfg!(target_os = "android") && self.scope != CloseScope::Revert')
    dcs.write_text(src)

    host = root / "adapters/vectorcraft/src/lib.rs"
    src = host.read_text()
    # Native pen hover is observed even when the Java view is bypassed by
    # NativeActivity. Keep the existing Java route as a compatibility fallback.
    src = once(src, 'if self.bridge.vc_stylus_hovering().unwrap_or(false)',
        'if (winit::platform::android::vc_pen_hovering() || self.bridge.vc_stylus_hovering().unwrap_or(false))')
    # The indicator is passive; unlike the wheel it need not be suppressed by
    # merely selecting the Type tool.
    src = once(src, '            && !self.inner.session.tool_wants_text()\n            && !self.inner.android_dialog_open()',
        '            && !self.inner.android_dialog_open()')
    src = once(src, '        for code in android_activity::vc_stylus_native_take() {',
        '''        winit::platform::android::vc_pen_set_enabled(self.stylus_wheel.enabled);
        let vc_motion_signal = winit::platform::android::vc_pen_motion_take();
        let mut vc_key_signal = false;
        for code in android_activity::vc_stylus_native_take() { 
            vc_key_signal = true;''')
    src = once(src, 'Ok(Some(signal)) => if !wheel_blocked { self.stylus_wheel.signal(&signal, ctx); },',
        'Ok(Some(signal)) => { vc_key_signal = true; if !wheel_blocked { self.stylus_wheel.signal(&signal, ctx); } },')
    src = once(src, '        self.stylus_wheel.capture(ctx, raw, wheel_blocked);',
        '''        if vc_motion_signal && !vc_key_signal && !wheel_blocked {
            self.stylus_wheel.signal("S", ctx);
        }
        self.stylus_wheel.capture(ctx, raw, wheel_blocked);''')
    # Touch-menu capture runs before wheel/command dispatch. It never converts
    # a canvas contact or a mouse/trackpad gesture.
    src = once(src, '        self.inner.raw_input(ctx, raw);',
        '        vc_menu_touch(ctx, raw);\n        self.inner.raw_input(ctx, raw);')
    src += """
// Candidate-only one-finger menu gesture, owned from contact start to end.
// A tap retains the ordinary menu click; a drag becomes vertical wheel input
// anchored to the popup that owned the contact, never the canvas.
fn vc_menu_touch(ctx: &egui::Context, raw: &mut egui::RawInput) {
    use egui::{Event, Id, Pos2, TouchDeviceId, TouchId, TouchPhase};
    use craft::ui::runtime::overlay;
    type Contact = (TouchDeviceId, TouchId, Pos2, Pos2, bool);
    let key = Id::new("vc-menu-finger-contact").with(ctx.viewport_id());
    let mut contact = ctx.data(|d| d.get_temp::<Contact>(key));
    if raw.events.iter().any(|e| matches!(e, Event::WindowFocused(false))) {
        ctx.data_mut(|d| d.remove::<Contact>(key));
        return;
    }
    let mut owned = contact.is_some();
    let mut output = Vec::new();
    // A direct finger gesture is unmodified; never inherit keyboard state
    // or require the removed RawInput.modifiers field from upstream egui.
    let modifiers = egui::Modifiers::NONE;
    for event in &raw.events {
        let Event::Touch { device_id, id, phase, pos, .. } = event else { continue };
        match phase {
            TouchPhase::Start if contact.is_none() && craft::menu::bar::is_open(ctx) => {
                let mut layer = overlay::top(ctx);
                while let Some(layer_id) = layer {
                    let Some(entry) = overlay::entry(ctx, layer_id) else { break };
                    if entry.rank == overlay::Rank::Popup && entry.rect.contains(*pos) {
                        contact = Some((*device_id, *id, *pos, *pos, false));
                        owned = true;
                        break;
                    }
                    layer = entry.parent;
                }
            }
            TouchPhase::Move => {
                if let Some((dev, touch, start, last, dragging)) = contact.as_mut() {
                    if *dev != *device_id || *touch != *id { continue; }
                    let dy = if *dragging { pos.y - last.y } else { pos.y - start.y };
                    *dragging |= (pos.y - start.y).abs() >= 7.0;
                    if *dragging && dy.is_finite() && dy != 0.0 {
                        output.push(Event::PointerMoved(*start));
                        output.push(Event::MouseWheel {
                            unit: egui::MouseWheelUnit::Point, delta: egui::vec2(0.0, dy),
                            phase: TouchPhase::Move, source: egui::MouseWheelSource::Unknown,
                            modifiers,
                        });
                    }
                    *last = *pos;
                }
            }
            TouchPhase::End | TouchPhase::Cancel => {
                if let Some((dev, touch, start, _, dragging)) = contact {
                    if dev != *device_id || touch != *id { continue; }
                    if matches!(phase, TouchPhase::End) && !dragging && (pos.y - start.y).abs() < 7.0 {
                        output.push(Event::PointerMoved(*pos));
                        for pressed in [true, false] {
                            output.push(Event::PointerButton { pos: *pos, button: egui::PointerButton::Primary, pressed, modifiers });
                        }
                    }
                    contact = None;
                }
            }
            _ => {}
        }
    }
    if owned {
        raw.events.retain(|event| !matches!(event, Event::Touch { .. } | Event::PointerMoved(_)
            | Event::PointerButton { button: egui::PointerButton::Primary, .. } | Event::PointerGone));
        raw.events.extend(output);
        ctx.request_repaint();
    }
    ctx.data_mut(|d| {
        if let Some(contact) = contact { d.insert_temp(key, contact); }
        else { d.remove::<Contact>(key); }
    });
}
"""
    host.write_text(src)
    print("PASS: Vc icon inset, navigation gestures, native pen route, touch menu and DCS hints staged")

    canvas = root / "source/vectorcraft/crates/ui-egui/src/canvas.rs"
    source = canvas.read_text()
    anchor = "    let full = ui.available_rect_before_wrap();\n    if crate::menus::home_showing(app) {"
    replacement = """    let full = ui.available_rect_before_wrap();
    #[cfg(target_os = "android")]
    {
        let key = egui::Id::new("vc-android-home-rect").with(ui.ctx().viewport_id());
        let showing = crate::menus::home_showing(app);
        ui.ctx().data_mut(|d| {
            d.insert_temp(key, showing.then_some(full));
        });
    }
    if crate::menus::home_showing(app) {"""
    canvas.write_text(once(source, anchor, replacement))

    src = host.read_text()
    src = once(src, '    let mut owned = contact.is_some();', """    let home_key = Id::new("vc-android-home-rect").with(ctx.viewport_id());
    let home = ctx.data(|d| d.get_temp::<Option<egui::Rect>>(home_key).flatten());
    let menu_open = craft::menu::bar::is_open(ctx) || egui::Popup::is_any_open(ctx);
    // Android installs NoWindows: there is no secondary native viewport.
    // Use public Craft key-owner/modal state and egui's public modal layer.
    // Conservatively leave overlays and text editing to their existing owners.
    let overlay_blocked = overlay::any_open(ctx, overlay::OpenFilter::Keys)
        || ctx.memory(|memory| memory.top_modal_layer().is_some());
    let home = home.filter(|_| !menu_open && !overlay_blocked && !ctx.text_edit_focused());
    if contact.is_none() && let Some(rect) = home {
        if ctx.input(|i| i.pointer.hover_pos().is_none())
            && !raw.events.iter().any(|e| matches!(e, Event::PointerMoved(_) | Event::PointerButton { .. } | Event::Touch { .. }))
            && raw.events.iter().any(|e| matches!(e, Event::MouseWheel { modifiers, .. } if !modifiers.any()))
        {
            raw.events.insert(0, Event::PointerMoved(rect.center()));
        }
    }
    let mut owned = contact.is_some();""")
    src = once(src, 'TouchPhase::Start if contact.is_none() && craft::menu::bar::is_open(ctx) => {',
        """TouchPhase::Start if contact.is_none() && home.is_some_and(|r| r.contains(*pos)) => {
                contact = Some((*device_id, *id, *pos, *pos, false));
                owned = true;
            }
            TouchPhase::Start if contact.is_none() && craft::menu::bar::is_open(ctx) => {""")
    assert "overlay::modal_elsewhere(" not in src
    assert "overlay::any_open(ctx, overlay::OpenFilter::Keys)" in src
    assert "ctx.memory(|memory| memory.top_modal_layer().is_some())" in src
    assert "use craft::window::system::NoWindows;" in src
    assert "Arc::new(NoWindows)" in src
    host.write_text(src)
    print("PASS: welcome routing uses public Craft overlay and egui modal state in single-window Android host")
    print("PASS: welcome-screen touch scroll and pointerless trackpad wheel routing staged")



def save_format_selector(root):
    """Keep the original SAF picker and add a native pre-picker for document formats."""
    host = root / "adapters/vectorcraft/src/lib.rs"
    rust = host.read_text()
    start = rust.index("    fn request_save(&self,")
    # Match the actual no-argument poll method; the previous comma was invalid.
    end = rust.index("    fn poll_result(&self)", start)
    assert rust[start:end].rstrip().endswith("}"), "Save bridge boundary changed"
    bridge = rust[start:end]
    assert bridge.count('jni_str!("vcRequestSave")') == 1
    bridge = bridge.replace("fn request_save(", "fn request_save_formats(", 1).replace(
        'jni_str!("vcRequestSave")', 'jni_str!("vcRequestSaveFormats")', 1)
    host.write_text(rust[:end] + bridge + rust[end:])
    activity = root / "adapters/vectorcraft/java/com/artcraft/vectorcraft/VectorCraftActivity.java"
    java = activity.read_text()
    anchor = "    public void vcRequestSave(long id, String suggestedName, String mime) {"
    java = once(java, anchor, r'''    private final Map<Long, String> vcSelectedSaveExtensions = new HashMap<>();

    private int vcDp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private android.graphics.drawable.GradientDrawable vcSaveShape(int fill, int stroke, int radius) {
        android.graphics.drawable.GradientDrawable drawable = new android.graphics.drawable.GradientDrawable();
        drawable.setColor(fill);
        drawable.setCornerRadius(vcDp(radius));
        drawable.setStroke(vcDp(1), stroke);
        return drawable;
    }

    private void vcSaveLabel(android.widget.LinearLayout parent, String label, int color, int margin) {
        TextView view = new TextView(this);
        view.setText(label);
        view.setTextColor(color);
        view.setTextSize(14);
        android.widget.LinearLayout.LayoutParams lp = new android.widget.LinearLayout.LayoutParams(-1, -2);
        lp.topMargin = vcDp(margin);
        lp.bottomMargin = vcDp(6);
        parent.addView(view, lp);
    }

    private android.widget.Button vcSaveButton(String label, int fill, int stroke, int text) {
        android.widget.Button button = new android.widget.Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setTextSize(15);
        button.setTextColor(text);
        button.setMinWidth(0);
        button.setMinimumWidth(0);
        button.setPadding(vcDp(18), 0, vcDp(18), 0);
        button.setBackgroundTintList(null);
        button.setBackground(vcSaveShape(fill, stroke, 7));
        return button;
    }

    /** A format is chosen before ACTION_CREATE_DOCUMENT fixes its MIME type. */
    public void vcRequestSaveFormats(long id, String suggestedName, String choices) {
        runOnUiThread(() -> {
            try {
                String[] rows = choices.split("\n");
                String[] extensions = new String[rows.length];
                String[] labels = new String[rows.length];
                if (rows.length < 2) throw new IllegalArgumentException("No save formats");
                for (int i = 0; i < rows.length; i++) {
                    String[] parts = rows[i].split("\t", 2);
                    if (parts.length != 2 || !parts[0].matches("[A-Za-z0-9]+")) {
                        throw new IllegalArgumentException("Invalid save format");
                    }
                    extensions[i] = parts[0];
                    labels[i] = parts[1] + " (." + parts[0] + ")";
                }
                String original = safeName(suggestedName == null ? "Untitled" : suggestedName);
                final String lower = original.toLowerCase(Locale.ROOT);
                int initial = 0;
                String stem = original;
                for (int i = 0; i < extensions.length; i++) {
                    String suffix = "." + extensions[i].toLowerCase(Locale.ROOT);
                    if (lower.endsWith(suffix)) {
                        initial = i;
                        stem = original.substring(0, original.length() - suffix.length());
                        break;
                    }
                }
                // Compact CADCraft-inspired Save As, with approved Vc orange and maroon branding.
                final int panel = Color.rgb(32, 32, 32);
                final int field = Color.rgb(42, 42, 42);
                final int border = Color.rgb(78, 78, 78);
                final int text = Color.rgb(240, 240, 240);
                final int accent = Color.rgb(255, 159, 0); // #FF9F00, approved Vc logo
                final int accentText = Color.rgb(45, 0, 0); // #2D0000, approved Vc maroon
                android.app.Dialog dialog = new android.app.Dialog(this);
                dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
                android.widget.LinearLayout content = new android.widget.LinearLayout(this);
                content.setOrientation(android.widget.LinearLayout.VERTICAL);
                content.setPadding(vcDp(22), vcDp(20), vcDp(22), vcDp(18));
                content.setBackground(vcSaveShape(panel, border, 12));
                TextView title = new TextView(this);
                title.setText("Save As");
                title.setTextSize(23);
                title.setTextColor(text);
                content.addView(title);
                vcSaveLabel(content, "File name", text, 18);
                android.widget.EditText nameInput = new android.widget.EditText(this);
                nameInput.setSingleLine(true);
                nameInput.setTextSize(15);
                nameInput.setTextColor(text);
                nameInput.setHintTextColor(Color.LTGRAY);
                nameInput.setText(stem.isEmpty() ? "Untitled" : stem);
                nameInput.setSelectAllOnFocus(true);
                nameInput.setPadding(vcDp(12), 0, vcDp(12), 0);
                nameInput.setBackground(vcSaveShape(field, border, 6));
                content.addView(nameInput, new android.widget.LinearLayout.LayoutParams(-1, vcDp(44)));
                vcSaveLabel(content, "File format", text, 15);
                final int[] selected = {initial};
                TextView format = new TextView(this);
                format.setText(labels[initial] + "  ▾");
                format.setTextSize(15);
                format.setTextColor(text);
                format.setGravity(android.view.Gravity.CENTER_VERTICAL);
                format.setPadding(vcDp(12), 0, vcDp(12), 0);
                format.setBackground(vcSaveShape(field, border, 6));
                format.setFocusable(true);
                format.setContentDescription("File format");
                content.addView(format, new android.widget.LinearLayout.LayoutParams(-1, vcDp(44)));
                format.setOnClickListener(v -> {
                    android.widget.PopupMenu popup = new android.widget.PopupMenu(this, format);
                    for (int i = 0; i < labels.length; i++) popup.getMenu().add(0, i, i, labels[i]);
                    popup.setOnMenuItemClickListener(item -> {
                        selected[0] = item.getItemId();
                        format.setText(labels[selected[0]] + "  ▾");
                        return true;
                    });
                    popup.show();
                });
                android.widget.LinearLayout actions = new android.widget.LinearLayout(this);
                actions.setGravity(android.view.Gravity.END);
                android.widget.LinearLayout.LayoutParams row = new android.widget.LinearLayout.LayoutParams(-1, -2);
                row.topMargin = vcDp(19);
                content.addView(actions, row);
                android.widget.Button cancel = vcSaveButton("Cancel", field, border, text);
                android.widget.Button choose = vcSaveButton("Choose location", accent, accent, accentText);
                actions.addView(cancel, new android.widget.LinearLayout.LayoutParams(-2, vcDp(44)));
                android.widget.LinearLayout.LayoutParams primary = new android.widget.LinearLayout.LayoutParams(-2, vcDp(44));
                primary.leftMargin = vcDp(10);
                actions.addView(choose, primary);
                cancel.setOnClickListener(v -> dialog.cancel());
                dialog.setOnCancelListener(d -> enqueueCancel(id, "save"));
                choose.setOnClickListener(v -> {
                    String entered = nameInput.getText().toString().trim();
                    if (entered.isEmpty() || entered.equals(".") || entered.equals("..") ||
                            entered.indexOf('/') >= 0 || entered.indexOf('\\') >= 0) {
                        nameInput.setError("Enter a valid file name");
                        return;
                    }
                    String ext = extensions[selected[0]];
                    String enteredLower = entered.toLowerCase(Locale.ROOT);
                    for (String known : extensions) {
                        String suffix = "." + known.toLowerCase(Locale.ROOT);
                        if (enteredLower.endsWith(suffix)) {
                            entered = entered.substring(0, entered.length() - suffix.length());
                            break;
                        }
                    }
                    if (entered.trim().isEmpty()) {
                        nameInput.setError("Enter a file name");
                        return;
                    }
                    String name = safeName(entered + "." + ext);
                    vcSelectedSaveExtensions.put(id, ext);
                    dialog.dismiss();
                    vcRequestSave(id, name, mimeFor(name));
                });
                dialog.setOnKeyListener((d, key, event) -> {
                    if (key != KeyEvent.KEYCODE_ESCAPE) return false;
                    if (event.getAction() == KeyEvent.ACTION_UP) dialog.cancel();
                    return true;
                });
                content.setFocusableInTouchMode(true);
                dialog.setContentView(content);
                content.requestFocus();
                dialog.show();
                Window window = dialog.getWindow();
                if (window != null) {
                    window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
                    window.addFlags(android.view.WindowManager.LayoutParams.FLAG_DIM_BEHIND);
                    window.setDimAmount(0.55f);
                    window.setLayout(Math.max(vcDp(220), Math.min(vcDp(480), getResources().getDisplayMetrics().widthPixels - vcDp(36))), -2);
                    window.setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN |
                            android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
                }
            } catch (Exception e) {
                enqueueError(id, "save", e.toString());
            }
        });
    }

''' + anchor)
    # Reconstructed Android source can add framework result handling around
    # onActivityResult, so patch the Save picker method by scope instead of
    # requiring a brittle catch-to-annotation text span.
    save_method_start = java.index("    public void vcRequestSave(")
    result_match = re.search(r"\bprotected\s+void\s+onActivityResult\s*\(", java[save_method_start:])
    if result_match is None:
        raise ValueError("Save picker method has no following onActivityResult boundary")
    save_method_end = save_method_start + result_match.start()
    save_method = java[save_method_start:save_method_end]
    # Scope cleanup to the unique failure callback within this picker method.
    # Reconstructed Android releases vary in catch type and whitespace.
    error_calls = list(re.finditer(r"enqueueError\s*\(\s*id\s*,", save_method))
    if len(error_calls) != 1:
        raise ValueError(
            f"expected one error callback in reconstructed Save picker method, got {len(error_calls)}: {save_method!r}"
        )
    callback = error_calls[0].start()
    line_start = save_method.rfind("\n", 0, callback) + 1
    indent_match = re.match(r"[ \t]*", save_method[line_start:callback])
    indent = indent_match.group(0) if indent_match else ""
    cleanup = (
        indent + "vcSelectedSaveExtensions.remove(id);\n" + indent
        + "suggestedNames.remove(id);\n" + indent
        + "requestIds.remove(REQ_SAVE);\n" + indent
    )
    patched_method = save_method[:line_start] + cleanup + save_method[line_start:]
    java = java[:save_method_start] + patched_method + java[save_method_end:]
    java = once(java, '        final long id = boxedId;', '''        final long id = boxedId;
        final String selectedExtension = vcSelectedSaveExtensions.remove(id);''')
    java = once(java, '''                File stage = newStageFile(name, uri);
                rememberUri(stage, uri);
                enqueuePaths(id, "save",''', '''                if (selectedExtension != null &&
                        !name.toLowerCase(Locale.ROOT).endsWith("." + selectedExtension.toLowerCase(Locale.ROOT))) {
                    throw new IllegalArgumentException("Use the selected ." + selectedExtension
                            + " extension in the Android save picker. No document bytes were written.");
                }
                File stage = newStageFile(name, uri);
                rememberUri(stage, uri);
                enqueuePaths(id, "save",''')
    java = once(java, '        if (lower.endsWith(".pdf")) return "application/pdf";',
                '''        if (lower.endsWith(".pdf")) return "application/pdf";
        if (lower.endsWith(".ai") || lower.endsWith(".ait") || lower.endsWith(".eps")) return "application/octet-stream";''')
    activity.write_text(java)
    print("PASS: native Save As format selection staged before Android SAF, with exact URI path validation")



def file_manager_associations(root):
    """Register vector document handlers in the final Android manifest generator."""
    generator = root / "lib/android_project.py"
    source = generator.read_text()
    anchor = '        for intent_filter in _as_list(activity.get("intent_filter")):'
    source = once(source, anchor, r'''        filters = list(_as_list(activity.get("intent_filter")))
        if (android_meta.get("package") == "com.artcraft.vectorcraft"
                and activity.get("name") in (".VectorCraftActivity", "com.artcraft.vectorcraft.VectorCraftActivity")):
            def vc_view(data):
                return {"actions": ["android.intent.action.VIEW"],
                        "categories": ["android.intent.category.DEFAULT"], "data": data}

            # MIME-only filters match content/file URIs even if their path is opaque.
            # Do not claim PDFs, JSON, octet-stream or generic images globally.
            for mime in ("application/x-vectorcraft", "application/x-vectorcraft-template",
                         "image/svg+xml", "application/illustrator",
                         "application/vnd.adobe.illustrator", "image/x-eps", "application/eps"):
                filters.append(vc_view([{"mime_type": mime}]))

            # Providers that expose a filename in the URI may label native/AI/EPS
            # documents as generic octet-stream or even PDF. Scope wildcard MIME
            # matching to a filename suffix, never a whole scheme or MIME family.
            for ext in ("vectorcraft", "vctemplate", "ai", "ait", "svg", "svgz", "eps", "epsf"):
                for scheme in ("content", "file"):
                    patterns = [{"scheme": scheme, "host": "*",
                                 "path_pattern": r".*\\." * dots + suffix}
                                for suffix in (ext, ext.upper()) for dots in range(1, 5)]
                    filters.append(vc_view([dict(item, mime_type="*/*") for item in patterns]))
                    # Legacy file managers may send file URIs without a MIME type.
                    if scheme == "file":
                        filters.append(vc_view(patterns))
        for intent_filter in filters:''')
    generator.write_text(source)

    # Align Save As with the native MIME-only handler so providers that keep the
    # requested MIME can resolve even opaque content:// document identifiers.
    activity = root / "adapters/vectorcraft/java/com/artcraft/vectorcraft/VectorCraftActivity.java"
    java = activity.read_text()
    java = once(java, '        if (lower.endsWith(".pdf")) return "application/pdf";',
                '''        if (lower.endsWith(".vectorcraft")) return "application/x-vectorcraft";
        if (lower.endsWith(".vctemplate")) return "application/x-vectorcraft-template";
        if (lower.endsWith(".pdf")) return "application/pdf";''')
    java = once(java, '        if (lower.endsWith(".ai") || lower.endsWith(".ait") || lower.endsWith(".eps")) return "application/octet-stream";',
                '''        if (lower.endsWith(".ai") || lower.endsWith(".ait")) return "application/illustrator";
        if (lower.endsWith(".eps")) return "application/postscript";''')
    activity.write_text(java)

    # Validate generated XML using the real builder renderer, before compilation.
    import runpy
    import xml.etree.ElementTree as ET
    render = runpy.run_path(str(generator))["manifest_xml"]
    ns = "{http://schemas.android.com/apk/res/android}"
    def render_activity(package, name):
        return ET.fromstring(render({"package": package, "application": {"activity": [{
            "name": name, "exported": True, "launch_mode": "singleTask",
            "intent_filter": [{"actions": ["android.intent.action.MAIN"],
                               "categories": ["android.intent.category.LAUNCHER"]}]
        }]}}))
    for name in (".VectorCraftActivity", "com.artcraft.vectorcraft.VectorCraftActivity"):
        tree = render_activity("com.artcraft.vectorcraft", name)
        views = [f for f in tree.findall(".//intent-filter")
                 if f.find("action").get(ns + "name") == "android.intent.action.VIEW"]
        assert views
        assert tree.find(".//activity").get(ns + "enableOnBackInvokedCallback") == "true"
        for view in views:
            assert view.find("category").get(ns + "name") == "android.intent.category.DEFAULT"
            for data in view.findall("data"):
                mime = data.get(ns + "mimeType")
                if mime in (None, "*/*", "application/pdf", "application/json", "application/octet-stream"):
                    assert data.get(ns + "pathPattern"), "Overbroad file association"
                    assert data.get(ns + "host") == "*"
        assert any(d.get(ns + "mimeType") == "application/x-vectorcraft"
                   for f in views for d in f.findall("data"))
        assert any(d.get(ns + "pathPattern", "").endswith("vectorcraft")
                   for f in views for d in f.findall("data"))
    other = render_activity("com.artcraft.pdfcraft", ".PdfCraftActivity")
    assert len(other.findall(".//intent-filter")) == 1
    print("PASS: VectorCraft-only ACTION_VIEW manifest associations, native MIME and narrow URI fallbacks")


def main(root, baseline):
    # nusb does not expose desktop device enumeration on Android. Use the
    # upstream unsupported-USB path, leaving network, serial and file output intact.
    cutter=root/"source/vectorcraft/crates/cut/src/device.rs"
    code=cutter.read_text()
    group='target_os = "linux", target_os = "android", target_os = "macos"'
    assert code.count(group)==15 and 'fn no_usb()' in code
    cutter.write_text(code.replace(group,'target_os = "linux", target_os = "macos"')
                      .replace("Linux, Android,", "Linux,"))
    host(root)
    ui(root, baseline)
    canvas_input(root)
    pan_consumer(root)
    performance(root)
    native(root)
    bind_craft(root)
    android_dialogs(root)
    back_to_background(root)
    stylus_wheel(root, baseline)
    device_regressions(root)
    save_format_selector(root)
    save_preview_escape(root)
    file_manager_associations(root)
    import pen_input
    pen_input.patch(root)
    import pen_route
    pen_route.patch(root)
    print("PASS: combined protected-baseline transplant source stage")

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("builder",type=Path)
    p.add_argument("baseline",type=Path)
    a=p.parse_args()
    main(a.builder,a.baseline)
