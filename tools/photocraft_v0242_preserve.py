#!/usr/bin/env python3
"""Reconcile the exact published Android.5 overlay with PhotoCraft v0.24.2.
Run only after reconstructing the protected baseline in a disposable worktree.
No deletion of unported features or production signing/publishing.
"""
from pathlib import Path
import re
import subprocess
import sys

old = Path(sys.argv[1])
root = Path.cwd()
up = root / "source/photocraft"
previous = old / "source/photocraft"
ui = up / "crates/ui-egui/src"
prior_ui = previous / "crates/ui-egui/src"
adapter = root / "adapters/photocraft"
def get(p): return p.read_text(encoding="utf-8")
def put(p,s): p.write_text(s,encoding="utf-8")
def once(s,a,b):
    if s.count(a)!=1: raise RuntimeError(f"Expected exactly one anchor, found {s.count(a)}: {a[:120]}")
    return s.replace(a,b,1)
def edit(p,a,b): put(p,once(get(p),a,b))
def between(s,a,b):
    i=s.index(a)
    return s[i:s.index(b,i)]
def git(*args,cwd=root):
    return subprocess.check_output(["git",*args],cwd=cwd,text=True)
# Two actual conflicts from Android.1's shared Files/settings migration.
assert set(git("diff","--name-only","--diff-filter=U").splitlines()) == {
    "adapters/photocraft/src/lib.rs","adapters/photocraft/src/ai_menu.rs"}
# The published AI implementation is the desired one: one Pc launcher, persistent
# visibility, explicit consent, original dialogs and Android clipboard action.
put(adapter/"src/ai_menu.rs",get(old/"adapters/photocraft/src/ai_menu.rs"))
p=adapter/"src/lib.rs"
s=get(p)
pattern=re.compile(r"^<<<<<<< ours\n(.*?)^=======\n(.*?)^>>>>>>> theirs\n",re.M|re.S)
seen=[]
def resolve(m):
    a,b=m.groups()
    if a.startswith("fn services("):
        seen.append("services"); return a+"    let url_bridge = bridge.clone_for_services();\n"
    if ".map(|result| (result.document, result.warnings))" in a:
        seen.append("import"); return a
    if "self.picker.poll(ctx);" in a:
        seen.append("picker"); return b.replace("self.picker.poll(&self.bridge, ctx);","self.picker.poll(ctx);")
    if "ai_menu: ai_menu::AndroidAiMenu::new(settings_dir" in a:
        seen.append("initializer"); return b.replace('files_dir.join("PhotoCraft").join("ai-tools-visible")','settings_dir.join("ai-tools-visible")')
    raise RuntimeError("Unreviewed Android host conflict: "+a[:180])
s=pattern.sub(resolve,s)
assert set(seen)=={"services","import","picker","initializer"},seen
assert "<<<<<<<" not in s
# Brush panel no longer has brush_tab; framework brush regions are tracked below.
s=once(s,'self.inner.ui.brush_picker.is_some()\n                || (self.inner.ui.panels.brush_settings && self.inner.ui.brush_tab == 1),','self.inner.ui.brush_picker.is_some() || photocraft_ui_egui::menus::pc_brush_visible(ctx),')
s=once(s,'photocraft_ui_egui::menus::pc_hovered_menu(ui.ctx()).is_some()', 'photocraft_ui_egui::menus::pc_menu_active(ui.ctx())')
put(p,s)
git("add","--","adapters/photocraft/src/lib.rs","adapters/photocraft/src/ai_menu.rs")
assert not git("diff","--name-only","--diff-filter=U")
print("PASS host and AI conflicts reconciled; new Files/settings bridge retained with published Android features")

# Preserve the old SAF font registration, the one upstream patch that merged.
git("apply","--3way","--index","--include=crates/text/src/fonts.rs",str(root/"preservation-report/published-upstream-overlay.patch"),cwd=up)
# Reinstall Android command queue and state without replacing the new shared menu model.
om=get(prior_ui/"menus.rs")
helper=between(om,"// Small command queue from the Pc icon","pub(crate) use state::reveal_label;")
cancel=between(om,'#[cfg(target_os = "android")]\npub fn pc_cancel_owner','#[cfg(target_os = "android")]\npub fn pc_hovered_menu')
cancel=once(cancel,'''    if let Some(dialog) = app.ui.dialogs.last() {
        return if dialog.kind == crate::state::DialogKind::NewDocument { 3 } else { 0 };
    }''','''    if app.dialog_open() {
        let id = app.framework.dialogs.stack().ids().last();
        return if id.is_some_and(|id| app.framework.dialogs.get_by_id::<craft::ui::patterns::form_dialogs::HostedNewDocument>(id).is_some()) { 3 } else { 0 };
    }''')
cancel=once(cancel,'''        3 => if let Some(id) = app.ui.dialogs.last().map(|d| d.id) {
            let _ = crate::dialogs::cancel(app, id);
        },''','''        3 => {
            let id = app.framework.dialogs.stack().ids().last();
            if let Some(id) = id {
                let ctx = app.ctx().clone();
                let _ = crate::dialogs::cancel(app, &ctx, id);
            }
        },''')
new_helpers=r'''
#[cfg(target_os = "android")]
pub fn pc_menu_active(ctx: &egui::Context) -> bool {
    ctx.any_popup_open() || craft::ui::runtime::focus::keyboard_in_menu(ctx)
}
#[cfg(target_os = "android")]
pub fn pc_record_brush_rect(ctx: &egui::Context, rect: egui::Rect) {
    let pass = ctx.cumulative_pass_nr();
    let key = egui::Id::new("pc-trackpad-brush-scroll-areas");
    let (seen, mut rects) = ctx.data(|d|
        d.get_temp::<(u64, Vec<egui::Rect>)>(key).unwrap_or((pass, Vec::new())));
    if seen != pass { rects.clear(); }
    rects.push(rect);
    ctx.data_mut(|d| d.insert_temp(key, (pass, rects)));
}
#[cfg(target_os = "android")]
pub fn pc_brush_visible(ctx: &egui::Context) -> bool {
    let pass = ctx.cumulative_pass_nr();
    ctx.data(|d| d.get_temp::<(u64, Vec<egui::Rect>)>(egui::Id::new("pc-trackpad-brush-scroll-areas"))
        .is_some_and(|(seen, rects)| seen.saturating_add(1) >= pass && !rects.is_empty()))
}
#[cfg(target_os = "android")]
pub fn artcraft_brush_scroll_area(ctx: &egui::Context, point: egui::Pos2) -> bool {
    let pass = ctx.cumulative_pass_nr();
    ctx.data(|d| d.get_temp::<(u64, Vec<egui::Rect>)>(egui::Id::new("pc-trackpad-brush-scroll-areas"))
        .is_some_and(|(seen, rects)| seen.saturating_add(1) >= pass && rects.iter().any(|r| r.contains(point))))
}
'''
p=ui/"menus.rs"; put(p,get(p)+"\n"+helper+cancel+new_helpers)
# Reuse the real native command callbacks instead of just making buttons enabled.
oi=get(prior_ui/"menus/invoke.rs")
a=between(oi,'    #[cfg(target_os = "android")]\n    if id == "window.artcraft.showAiTools"','    if let Some(tool) =')
b=between(oi,'    #[cfg(target_os = "android")]\n    if id == "help.artcraftCheckUpdates"','    if id == "help.checkForUpdates"')
anchor='fn invoke_early_commands(app: &mut PhotocraftApp, ctx: &egui::Context, id: &str, params: &Value) -> Option<Result<Value, String>> {\n'
extra=r'''    #[cfg(target_os = "android")]
    if matches!(id, "help.artcraftStartupUpdates" | "file.artcraftRefreshFonts") {
        super::artcraft_queue_pc_menu_action(if id == "help.artcraftStartupUpdates" {9} else {7});
        ctx.request_repaint();
        return Some(Ok(Value::Null));
    }
'''
edit(ui/"menus/invoke.rs",anchor,anchor+a+b+extra)
# Add the native Android commands to the real command catalogue (and thus the
# framework command dispatcher), with the original ids and menu placements.
p=up/"crates/engine-core/src/shell_commands.rs"
anchor='pub const SHELL_COMMANDS: &[(&str, &str, &[&str], Option<&str>)] = &[\n'
rows=[
 ("window.artcraft.showAiTools","Show AI Tools",["Window"]),
 ("window.artcraft.shortcutPad.settings","Shortcut Pad Settings…",["Window","Shortcut Pad"]),
 ("window.artcraft.shortcutPad.toggle","Show Shortcut Pad",["Window","Shortcut Pad"]),
 ("window.artcraft.shortcutPad.left","On the Left",["Window","Shortcut Pad"]),
 ("window.artcraft.shortcutPad.right","On the Right",["Window","Shortcut Pad"]),
 ("file.artcraftImportFonts","Import Font…",["Type"]),
 ("file.artcraftImportFontFolder","Import Font Folder…",["Type"]),
 ("file.artcraftRefreshFonts","Refresh Shared Fonts",["Type"]),
 ("help.artcraftStartupUpdates","Startup Update Settings",["Help"]),
]
import json
add="".join('    #[cfg(target_os = "android")]\n    ('+json.dumps(i)+', '+json.dumps(l,ensure_ascii=False)+', &'+json.dumps(path)+', None),\n' for i,l,path in rows)
edit(p,anchor,anchor+add)
# Preserve native menu commands and show them at the end of Type; avoid a
# duplicate desktop theme list since the published app has it under Pc.
p=ui/"menus/items.rs"
anchor='    crate::plugin_ui::rows(app, &mut rows);\n'
extra=r'''    #[cfg(target_os = "android")]
    {
        rows.retain(|r| !(r.command.id.starts_with("window.theme.") && r.path.first().is_some_and(|p| p == "Window")));
        for row in &mut rows {
            if row.command.id.starts_with("window.artcraft.") || row.command.id.starts_with("file.artcraft") || row.command.id == "help.artcraftStartupUpdates" {
                row.enabled = true;
            }
        }
    }
'''
edit(p,anchor,anchor+extra)
# Preserve the complete original Pc popup layout; use its old menu body but
# invoke it from the actual new title-bar Picture response.
old_brand=get(prior_ui/"panels/brand.rs")
body=between(old_brand,'        let response = ui.interact(r,','\n    }\n}\n\n/// The rect')
body=once(body,'kind: crate::theme::ThemeKind, code: u8','kind: crate::theme::AppTheme, code: u8')
body=once(body,'crate::theme::Tokens::get(ui.ctx()).kind == kind','theme.id() == kind.id() && theme.is_dark() == kind.is_dark()')
mapping={"Pro":"pro","ProMedium":"pro_medium","Studio":"studio","SolarizedDark":"solarized_dark","AdwaitaDark":"adwaita_dark","BreezeDark":"breeze_dark","SoftDark":"soft_dark","ProLightGray":"pro_light_gray","ProLight":"pro_light","StudioLight":"studio_light","Classic":"classic","Adwaita":"adwaita","BreezeLight":"breeze_light","SoftLight":"soft_light"}
body=re.sub(r"crate::theme::ThemeKind::(\w+)",lambda m:"crate::theme::AppTheme::"+mapping[m[1]]+"()",body)
body=body.replace("Official upstream: v0.23.1","Official upstream: v0.24.2")
p=ui/"panels/brand.rs";put(p,get(p)+'\n#[cfg(target_os = "android")]\npub(crate) fn pc_menu(ui: &mut egui::Ui, r: egui::Rect, theme: &crate::theme::AppTheme) {\n'+body+'\n}\n')
edit(ui/"panels/title_bar.rs",'            brand::mark().show(ui);','''            let mark = brand::mark().show(ui);
            #[cfg(target_os = "android")]
            brand::pc_menu(ui, mark.rect, &app.ui.theme);''')
# Adapt old Type-close commit guard to new discard workflow without losing the
# upstream Perspective Crop prompt (placed after it, before dirty-state scan).
od=get(prior_ui/"dialogs/discard_ui.rs")
guard=between(od,'    // End the canvas Type session','    let (target, docs) = discarded')
edit(ui/"dialogs/discard_ui.rs",'    let (target, docs) = discarded(app, id, params);\n',guard+'    let (target, docs) = discarded(app, id, params);\n')
# The shared CanvasView replaces the old ViewXform. Preserve anchoring, twist,
# pinch and pan with real canvas geometry, including flipped and aspect views.
p=adapter/"src/canvas_gesture.rs";s=get(p)
start=s.index("        use photocraft_ui_egui::canvas::ViewXform;")
end=s.index("\n    }\n}",start)
s=s[:start]+r'''        app.sync_views();
        let Some(index) = app.session.active_index() else { self.moves.clear(); return };
        let Some(mut xf) = photocraft_ui_egui::canvas::active_view(app) else { self.moves.clear(); return };
        for mv in self.moves.drain(..) {
            let Some(v) = app.ui.views.get_mut(index) else { break };
            if !xf.rect.contains(mv.from) { continue; }
            let original = xf.to_doc(mv.from);
            let zoom = (v.zoom * mv.scale).clamp(0.01, 32.0);
            let turn = if xf.flip_x { -mv.degrees } else { mv.degrees };
            let rotation = (xf.rotation + f64::from(turn) + 540.0).rem_euclid(360.0) - 180.0;
            let mut next = xf;
            next.zoom *= f64::from(zoom / v.zoom.max(0.00001));
            next.rotation = rotation;
            next.center = craft::behavior::kurbo::Point::ZERO;
            let moved = next.to_doc(mv.to);
            let center = [(original.x - moved.x) as f32, (original.y - moved.y) as f32];
            if zoom.is_finite() && rotation.is_finite() && center.iter().all(|c| c.is_finite()) {
                v.pending.clear();
                v.zoom = zoom;
                v.rotation = rotation as f32;
                v.center = center;
                next.center = craft::behavior::kurbo::Point::new(f64::from(center[0]), f64::from(center[1]));
                xf = next;
            }
        }'''+s[end:]
put(p,s)
p=adapter/"src/shortcut_pad.rs";s=get(p)
s=once(s,"                v.fit_pending = false;\n                v.fill_pending = false;","                v.pending.clear();")
put(p,s)
# New shared brush panel/picker report their visible region. Preserve the
# separation of brush scroll from canvas navigation, and use the shared menu's
# normal wheel events in place of its removed per-menu scroll-offset API.
edit(ui/"panels/brush_panel/brushes.rs",'    let out = panel.show(ui);\n','    let out = panel.show(ui);\n    #[cfg(target_os = "android")]\n    crate::menus::pc_record_brush_rect(ui.ctx(), out.response.rect);\n')
p=ui/"tools/brush_picker.rs";s=get(p);anchor='    let out = with_rows(picker, compact.as_mut()).show(ui);\n'
assert s.count(anchor)==2
s=s.replace(anchor,anchor+'    #[cfg(target_os = "android")]\n    if out.open { crate::menus::pc_record_brush_rect(ui.ctx(), out.response.rect); }\n')
put(p,s)
p=adapter/"src/trackpad_wheel.rs";s=get(p)
s=once(s,'    let menu = photocraft_ui_egui::menus::pc_hovered_menu(ctx);\n    let native_delta = android_activity::pc_menu_scroll(menu.map(|m| m.0.value()));','    let menu = photocraft_ui_egui::menus::pc_menu_active(ctx);\n    let native_delta = android_activity::pc_menu_scroll(menu.then(|| egui::Id::new("pc-framework-menu").value()));')
s=s.replace("menu.is_none()","!menu").replace("menu.is_some()","menu")
s=once(s,"photocraft_ui_egui::brushes_tab::artcraft_brush_scroll_area","photocraft_ui_egui::menus::artcraft_brush_scroll_area")
start=s.index("    if let Some((key, offset, max)) = menu {")
end=s.index("\n    // Consume ONLY trackpad",start)
s=s[:start]+r'''    if menu && native_delta.is_finite() && native_delta != 0.0 {
        // Native menu samples have priority; inject once through the current framework.
        raw.events.retain(|event| !matches!(event, Event::MouseWheel { modifiers, .. } if !modifiers.any()));
        raw.events.push(Event::MouseWheel {
            unit: MouseWheelUnit::Point, delta: Vec2::new(0.0, native_delta / ctx.pixels_per_point()),
            phase: TouchPhase::Move, modifiers: egui::Modifiers::NONE, source: MouseWheelSource::Trackpad,
        });
        ctx.request_repaint();
    }
'''+s[end:]
put(p,s)
# The current upstream renderer uses the framework's registered SVG catalogue,
# not the removed PhotoCraft icons::paint helper. Keep the wheel's exact
# customization, full-size preview, hub artwork and scoped input capture.
p=adapter/"src/stylus_wheel.rs";s=get(p)
assert s.count("theme.kind.is_dark()")==2
s=s.replace("theme.kind.is_dark()","theme.dark")
oldpaint=between(s,"                    photocraft_ui_egui::icons::paint(","                    painter.text(icon_pos")
s=once(s,oldpaint,r'''                    let env = craft::ui::runtime::env::Env::of(ui);
                    let name = TOOLBAR_ICONS[item];
                    let id = craft::behavior::IconId::new(name);
                    let id = if craft::ui::primitives::has_icon(&id) { id } else {
                        craft::behavior::IconId::from(std::borrow::Cow::Owned(name.replace('-', "_")))
                    };
                    let spec = craft::ui::primitives::IconSpec::svg(id)
                        .data_color(craft::ui::style::DataColor::new(theme.text));
                    craft::ui::primitives::paint_icon(&painter, &env.tokens, env.direction,
                        egui::Rect::from_center_size(image_center, vec2(24.0, 24.0) * scale), &spec);
''')
put(p,s)
# Make the Android build exact, never rewrite the official workspace version.
p=adapter/"Cargo.toml";s=get(p)
s=once(s,'version = "0.23.1-android.5"','version = "0.24.2-android.2"')
s=once(s,'package = "com.artcraft.photocraft"','package = "com.artcraft.photocraft.candidate_v0242a2"')
s=once(s,'name = ".PhotoCraftActivity"','name = "com.artcraft.photocraft.PhotoCraftActivity"')
assert s.count('label = "PhotoCraft"')==2
s=s.replace('label = "PhotoCraft"','label = "PhotoCraft 0.24.2 Test"')
put(p,s)
# The published pad used the old craft-ui wrapper over egui::ComboBox.
# v0.24.2 replaces that wrapper with an editable text picker, and no longer
# declares craft-ui in workspace.dependencies. Our two fixed-option menus
# have no filter or dynamic-length search, so the pinned egui ComboBox
# is the equivalent API. Preserve all original rows, colors and callbacks.
p=adapter/"src/shortcut_pad.rs";s=get(p)
assert s.count("craft_ui::ComboBox::from_id_salt(")==2
s=s.replace("craft_ui::ComboBox::from_id_salt(","egui::ComboBox::from_id_salt(")
put(p,s)
p=adapter/"Cargo.toml";s=get(p)
s=once(s,"craft-ui = { workspace = true }\n","")
s=once(s,'craft = { workspace = true, features = ["settings"] }','craft = { workspace = true, features = ["settings", "ui"] }')
put(p,s)
# Validate every inherited dependency before handing off to cargo-apk2.
import tomllib
manifest=tomllib.loads(s)
workspace=tomllib.loads(get(up/"Cargo.toml"))["workspace"]["dependencies"]
for name, spec in manifest["dependencies"].items():
    if isinstance(spec,dict) and spec.get("workspace"):
        assert name in workspace, f"Unresolved inherited dependency: {name}"
assert "craft_ui::ComboBox" not in get(adapter/"src/shortcut_pad.rs")
print("PASS fixed-option pad preset/color menus and official v0.24.2 workspace dependencies")

# Compiler diagnostics from run 47779701711: the new shell exposes a typed
# ScreenMode, and the framework-owned Type editor no longer has a separate
# reset-pass tail (the official eframe::App now ends at ui_frame).
p=adapter/"src/shortcut_pad.rs";s=get(p)
s=once(s,'''        match app.ui.view.screen_mode.as_str() {
            "standard" => ScreenStep::Normal,
            "fullScreenWithMenuBar" => ScreenStep::WithToolbar,''','''        match app.ui.view.screen_mode {
            craft::ui::shell::ScreenMode::Standard => ScreenStep::Normal,
            craft::ui::shell::ScreenMode::FullScreenWithMenuBar => ScreenStep::WithToolbar,''')
put(p,s)
p=adapter/"src/lib.rs";s=get(p)
s=once(s,"        self.inner.finish_type_reset_pass(ui.ctx());\n","")
assert s.count("self.inner.ui(ui, _frame);")==1, "Android host must delegate to upstream eframe::App::ui"
assert "self.inner.finish_type_reset_pass(" not in s
assert "self.stylus_wheel.render(ui);" in s
assert "self.bridge.hide_native_keyboard()" in s
put(p,s)
print("PASS typed screen mode, shared Type lifecycle and owned icon identifiers migrated")

# Assert presence of each critical recovered feature and input ownership. These
# are source checks only, not device verification.
required={
 adapter/"src/lib.rs": ["self.stylus_wheel.capture","self.canvas_gesture.apply","self.shortcut_pad.input","self.pen_input.apply","hardware_keys::inject","self.android_fonts.poll","pc_keyboard_diag.show","pc_stylus_device_ids","app.set_wgpu(rs)","self.picker.poll(ctx)"],
 adapter/"src/stylus_wheel.rs": ["fn preview_actual_size","hover_blocked","const DEFAULT_SLOTS: [usize; 8]","paint_icon","stylus_wheel_pc.rgba"],
 adapter/"src/shortcut_pad.rs":["ring_hit","hover_blocked","artcraft_android_edge_pad"],
 ui/"panels/brand.rs":["Stylus Wheel","Touch Shortcut Pad","Refresh Shared Fonts","Keyboard Shortcuts","Diagnostics","theme_action(ui,"],
 ui/"menus/invoke.rs":["window.artcraft.showAiTools","help.artcraftStartupUpdates","file.artcraftRefreshFonts"],
 ui/"menus.rs":["artcraft_take_pc_menu_action","pc_cancel_owner","artcraft_brush_scroll_area"],
}
for p,markers in required.items():
    s=get(p)
    for m in markers: assert m in s,(str(p),m)
assert get(ui/"panels/brand.rs").count("theme_action(ui,")==14
assert not git("diff","--name-only","--diff-filter=U")
assert not git("diff","--name-only","--diff-filter=U",cwd=up)
print("PASS source preservation markers: complete recovered overlay, new title bar and canvas bridge, Android command catalogue")

# The framework stores the shown canvas transform in the window's egui context.
# PhotocraftApp::new creates an independent context for headless callers.
edit(adapter / "src/lib.rs", "let mut app = PhotocraftApp::new(\n",
     "let mut app = PhotocraftApp::with_context(\n                cc.egui_ctx.clone(),\n")

# The Android gesture router already applies pinch, pan and twist. Avoid a
# second transform from the same fingers in the shared canvas.
edit(ui / "canvas/document_display.rs",
     "options.touch_gestures = p.enhanced_controls.touch_gestures;",
     'options.touch_gestures = !cfg!(target_os = "android") && p.enhanced_controls.touch_gestures;')

# Scope the key hints to the actual unsaved-changes question. Leave the
# destructive Revert prompt on its dedicated upstream handling.
p = ui / "dialogs/discard_ui.rs"
anchor = "/// The host's id of the open question"
helper = r'''#[cfg(target_os = "android")]
pub(crate) fn run_android_question(app: &mut PhotocraftApp, ui: &mut egui::Ui) -> bool {
    use craft::i18n::Word;
    use craft::ui::runtime::env::{Env, WordRows, WordsOverride, with_env};

    let Some(id) = host_id(app) else { return false };
    if app.framework.dialogs.stack().top() != Some(id)
        || app.discard.as_ref().is_none_or(|p| p.id == "file.revert")
    {
        return false;
    }
    let ctx = ui.ctx().clone();
    let answer = ctx.input_mut(|input| {
        let at = input.events.iter().position(|e| matches!(e,
            egui::Event::Key { key: egui::Key::D | egui::Key::C | egui::Key::S,
                pressed: true, repeat: false, modifiers, .. } if !modifiers.any()))?;
        match input.events.remove(at) {
            egui::Event::Key { key: egui::Key::D, .. } => Some(CloseAnswer::DontSave),
            egui::Event::Key { key: egui::Key::C, .. } => Some(CloseAnswer::Cancel),
            _ => Some(CloseAnswer::Save),
        }
    });
    if let Some(answer) = answer {
        if let Some(question) = app.framework.dialogs.get_mut_by_id::<HostedUnsavedChangesDialog>(id) {
            question.set_answer(answer);
        }
        if let Err(error) = crate::dialogs::confirm(app, &ctx, id) {
            app.ui.status = error;
            app.ui.status_error = true;
        }
        return true;
    }
    let env = Env::of(ui);
    let mut rows = WordRows::new();
    for (word, key) in [
        (Word::keyed("unsaved.dontSave", "Don't Save"), "D"),
        (Word::keyed("common.cancel", "Cancel"), "C"),
        (Word::keyed("unsaved.save", "Save"), "S"),
    ] {
        rows = rows.row(word, format!("({key}) {}", env.words.get(word)));
    }
    with_env(ui, |scope| scope.words = Some(WordsOverride::Overlay(rows)),
        |ui| app.framework.dialogs.run(ui));
    true
}

'''
edit(p, anchor, helper + anchor)
edit(ui / "dialogs.rs", "    app.framework.dialogs.run(ui);",
     '''    #[cfg(target_os = "android")]
    if !crate::discard_ui::run_android_question(app, ui) {
        app.framework.dialogs.run(ui);
    }
    #[cfg(not(target_os = "android"))]
    app.framework.dialogs.run(ui);''')

# Reuse Android.5's compass artwork with the new framework's interactive dial.
old_compass = get(prior_ui / "canvas/rotate_view.rs")
face = between(old_compass, "    painter.circle_filled(r.center()", "    if response.clicked()")
face = face.replace("view.rotation", "rotation").replace("xf.flip", "flip")
p = ui / "canvas/document_display.rs"
put(p, get(p) + '''
#[cfg(target_os = "android")]
fn paint_android_compass(ui: &egui::Ui, r: Rect, rotation: f32, flip: bool, hover: bool) {
    use egui::{Align2, Stroke, vec2};
    let painter = ui.painter();
    let t = crate::theme::Tokens::get(ui.ctx());
''' + face + "}\n")
edit(p, '        RotateView::new("Rotate View", Bind::bound(&mut rotation), shown.flip_x).show_at(ui, RotateView::compass_rect(ui, rect));',
     '''        #[cfg(target_os = "android")]
        let dial = egui::Align2::RIGHT_TOP.align_size_within_rect(egui::Vec2::splat(36.0), rect.shrink(10.0));
        #[cfg(not(target_os = "android"))]
        let dial = RotateView::compass_rect(ui, rect);
        RotateView::new("Rotate View", Bind::bound(&mut rotation), shown.flip_x).show_at(ui, dial);
        #[cfg(target_os = "android")]
        paint_android_compass(ui, dial, rotation as f32, shown.flip_x, ui.rect_contains_pointer(dial));''')
