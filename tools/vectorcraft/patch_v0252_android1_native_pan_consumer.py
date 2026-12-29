"""Consume scoped native pan origin at the pinned Android egui-winit callback.

Apply after patch_v0252_android1_canvas_input.py. This overlay intentionally
leaves normal wheel source/phase and native callback payloads intact. It uses
a conservative previous-pass route; unproven routes keep original deltas.
No old global classifier or legacy popup/trackpad sign patch may run with it.
"""
import argparse
import json
from pathlib import Path

CHANGES = json.loads(r'''[
  [
    "source/craft-libs/crates/ui-contract/src/runtime/wheel.rs",
    "pub(crate) struct State {\n",
    "/// Publish a conservative route for the next synchronous Android pan callback.\n/// The framework's real wheel split still owns delivery. A competing\n/// field, latched owner, overlapping taker or overlay prevents canvas remap.\n#[cfg(target_os = \"android\")]\npub(crate) fn vc_publish_pan_route(ctx: &Context) {\n    let viewport = pass::current_viewport(ctx);\n    let (popup, modal, overlays) = crate::runtime::overlay::vc_pan_layers(ctx);\n    let popup = popup || egui::Popup::is_any_open(ctx);\n    let focused = focus::focused_stop(ctx).map(|(owner, _)| owner);\n    let field = focus::record(ctx, viewport).host_text || ctx.text_edit_focused();\n    let (rect, blockers) = PerViewport::<State>::with(ctx, viewport, |state| {\n        let Some(owner) = state.vc_canvases.first().copied().filter(|_| state.vc_canvases.len() == 1) else {\n            return (None, Vec::new());\n        };\n        if modal || popup || field\n            || state.armed.is_some_and(|id| id != owner)\n            || state.gesture.owner.is_some_and(|id| id != owner)\n            || state.this.iter().any(|t| t.field && Some(t.owner) == focused)\n        {\n            return (None, Vec::new());\n        }\n        let Some(taker) = state.this.iter().find(|t| t.owner == owner && t.zoom && t.horizontal && t.vertical && !t.gated) else {\n            return (None, Vec::new());\n        };\n        let rect = taker.rect;\n        let mut blockers: Vec<egui::Rect> = state.this.iter()\n            .filter(|t| t.owner != owner && (t.horizontal || t.vertical || t.zooms_view)\n                && t.rect.intersects(rect) && !t.rect.contains_rect(rect))\n            .map(|t| t.rect).collect();\n        blockers.extend(overlays);\n        (Some(rect), blockers)\n    });\n    let route = (rect, blockers, popup, modal);\n    ctx.data_mut(|d| d.insert_temp(Id::new(\"vectorcraft-v0252-pan-route\").with(viewport), route));\n}\n\n/// The synthetic glass midpoint remains available to the wheel router,\n/// but must not be interpreted as a real resting tool pointer.\n#[doc(hidden)]\npub fn vc_glass_hover_suppressed(ctx: &Context) -> bool {\n    #[cfg(target_os = \"android\")]\n    {\n        return ctx.data(|d| d.get_temp::<bool>(Id::new(\"vectorcraft-android-glass-pan-hide-cursor\")).unwrap_or(false));\n    }\n    #[cfg(not(target_os = \"android\"))]\n    {\n        let _ = ctx;\n        false\n    }\n}\n\npub(crate) struct State {\n"
  ],
  [
    "source/craft-libs/crates/ui-contract/src/runtime/overlay.rs",
    "pub(crate) fn end_pass(ctx: &Context) {",
    "/// Current pass's layers for the isolated Android callback route.\n#[cfg(target_os = \"android\")]\npub(crate) fn vc_pan_layers(ctx: &Context) -> (bool, bool, Vec<Rect>) {\n    let viewport = pass::current_viewport(ctx);\n    let (popup, modal, blockers) = with_pass(ctx, |pass| {\n        let live = || pass.current.iter().filter(|entry| !entry.exiting);\n        (live().any(|entry| entry.rank == Rank::Popup),\n         live().any(|entry| entry.blocks_window()),\n         live().map(|entry| entry.rect).collect())\n    });\n    (popup, modal || modal_elsewhere(ctx, viewport), blockers)\n}\n\npub(crate) fn end_pass(ctx: &Context) {"
  ],
  [
    "source/craft-libs/crates/ui-contract/src/runtime/frame.rs",
    "    focus::end(&ctx);\n    let sweeps:",
    "    focus::end(&ctx);\n    #[cfg(target_os = \"android\")]\n    wheel::vc_publish_pan_route(&ctx);\n    let sweeps:"
  ],
  [
    "source/craft-libs/crates/ui-canvas/src/canvas/tool_host.rs",
    "        let over = phase.is_press() || matches!(phase, PressPhase::Hover) || state.gesture.is_some();",
    "        let vc_glass_hover = crate::runtime::wheel::vc_glass_hover_suppressed(&ctx);\n        let over = phase.is_press() || (!vc_glass_hover && matches!(phase, PressPhase::Hover)) || state.gesture.is_some();"
  ],
  [
    "source/craft-libs/crates/ui-canvas/src/canvas/tool_host.rs",
    "        let resting = matches!(phase, PressPhase::Hover) && state.gesture.is_none() && !disabled;",
    "        let resting = !vc_glass_hover && matches!(phase, PressPhase::Hover) && state.gesture.is_none() && !disabled;"
  ],
  [
    "source/craft-libs/crates/ui-canvas/src/canvas/tool_host.rs",
    "        if !self.hover_scrolls\n            || self.state.gesture.is_some()",
    "        if crate::runtime::wheel::vc_glass_hover_suppressed(self.ctx)\n            || !self.hover_scrolls\n            || self.state.gesture.is_some()"
  ],
  [
    "source/craft-libs/crates/ui-canvas/src/canvas/tool_host.rs",
    "            PressPhase::Hover => {\n                self.state.spent = false;",
    "            PressPhase::Hover => {\n                self.state.spent = false;\n                if crate::runtime::wheel::vc_glass_hover_suppressed(self.ctx) {\n                    return;\n                }"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/canvas.rs",
    "    let wait = cursor::hover_wait(&mut app.canvas.view_moved, ViewKey::of(&space.view), craft::ui::runtime::frame::clock(ctx));",
    "    if craft::ui::runtime::wheel::vc_glass_hover_suppressed(ctx) {\n        // Reset borrowed/hovered tool without hit-testing the synthetic midpoint.\n        let held = held_mods(ctx);\n        let view = app.view_info();\n        app.session.hover_tool_at(None, &held, view);\n        return;\n    }\n    let wait = cursor::hover_wait(&mut app.canvas.view_moved, ViewKey::of(&space.view), craft::ui::runtime::frame::clock(ctx));"
  ],
  [
    "vendor/egui-winit/src/lib.rs",
    "            WindowEvent::CursorMoved { position, .. } => {\n                self.on_cursor_moved(window, *position);",
    "            WindowEvent::CursorMoved { position, .. } => {\n                #[cfg(target_os = \"android\")]\n                if winit::platform::android::vc_pan_origin() != Some(winit::platform::android::VcPanOrigin::Glass) {\n                    self.egui_ctx.data_mut(|d| d.insert_temp(egui::Id::new(\"vectorcraft-android-glass-pan-hide-cursor\"), false));\n                }\n                self.on_cursor_moved(window, *position);"
  ],
  [
    "vendor/egui-winit/src/lib.rs",
    "            WindowEvent::MouseInput { state, button, .. } => {\n                self.on_mouse_button_input(*state, *button);",
    "            WindowEvent::MouseInput { state, button, .. } => {\n                #[cfg(target_os = \"android\")]\n                self.egui_ctx.data_mut(|d| d.insert_temp(egui::Id::new(\"vectorcraft-android-glass-pan-hide-cursor\"), false));\n                self.on_mouse_button_input(*state, *button);"
  ],
  [
    "vendor/egui-winit/src/lib.rs",
    "            WindowEvent::Touch(touch) => {\n                self.on_touch(window, touch);",
    "            WindowEvent::Touch(touch) => {\n                #[cfg(target_os = \"android\")]\n                self.egui_ctx.data_mut(|d| d.insert_temp(egui::Id::new(\"vectorcraft-android-glass-pan-hide-cursor\"), false));\n                self.on_touch(window, touch);"
  ],
  [
    "vendor/egui-winit/src/lib.rs",
    "            let phase = to_egui_touch_phase(phase);\n            let modifiers = self.modifiers;\n            self.egui_input.events.push(egui::Event::MouseWheel {",
    "            let phase = to_egui_touch_phase(phase);\n            let modifiers = self.modifiers;\n            #[cfg(target_os = \"android\")]\n            let delta = {\n                use winit::platform::android::{vc_pan_origin, vc_pan_gain, VcPanOrigin};\n                type Route = (Option<egui::Rect>, Vec<egui::Rect>, bool, bool);\n                let origin = vc_pan_origin();\n                let route = self.egui_ctx.data(|d| d.get_temp::<Route>(\n                    egui::Id::new(\"vectorcraft-v0252-pan-route\").with(self.viewport_id)));\n                let popup_now = egui::Popup::is_any_open(&self.egui_ctx);\n                let mut canvas = false;\n                let mut popup = popup_now;\n                if let Some((rect, blockers, previous_popup, modal)) = route {\n                    popup |= previous_popup;\n                    canvas = !popup && !modal && !self.any_pointer_button_down\n                        && self.pointer_pos_in_points.is_some_and(|at| {\n                            rect.is_some_and(|r| r.contains(at)) && !blockers.iter().any(|r| r.contains(at))\n                        })\n                        && !self.egui_input.events.iter().any(|e| matches!(e,\n                            egui::Event::Key { .. } | egui::Event::WindowFocused(false) |\n                            egui::Event::PointerButton { pressed: true, .. }));\n                }\n                let known = if unit == egui::MouseWheelUnit::Point { origin } else { None };\n                let (x, y) = vc_pan_gain(known, popup, canvas, modifiers.any());\n                if let Some(origin) = known {\n                    let hidden = canvas && origin == VcPanOrigin::Glass;\n                    self.egui_ctx.data_mut(|d| d.insert_temp(\n                        egui::Id::new(\"vectorcraft-android-glass-pan-hide-cursor\"), hidden));\n                }\n                egui::vec2(delta.x * x, delta.y * y)\n            };\n            self.egui_input.events.push(egui::Event::MouseWheel {"
  ]
]''')

# Resolve the boundary before the framework resumes a latched canvas gesture.
WHEEL = "source/craft-libs/crates/ui-contract/src/runtime/wheel.rs"
close = "        let ended = state.close_gesture(pressed_on.is_some(), now);"
eligible = "                let eligible: Vec<_> = state\n                    .last\n                    .iter()\n                    .copied()"
CHANGES.extend([
    (WHEEL, close, """        // Only an opted-in document can surrender its wheel. Keep captured
        // drags, touch transforms and pointerless pinch on their normal paths.
        let vc_excluded = vc_canvases.first().copied().filter(|owner| {
            vc_canvases.len() == 1 && wheel_in.is_some() && captured != Some(*owner)
                && hover.is_some_and(|at| {
                    let layer = state.last_layers.get(owner).copied().flatten();
                    under.as_ref().is_some_and(|top| !top.holds(layer))
                        || !state.last.iter().any(|t| t.owner == *owner && t.rect.contains(at))
                })
        });
        if let Some(id) = vc_excluded {
            if state.device_ended.is_some_and(|swipe| swipe.owner == id) {
                state.device_ended = None;
            }
            if state.gesture.owner == Some(id) {
                let _ = state.close_gesture(false, f64::INFINITY);
            }
            state.eases.remove(&id);
            state.carries.remove(&id);
        }
""" + close),
    (WHEEL, eligible, eligible + "\n                    .filter(|taker| Some(taker.owner) != vc_excluded)"),
    ("source/craft-libs/crates/ui-contract/tests/it/runtime/wheel.rs",
     "fn wheel_event(unit:", """fn vc_panel_tick(x: f32) -> Vec<Event> {
    vec![Event::PointerMoved(Pos2::new(x, 60.0)), Event::MouseWheel {
        unit: MouseWheelUnit::Point, delta: Vec2::new(0.0, -12.0),
        phase: TouchPhase::Move, modifiers: Modifiers::NONE, source: MouseWheelSource::Trackpad,
    }]
}

#[trial]
fn vc_android_canvas_hands_scroll_to_panel() {
    let canvas = Id::unique("vc_canvas");
    let panel = Id::unique("vc_panel");
    let seen = Rc::new(RefCell::new(Vec::new()));
    let log = seen.clone();
    let mut fixture = Fixture::new(move |ui| {
        let ctx = ui.ctx();
        register(ctx, WheelTaker::new(canvas, Rect::from_min_size(Pos2::ZERO, Vec2::splat(200.0))).vertical(true).zoom(true));
        register(ctx, WheelTaker::new(panel, Rect::from_min_size(Pos2::new(200.0, 0.0), Vec2::splat(150.0))).vertical(true));
        craft_ui::runtime::wheel::vc_register_android_canvas(ctx, canvas);
        for id in [canvas, panel] {
            if take_share(ctx, id).is_some_and(|w| w.scroll.y != 0.0) {
                log.borrow_mut().push(id);
            }
        }
    });
    fixture.settle();
    fixture.frame(vc_panel_tick(170.0));
    assert_eq!(&*seen.borrow(), &[canvas]);
    seen.borrow_mut().clear();
    fixture.frame(vc_panel_tick(220.0));
    assert_eq!(&*seen.borrow(), &[panel]);
    seen.borrow_mut().clear();
    fixture.frame(vec![Event::PointerButton { pos: Pos2::new(170.0,60.0), button: egui::PointerButton::Primary, pressed: true, modifiers: Modifiers::NONE }]);
    fixture.frame(vec![Event::PointerButton { pos: Pos2::new(170.0,60.0), button: egui::PointerButton::Primary, pressed: false, modifiers: Modifiers::NONE }]);
    fixture.frame(vc_panel_tick(170.0));
    assert!(seen.borrow().contains(&canvas));
    seen.borrow_mut().clear();
    fixture.frame(vc_panel_tick(375.0));
    assert!(!seen.borrow().contains(&canvas));
}

fn wheel_event(unit:"""),
])

def patch(root: Path) -> None:
    prepared = {}
    for relative, old, new in CHANGES:
        path = root / relative
        source = prepared[path] if path in prepared else path.read_text()
        if source.count(old) != 1:
            raise ValueError(f"v0252 native consumer drift: {relative}: {old[:80]!r}")
        prepared[path] = source.replace(old, new, 1)
    for path, source in prepared.items():
        path.write_text(source)
    print("PASS: native callback consumer and conservative canvas/overlay route staged")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("builder", type=Path)
    patch(parser.parse_args().builder)
