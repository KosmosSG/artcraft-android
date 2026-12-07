"""Transplant the reconstructed production adapter onto the pinned new UI.
All paths are disposable. Keep baseline Java, JNI, updater, stylus and diagnostics.
"""
from pathlib import Path
from patch_v0252_android1_ime_lifecycle import patch as ime_lifecycle
from patch_v0252_android1_pointer_repaint import patch as pointer_repaint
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

def ui(root, baseline):
    src = root / "source/vectorcraft/crates/ui-egui/src"
    old = baseline / "crates/ui-egui/src"
    # Copy only clean three-way patches for trace and action IDs.
    for rel in ("crates/engine/src/lib.rs", "crates/engine/src/tooling.rs",
                "crates/ui-egui/src/menus/run.rs", "crates/ui-egui/src/menus/state.rs"):
        before = subprocess.check_output(["git","-C",str(baseline),"show","HEAD:"+rel])
        target = root / "source/vectorcraft" / rel
        import tempfile
        with tempfile.NamedTemporaryFile() as temp:
            temp.write(before); temp.flush()
            result = subprocess.run(["git","merge-file","-p",str(target),temp.name,str(baseline/rel)],capture_output=True,check=True)
        target.write_bytes(result.stdout)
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
    s=once(s,"h.open(UnsavedChangesDialog::new(scope, name).remaining(remaining));",'''let dialog = UnsavedChangesDialog::new(scope, name).remaining(remaining);
        #[cfg(target_os = "android")]
        let dialog = dialog.document_wording(true);
        h.open(dialog);''')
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
    p.write_text(s)
    # Preserve the selected imported-text fallback without dropping new missing-font questions.
    p=root/"source/vectorcraft/crates/tools/src/text.rs"
    s=p.read_text()
    oldtext=(baseline/"crates/tools/src/text.rs").read_text()
    start=oldtext.index('        #[cfg(target_os = "android")]\n        let top_hit_parent')
    end=oldtext.index('        let lay = self.layout(t);',start)
    block=oldtext[start:end]
    start=s.index("    fn edit_at(")
    end=s.index("\n    /// End the previous edit",start)
    method=s[start:end]
    method=once(method,"        let h = hit_test(cx.doc, p, opt)?;\n        let Some(NodeKind::Text(t)) = cx.doc.node(h.leaf).map(|n| &n.kind) else { return None };","        let h = hit_test(cx.doc, p, opt);\n"+block.rstrip())
    # Only new upstream code after lookup: preserve font confirmation and new edit lifecycle.
    i=method.index("        let lay = self.layout(t);")
    method=method[:i]+method[i:].replace("h.leaf","text_id")
    p.write_text(s[:start]+method+s[end:])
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

    private void vcUnregisterBackCallback() {
        if (android.os.Build.VERSION.SDK_INT >= 33 && vcBackCallback != null) {
            getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(vcBackCallback);
            vcBackCallback = null;
        }
    }
""")
    java = once(java, "        super.onCreate(savedInstanceState);",
                "        super.onCreate(savedInstanceState);\n        vcRegisterBackCallback();")
    java = once(java, "    protected void onDestroy() {",
                "    protected void onDestroy() {\n        vcUnregisterBackCallback();")
    # Android 13+ requires the opt-in on the generated Activity manifest.
    # Limit to the candidate's Java Activity, not any other builder application.
    generator = root / "lib/android_project.py"
    source = generator.read_text()
    manifest_anchor = '        for key, attr in ACTIVITY_ATTRS:'
    source = once(source, manifest_anchor, '''        if activity.get("name") == "com.artcraft.vectorcraft.VectorCraftActivity":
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


def main(root, baseline):
    host(root)
    ui(root, baseline)
    canvas_input(root)
    pan_consumer(root)
    performance(root)
    native(root)
    bind_craft(root)
    back_to_background(root)
    stylus_wheel(root, baseline)
    print("PASS: combined protected-baseline transplant source stage")

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("builder",type=Path)
    p.add_argument("baseline",type=Path)
    a=p.parse_args()
    main(a.builder,a.baseline)
