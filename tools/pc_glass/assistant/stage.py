from pathlib import Path
import shutil
root = Path("source/photocraft/crates/ui-egui")
here = Path(__file__).parent
def patch(file, needle, new):
    path = root / file
    data = path.read_text()
    assert data.count(needle) == 1, file
    path.write_text(data.replace(needle, new))
patch("src/lib.rs", "mod app;", "mod app;\npub mod assistant;")
patch("src/app/frame.rs", "        crate::dialogs::run(self, ui);", "        crate::assistant::draw(self, &ctx);\n        crate::dialogs::run(self, ui);")
patch("Cargo.toml", "[dependencies]\n", '[dependencies]\npc64 = { package = "base64", version = "0.22" }\nureq = { version = "=2.12.1", default-features = false, features = ["tls"] }\n')
dest = root / "src/assistant"
dest.mkdir()
for name in ["mod.rs", "poster.rs"]:
    shutil.copyfile(here / name, dest / name)

adapter = Path("adapters/photocraft")
java = adapter / "java/com/artcraft/photocraft/PhotoCraftActivity.java"
j = java.read_text()
for anchor, extra in [
    ("super.onCreate(savedInstanceState);", "if (savedInstanceState == null) pcReceivePoster(getIntent());"),
    ("super.onNewIntent(intent);", "pcReceivePoster(intent);"),
]:
    assert j.count(anchor)==1, anchor
    j = j.replace(anchor, anchor+"\n        "+extra)
for anchor, extra in [
    ("super.onActivityResult(requestCode, resultCode, data);", "if (requestCode == PC_ART_PICK) { pcPickArt(resultCode, data); return; }"),
    ("intentPaths.offer(stage.getAbsolutePath());", 'if (Intent.ACTION_SEND.equals(intent.getAction()) && intent.getType()!=null && intent.getType().startsWith("image/")) { pcSharedArt=pcArtInfo(stage); if(pcAwaitImage.compareAndSet(true,false)){pcAutoArt.set(pcSharedArt);} else intentPaths.offer(stage.getAbsolutePath()); } else intentPaths.offer(stage.getAbsolutePath());'),
]:
    assert j.count(anchor)==1, anchor
    j = j.replace(anchor, extra if anchor.startswith("intentPaths.") else anchor+"\n        "+extra)
java.write_text(j[:j.rindex("}")] + (here / "exchange.java.inc").read_text() + "}\n")
rust = adapter / "src/lib.rs"
s = rust.read_text()
start = s.index("    fn commit_if_mapped(&self, path: &str)")
end = s.index("\n    }",start)+6
method = s[start:end]
assert 'jni_str!("pcCommitIfMapped")' in method and 'Ok(value)' in method
s = s[:end] + "\n" + method.replace("commit_if_mapped","poster_exchange").replace("pcCommitIfMapped","pcPosterExchange") + s[end:]
anchor = "self.picker.poll(ctx);"
assert s.count(anchor)==1
s = s.replace(anchor, anchor+"\n        photocraft_ui_egui::assistant::exchange(|cmd|self.bridge.poster_exchange(cmd),ctx);")
rust.write_text(s)

# The Window command is separate from the existing AI Tools panel.
key = '("window.artcraft.showAiTools", "Show AI Tools", &["Window"], None),'
patch("../engine-core/src/shell_commands.rs", key, key+'''
    #[cfg(target_os = "android")]
    ("window.artcraft.assistant", "Show / Hide AI Assistant", &["Window"], Some("Cmd+Shift+F12")),''')
key = 'if id == "window.artcraft.showAiTools" {'
patch("src/menus/invoke.rs", key, '''if id == "window.artcraft.assistant" {
        let visible = crate::assistant::toggle();
        ctx.request_repaint();
        return Some(Ok(json!({"visible":visible})));
    }
    #[cfg(target_os = "android")]
    ''' + key)
key = 'ui.menu_button("Appearance", |ui| {'
patch("src/panels/brand.rs",key,'''if ui.button(crate::assistant::label()).clicked() {
                crate::assistant::toggle();
                ui.ctx().request_repaint();
                ui.close();
            }
            '''+key)

# The row rectangle comes from the live list, including dock resizing and
# clipping. Never route by a hard-coded right sidebar width.
def replace_once(path, before, after):
    data = path.read_text()
    assert data.count(before) == 1, (path,before,data.count(before))
    path.write_text(data.replace(before,after))
body = Path('source/pc-craft/crates/layers/src/ui/panel/body.rs')
anchor = '    let mut hovered = None;'
replace_once(body,anchor,'''    let scrolling_rows = ctx.input(|i| i.smooth_scroll_delta.y.abs() > 0.01
        || i.events.iter().any(|e| matches!(e,egui::Event::MouseWheel{..})));
''' + anchor)
replace_once(body,'if item.row.hovered','if !scrolling_rows && item.row.hovered')
anchor = '    BodyOutput { events, response: out.response, drop_preview, hovered }'
replace_once(body,anchor,'''    let area = (ctx.cumulative_frame_nr(), out.response.rect.intersect(ui.clip_rect()), ui.layer_id());
    ctx.data_mut(|d| d.insert_temp(egui::Id::new("pc-android-layer-rows"), area));
''' + anchor)
shutil.copyfile(here/'panel_policy.rs',adapter/'src/panel_policy.rs')
anchor="    fn body(&mut self, panel: &String, ui: &mut egui::Ui, _: &mut BodyCx<'_>) {"
patch('src/panels/panel_docking.rs',anchor,anchor+'''
        if matches!(panel.as_str(),"history"|"actions"|"channels"|"paths"|"layerComps"|"swatches"|
            "brushes"|"brushSettings"|"gradients"|"patterns"|"toolPresets"|"adjustments") {
            let key=egui::Id::new(format!("pc-r1-{panel}").as_str());
            let area=(ui.ctx().cumulative_frame_nr(),ui.max_rect().intersect(ui.clip_rect()),ui.layer_id());
            ui.ctx().data_mut(|d|d.insert_temp(key,area));
        }
''')
# Include the tab bar and fixed chrome even on replayed panel bodies.
dock_area = Path("source/pc-craft/crates/ui-patterns/src/patterns/dock/area.rs")
anchor = '    let focused = report\n        .shown'
replace_once(dock_area,anchor,'''    let pc_groups: Vec<(String, egui::Rect)> = report.shown.iter().filter_map(|g| {
        let name = (&g.panel as &dyn std::any::Any).downcast_ref::<String>()?;
        if scene.spec(&g.panel).canvas || name == "toolbar" { return None; }
        Some((name.clone(),g.rect))
    }).collect();
    let pc_snapshot = (ctx.cumulative_frame_nr(),std::sync::Arc::new(pc_groups));
    ctx.data_mut(|d| d.insert_temp(egui::Id::new("pc-r2-dock-groups"),pc_snapshot));
''' + anchor)
shutil.copyfile(here/'layer_input.rs',adapter/'src/layer_input.rs')
replace_once(rust,'mod trackpad_wheel;', 'mod layer_input;\nmod trackpad_wheel;')
anchor='self.canvas_gesture.route(ctx, raw, self.shortcut_pad.finger_mode());'
replace_once(rust,anchor,'layer_input::route(ctx, raw);\n        '+anchor)
wheel=adapter/'src/trackpad_wheel.rs'
anchor='let brush_target = |point: Pos2| brush_open && ('
replace_once(wheel,anchor,'''let brush_target = |point: Pos2| crate::layer_input::scroll_hit(ctx,point) || brush_open && (''')
anchor='if !menu { raw.events.push(Event::PointerMoved(pos)); }'
replace_once(wheel,anchor,'''if !menu {
            let parked = ctx.pointer_hover_pos().filter(|p| crate::layer_input::scroll_hit(ctx,*p));
            raw.events.push(Event::PointerMoved(parked.unwrap_or(pos)));
        }''')
replace_once(wheel,'for _ in 0..16 {','for _ in 0..32 {')
print("PASS: layer row bounds, touch arbitration and native/Java wheel paths staged")

# Resolve the inspector before either native pan or the Java pinch fallback.
anchor='let native = android_activity::pc_pad_gesture_take();'
replace_once(wheel,anchor,anchor+'''
    let modified = pc_modified_wheel || raw.events.iter().any(|e|
        matches!(e,Event::MouseWheel{modifiers,..} if modifiers.any()));
    let packet = native_wheel_present || !native.is_empty()
        || raw.events.iter().any(|e|matches!(e,Event::Zoom(_)));
    if let Some(at) = crate::layer_input::inspector(ctx,raw,menu || modified || brush_open,packet) {
        let mut received = packet;
        let mut fallback = 0.0_f32;
        for _ in 0..32 {
            let Ok(Some(data)) = bridge.poll_trackpad_scroll() else { break };
            received = true;
            if let Some(dy) = data.split(',').nth(1).and_then(|v|v.parse::<f32>().ok()).filter(|v|v.is_finite()) {
                fallback += dy * 42.0;
            }
        }
        for _ in 0..64 {
            let Ok(Some(_)) = bridge.poll_trackpad_pinch() else { break };
            received = true;
        }
        if received {
            let dy=native.iter().any(|g|g[0].abs()+g[1].abs()>0.01)
                .then(|| native.iter().map(|g|g[1]/ppp).filter(|v|v.is_finite()).sum::<f32>());
            crate::layer_input::capture(ctx,at,raw,crate::layer_input::policy::choose_delta(dy,fallback));
        }
        return;
    }''')
canvas = adapter/'src/canvas_gesture.rs'
# Scope the axis change to the validated trackpad view transform.
anchor = 'from: at, to: at + delta,'
assert anchor in canvas.read_text().split('pub(crate) fn trackpad_view(',1)[1].split('\n    }',1)[0]
replace_once(canvas,anchor,'''from: at, to: {
                let (x,y) = crate::layer_input::policy::trackpad_canvas_pan(delta.x,delta.y);
                at + egui::vec2(x,y)
            },''')
anchor='if photocraft_ui_egui::menus::pc_menu_active(ctx) {'
replace_once(canvas,anchor,'if crate::layer_input::owns_frame(ctx) || photocraft_ui_egui::menus::pc_menu_active(ctx) {')
anchor='if area.contains(pos) && !brush_hit'
replace_once(canvas,anchor,'if area.contains(pos) && !crate::layer_input::scroll_hit(ctx,pos) && !brush_hit')

# Keep the layer list's wheel entirely outside the canvas raw input stream.
replace_once(rust,'layer_input::route(ctx, raw);','''layer_input::route(ctx, raw);
        layer_input::isolate(ctx, raw);''')
runtime = Path('source/pc-craft/crates/ui-contract/src/runtime/wheel.rs')
anchor = '    let (wake, readers) = PerViewport::<State>::with(ctx, viewport, |state| {'
replace_once(runtime,anchor,'''    // Consume once, including when the vertical delta is zero or the list
    // has reached its limit. An egui re-layout must not repeat the input.
    let pc_frame = ctx.cumulative_frame_nr();
    let pc_layers = ctx.data_mut(|d| {
        let key = Id::new("pc-exclusive-layer-wheel");
        let packet = d.get_temp::<(u64,Pos2,f32,egui::Rect,Id)>(key);
        d.remove::<(u64,Pos2,f32,egui::Rect,Id)>(key);
        packet
    });
''' + anchor)
anchor = '        (state.wake(now), readers)'
replace_once(runtime,anchor,'''        if let Some((frame, at, dy, panel, panel_id)) = pc_layers
            && pc_frame.saturating_sub(frame) <= 1 && !blocked && modal_family.is_none() && dy.is_finite()
        {
            // Only registered scrolling controls under the layer rows qualify.
            // Ignore available room: the collection clamps its own offset.
            state.shares.clear();
            state.recipients.clear();
            let target = if panel_id==Id::new("pc-android-properties") {
                // Resolve the main inspector viewport even over a child field,
                // fixed document header, section label or scrollbar gutter.
                state.last.iter().filter(|t| t.scrolls && t.vertical
                    && panel.contains(t.rect.center()) && t.rect.width() >= panel.width()*0.45)
                    .max_by(|a,b| a.rect.intersect(panel).area().total_cmp(&b.rect.intersect(panel).area()))
            } else {
                state.last.iter().filter(|t| t.scrolls && t.vertical && !t.gated && !t.field && t.rect.contains(at) && panel.contains(t.rect.center()) && t.rect.area()<=panel.area()*1.05)
                    .min_by(|a,b| a.rect.area().total_cmp(&b.rect.area()))
            };
            if let Some(owner) = target.map(|t| t.owner).filter(|_|dy != 0.0)
            {
                state.shares.retain(|(id,_)| *id != owner);
                state.recipients.push((owner, owner));
                state.shares.push((owner,Wheel::new(Vec2::new(0.0,dy), Mods::NONE,
                    WheelUnit::Point, WheelPhase::Move).at(at)));
            }
        }
''' + anchor)

# Properties uses the same exclusive wheel path as Layers but retains its
# own buttons, sliders, native taps and scrollbar dragging.
anchor = 'pub(super) fn panel(app: &mut PhotocraftApp, ui: &mut egui::Ui) {'
patch('src/panels/properties.rs', anchor, anchor+'''
    let pc_bounds = ui.max_rect().intersect(ui.clip_rect());
    let pc_panel = (ui.ctx().cumulative_frame_nr(), pc_bounds, ui.layer_id());
    ui.ctx().data_mut(|d| d.insert_temp(egui::Id::new("pc-android-properties"),pc_panel));
''')

# Scope the glass material to the New Document form. Do not tint other
# dialogs, nested popup surfaces, the colour swatch or the blue Create action.
shared = Path('source/pc-craft/crates')
form = shared / 'ui-patterns/src/patterns/form_dialogs/new_document.rs'
anchor = '        let shown = dialog.show(ui, |ui, form, values| body(ui, form, values, &shared));'
replace_once(form,anchor,'''        let pc_new = egui::Id::new("pc-new-document-form");
        ui.ctx().data_mut(|d| d.insert_temp(pc_new,true));
''' + anchor + '''
        ui.ctx().data_mut(|d| d.remove::<bool>(pc_new));''')
anchor = '        Stack::new().fill().surface(SurfaceKind::Sunken).pad(Pad::Roomy).show(ui, |ui, _| {'
replace_once(form,anchor,'''        let pane = Stack::new().fill();
        let pane = if egui::layers::pc_glass_enabled() { pane } else { pane.surface(SurfaceKind::Sunken) };
        pane.pad(Pad::Roomy).show(ui, |ui, _| {
            if egui::layers::pc_glass_enabled() {
                let bounds = ui.max_rect().intersect(ui.clip_rect());
                let ink = if ui.visuals().dark_mode { egui::Color32::from_white_alpha(16) }
                          else { egui::Color32::from_black_alpha(12) };
                ui.painter().rect_filled(bounds,10.0,ink);
                let edge = if ui.visuals().dark_mode { egui::Color32::from_white_alpha(36) }
                           else { egui::Color32::from_black_alpha(28) };
                ui.painter().rect_stroke(bounds,10.0,egui::Stroke::new(1.0,edge),egui::StrokeKind::Inside);
            }''')
surface = shared / 'ui-contract/src/primitives/surface.rs'
anchor = '                egui::layers::pc_dialog(rect,fill.g() < 128,&self.painter)'
replace_once(surface,anchor,'''                let dark = fill.g() < 128;
                if self.painter.ctx().data(|d| d.get_temp::<bool>(egui::Id::new("pc-new-document-form")).unwrap_or(false)) {
                    egui::layers::pc_style_controls(&self.painter,self.slot,dark,true);
                    egui::layers::pc_document(rect,dark,&self.painter)
                } else { egui::layers::pc_dialog(rect,dark,&self.painter) }''')
