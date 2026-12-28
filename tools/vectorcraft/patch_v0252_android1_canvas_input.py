"""Opt-in VectorCraft 0.25.2 canvas fallback for the pinned framework.

Source-only overlay. Apply to a disposable builder tree, never to production.
All anchors must match before any writes. Native wheel routing remains primary.
"""
import argparse
import json
from pathlib import Path

CHANGES = json.loads(r'''[
  [
    "source/craft-libs/crates/ui-contract/src/runtime/wheel.rs",
    "pub(crate) struct State {",
    "// VectorCraft 0.25.2: explicit legacy touch fallback, not an injected egui event.\n// Contacts must begin inside the same canvas. Native touch or a conflicting\n// wheel/zoom packet suppresses the fallback for the rest of that contact run.\n#[derive(Default)]\nstruct VcLegacyTouch {\n    owner: Option<Id>,\n    down: Vec<(egui::TouchDeviceId, egui::TouchId, Pos2)>,\n    blocked: bool,\n}\n\nimpl VcLegacyTouch {\n    fn center(&self) -> Option<Pos2> {\n        (self.down.len() == 2 && self.down[0].0 == self.down[1].0)\n            .then(|| self.down[0].2.lerp(self.down[1].2, 0.5))\n    }\n\n    fn step(&mut self, target: Option<(Id, egui::Rect)>, events: &[egui::Event],\n            native: bool, competing: bool) -> Option<(Pos2, Vec2)> {\n        let Some((owner, rect)) = target else {\n            *self = Self::default();\n            return None;\n        };\n        if self.owner != Some(owner) {\n            *self = Self { owner: Some(owner), ..Self::default() };\n        }\n        if native || competing {\n            self.blocked = true;\n        }\n        let mut delta = Vec2::ZERO;\n        for event in events {\n            match event {\n                egui::Event::WindowFocused(false) => {\n                    *self = Self::default();\n                    return None;\n                }\n                egui::Event::Touch { device_id, id, phase, pos, .. } => {\n                    let index = self.down.iter().position(|(d, i, _)| d == device_id && i == id);\n                    match phase {\n                        egui::TouchPhase::Start => {\n                            if self.down.is_empty() {\n                                self.blocked = native || competing;\n                            }\n                            if index.is_some() || !rect.contains(*pos) || self.down.len() >= 2 {\n                                self.blocked = true;\n                            }\n                            if index.is_none() {\n                                self.down.push((*device_id, *id, *pos));\n                            }\n                            if self.down.len() == 2 && self.center().is_none() {\n                                self.blocked = true;\n                            }\n                            delta = Vec2::ZERO;\n                        }\n                        egui::TouchPhase::Move => {\n                            let before = self.center();\n                            if let Some(i) = index {\n                                self.down[i].2 = *pos;\n                            } else {\n                                self.blocked = true;\n                            }\n                            if !rect.contains(*pos) {\n                                self.blocked = true;\n                            }\n                            if let (Some(a), Some(b)) = (before, self.center()) {\n                                delta += b - a;\n                            }\n                        }\n                        egui::TouchPhase::End | egui::TouchPhase::Cancel => {\n                            if let Some(i) = index {\n                                self.down.remove(i);\n                            }\n                            self.blocked = !self.down.is_empty();\n                            delta = Vec2::ZERO;\n                        }\n                    }\n                }\n                _ => {}\n            }\n        }\n        if self.blocked || native || competing || !delta.is_finite() || delta == Vec2::ZERO {\n            return None;\n        }\n        self.center().filter(|at| rect.contains(*at) && self.down.iter().all(|(_, _, p)| rect.contains(*p))).map(|at| (at, delta))\n    }\n}\n\n/// Opt in only a live VectorCraft document canvas, not a generic canvas or a preview.\n/// Registration is per viewport and per pass, like the ordinary wheel takers.\n#[doc(hidden)]\npub fn vc_register_android_canvas(ctx: &Context, owner: Id) {\n    if crate::runtime::overlay::drawing_exiting(ctx) {\n        return;\n    }\n    crate::runtime::replay::journal(ctx, || owner, |ctx, &owner| vc_register_android_canvas(ctx, owner));\n    PerViewport::<State>::with(ctx, pass::current_viewport(ctx), |state| {\n        if !state.vc_canvases.contains(&owner) {\n            state.vc_canvases.push(owner);\n        }\n    });\n}\n\npub(crate) struct State {\n    // Opt-in document owner from the previous pass; multiple owners are ambiguous.\n    vc_canvases: Vec<Id>,\n    vc_touch: VcLegacyTouch,\n"
  ],
  [
    "source/craft-libs/crates/ui-contract/src/runtime/wheel.rs",
    "            this: Vec::new(),",
    "            vc_canvases: Vec::new(),\n            vc_touch: VcLegacyTouch::default(),\n            this: Vec::new(),"
  ],
  [
    "source/craft-libs/crates/ui-contract/src/runtime/wheel.rs",
    "    let wake = PerViewport::<State>::with(ctx, viewport, |state| {\n        state.last = std::mem::take(&mut state.this);",
    "    // Raw events belong only to the first pass of a frame. Read them, never rewrite them.\n    let vc_events = ctx.input(|i| i.raw.events.iter().filter(|event| matches!(event,\n        egui::Event::Touch { .. } | egui::Event::Zoom(_) |\n        egui::Event::MouseWheel { .. } | egui::Event::PointerButton { .. } |\n        egui::Event::Rotate(_) | egui::Event::WindowFocused(false)\n    )).cloned().collect::<Vec<_>>());\n    let vc_pointer_down = ctx.input(|i| i.pointer.any_down());\n    let vc_other_input = vc_events.iter().any(|event| matches!(event,\n        egui::Event::Touch { .. } | egui::Event::MouseWheel { .. } |\n        egui::Event::PointerButton { .. } | egui::Event::Rotate(_) |\n        egui::Event::WindowFocused(false)));\n    let vc_overlay = egui::Popup::is_any_open(ctx)\n        || crate::runtime::overlay::any_open(ctx, crate::runtime::overlay::OpenFilter::Modal)\n        || crate::runtime::overlay::top(ctx).and_then(|id| crate::runtime::overlay::entry(ctx, id))\n            .is_some_and(|entry| entry.rank == crate::runtime::overlay::Rank::Popup)\n        || crate::runtime::overlay::modal_elsewhere(ctx, viewport);\n    let vc_field = focus::record(ctx, viewport).host_text || ctx.text_edit_focused();\n    let wake = PerViewport::<State>::with(ctx, viewport, |state| {\n        let vc_canvases = std::mem::take(&mut state.vc_canvases);\n        state.last = std::mem::take(&mut state.this);"
  ],
  [
    "source/craft-libs/crates/ui-contract/src/runtime/wheel.rs",
    "        // One share per owner per pass: when the new input lands on the owner whose gesture this pass ended,",
    "        // VectorCraft opt-in fallback. The normal wheel split above remains authoritative.\n        // Route an internal share directly to the registered canvas: no fake pointer,\n        // no raw Touch/MouseWheel insertion, and no rerouting of ordinary wheel input.\n        let vc_target = if vc_canvases.len() == 1 && !vc_overlay && !vc_field && !blocked && modal_family.is_none() {\n            state.last.iter().find(|taker| taker.owner == vc_canvases[0] && taker.zoom && !taker.gated)\n                .map(|taker| (taker.owner, taker.rect))\n        } else {\n            None\n        };\n        let vc_native = frame.as_ref().is_some_and(|f| f.multi_touch.is_some());\n        let vc_competing = wheel_in.is_some() || pinched || zoom_lines != Vec2::ZERO || zoom_fine\n            || frame.as_ref().is_some_and(|f| f.rotation != 0.0);\n        let vc_fallback = state.vc_touch.step(vc_target, &vc_events, vc_native, vc_competing);\n        if let (Some((owner, _)), Some(frame)) = (vc_target, &frame) {\n            // Never replace a share already delivered by the normal router.\n            let unused = state.shares.is_empty();\n            if unused {\n                if let Some((at, delta)) = vc_fallback {\n                    state.shares.push((owner, Wheel::new(Vec2::ZERO, frame.mods, WheelUnit::Point, WheelPhase::Move)\n                        .touch_pan(delta).at(at)));\n                } else if hover.is_none() && !vc_native && state.vc_touch.down.is_empty()\n                    && wheel_in.is_none() && zoom_lines == Vec2::ZERO && !zoom_fine\n                    && !vc_pointer_down && !vc_other_input && pinched\n                    && frame.zoom.is_finite() && frame.zoom > 0.0 && frame.zoom != 1.0\n                {\n                    // No anchor on purpose: Canvas::read_wheel uses its own center.\n                    state.shares.push((owner, Wheel::new(Vec2::ZERO, frame.mods, WheelUnit::Point, WheelPhase::Move)\n                        .source(WheelSource::Trackpad).zoom(frame.zoom)));\n                }\n            }\n        }\n        // One share per owner per pass: when the new input lands on the owner whose gesture this pass ended,"
  ],
  [
    "source/craft-libs/crates/ui-canvas/src/canvas/mod.rs",
    "    navigation: NavigationOptions,\n",
    "    navigation: NavigationOptions,\n    vc_android_input: bool,\n"
  ],
  [
    "source/craft-libs/crates/ui-canvas/src/canvas/mod.rs",
    "            navigation: NavigationOptions::default(),",
    "            navigation: NavigationOptions::default(),\n            vc_android_input: false,"
  ],
  [
    "source/craft-libs/crates/ui-canvas/src/canvas/mod.rs",
    "    /// Eases from `from`, the view the app drew last, to the view given this pass,",
    "    /// Opt in the active Android document canvas to the host's explicit input fallback.\n    #[doc(hidden)]\n    #[must_use]\n    pub fn vc_android_input(mut self, enabled: bool) -> Self {\n        self.vc_android_input = enabled;\n        self\n    }\n\n    /// Eases from `from`, the view the app drew last, to the view given this pass,"
  ],
  [
    "source/craft-libs/crates/ui-canvas/src/canvas/mod.rs",
    "        let wheel = cx.take_wheel();",
    "        if self.vc_android_input && !measure::active(&cx.response.ctx) {\n            crate::runtime::wheel::vc_register_android_canvas(&cx.response.ctx, cx.core.id);\n        }\n        let wheel = cx.take_wheel();"
  ],
  [
    "source/vectorcraft/crates/ui-egui/src/canvas.rs",
    "    if let Some(pasteboard) = pasteboard {",
    "    #[cfg(target_os = \"android\")]\n    {\n        canvas = canvas.vc_android_input(kind == BodyKind::Live\n            && !presenting && !app.any_dialog_open() && !app.ui.palette_open);\n    }\n    if let Some(pasteboard) = pasteboard {"
  ],
  [
    "source/craft-libs/crates/ui-contract/tests/it/runtime/wheel.rs",
    "//! The wheel service: the begin hook splits the pass's wheel input among last pass's takers.",
    "//! The wheel service: the begin hook splits the pass's wheel input among last pass's takers.\n\n#[trial]\nfn vc_android_first_pinch_has_no_pointer_and_reaches_only_the_opted_in_canvas() {\n    let canvas = Id::unique(\"vc_android_first_pinch\");\n    let other = Id::unique(\"vc_android_other\");\n    let seen = Rc::new(RefCell::new(Vec::<(Id, Wheel)>::new()));\n    let shares = Rc::clone(&seen);\n    let mut fixture = Fixture::new(move |ui| {\n        let ctx = ui.ctx();\n        let rect = Rect::from_min_size(Pos2::ZERO, Vec2::splat(400.0));\n        register(ctx, WheelTaker::new(canvas, rect).vertical(true).zoom(true));\n        register(ctx, WheelTaker::new(other, rect).vertical(true).zoom(true));\n        craft_ui::runtime::wheel::vc_register_android_canvas(ctx, canvas);\n        for id in [canvas, other] {\n            if let Some(wheel) = take_share(ctx, id) {\n                shares.borrow_mut().push((id, wheel));\n            }\n        }\n    });\n    fixture.settle();\n    seen.borrow_mut().clear();\n    fixture.frame(vec![Event::Zoom(1.2)]);\n    let shares = seen.borrow();\n    assert_eq!(shares.len(), 1, \"{shares:?}\");\n    assert_eq!(shares[0].0, canvas);\n    assert!((shares[0].1.zoom - 1.2).abs() < 1e-5);\n    assert_eq!(shares[0].1.at, None);\n    assert_eq!(shares[0].1.scroll, Vec2::ZERO);\n    assert_eq!(shares[0].1.touch_pan, Vec2::ZERO);\n}\n\n#[trial]\nfn vc_android_hoverless_pinch_never_routes_to_two_opted_in_canvases() {\n    let seen = Rc::new(RefCell::new(Vec::<Wheel>::new()));\n    let shares = Rc::clone(&seen);\n    let mut fixture = Fixture::new(move |ui| {\n        let ctx = ui.ctx();\n        let rect = Rect::from_min_size(Pos2::ZERO, Vec2::splat(400.0));\n        for owner in [Id::unique(\"vc_canvas_a\"), Id::unique(\"vc_canvas_b\")] {\n            register(ctx, WheelTaker::new(owner, rect).vertical(true).zoom(true));\n            craft_ui::runtime::wheel::vc_register_android_canvas(ctx, owner);\n            shares.borrow_mut().extend(take_share(ctx, owner));\n        }\n    });\n    fixture.settle();\n    seen.borrow_mut().clear();\n    fixture.frame(vec![Event::Zoom(1.2)]);\n    assert!(seen.borrow().is_empty());\n}\n"
  ]
]''')


def patch(root: Path) -> None:
    prepared = {}
    for relative, old, new in CHANGES:
        path = root / relative
        source = prepared[path] if path in prepared else path.read_text()
        if source.count(old) != 1:
            raise ValueError(f"v0252 source drift: {relative}: {old[:80]!r}")
        prepared[path] = source.replace(old, new, 1)
    for path, source in prepared.items():
        path.write_text(source)
    print("PASS: VectorCraft opt-in canvas wheel fallback staged on pinned sources")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("builder", type=Path)
    patch(parser.parse_args().builder)
