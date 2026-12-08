// Appended to the pinned upstream crates/ui-egui/tests/it/pickers.rs in CI.
// Uses its existing Rig and ScriptedFiles. These are UI/host tests, not Android MotionEvent tests.
fn fresh_open_tile_pos(h: &Rig) -> egui::Pos2 {
    let grid = h.get_by_role_and_label(egui::accesskit::Role::ListBox, "Recommended tools");
    let tile = grid.get_by_role_and_label(egui::accesskit::Role::ListItem, "Open file");
    let rect = tile.rect();
    assert!(rect.is_positive(), "Open file tile must have a hit target");
    rect.center()
}

fn fresh_primary(pos: egui::Pos2, pressed: bool) -> egui::Event {
    egui::Event::PointerButton {
        pos, button: egui::PointerButton::Primary, pressed, modifiers: egui::Modifiers::NONE,
    }
}

fn fresh_assert_one_open(h: &Rig) {
    let requests = h.files.requests();
    assert_eq!(requests.len(), 1, "exactly one request must reach the host");
    assert!(matches!(requests.first().map(|r| r.kind), Some(PickKind::Open | PickKind::OpenMany)));
}

#[test]
fn fresh_pdfcraft_trackpad_hover_press_release() {
    let mut h = harness(&[]);
    h.steps(4);
    let p = fresh_open_tile_pos(&h);
    support::input::one_frame(&mut h.h, [egui::Event::PointerMoved(p)]);
    assert!(h.files.requests().is_empty(), "hover must not open a picker");
    support::input::one_frame(&mut h.h, [fresh_primary(p, true)]);
    assert!(h.files.requests().is_empty(), "press alone must not open a picker");
    support::input::one_frame(&mut h.h, [fresh_primary(p, false)]);
    h.steps(4);
    fresh_assert_one_open(&h);
}

#[test]
fn fresh_pdfcraft_touch_tap_without_prior_hover() {
    let mut h = harness(&[]);
    h.steps(4);
    let p = fresh_open_tile_pos(&h);
    support::input::touch_tap(&mut h.h, p);
    h.steps(4);
    fresh_assert_one_open(&h);
}

#[test]
fn fresh_pdfcraft_batched_primary_click() {
    let mut h = harness(&[]);
    h.steps(4);
    let p = fresh_open_tile_pos(&h);
    support::input::one_frame(&mut h.h, [
        egui::Event::PointerMoved(p), fresh_primary(p, true), fresh_primary(p, false),
    ]);
    h.steps(4);
    fresh_assert_one_open(&h);
}

#[test]
fn fresh_pdfcraft_ctrl_o_dispatch() {
    let mut h = harness(&[]);
    h.steps(4);
    h.key_press_modifiers(egui::Modifiers { ctrl: true, command: true, ..Default::default() }, egui::Key::O);
    h.steps(4);
    fresh_assert_one_open(&h);
}

#[test]
fn fresh_pdfcraft_open_host_cancel_does_not_open_document() {
    let mut h = harness(&[]);
    assert!(h.execute("file.open"));
    fresh_assert_one_open(&h);
    h.answer(Picked::Cancelled);
    h.steps(4);
    assert!(h.state().views.is_empty(), "cancel must not open a document");
}


// Same egui input, with and without the framework runtime. This isolates the
// missing launcher initialization from Android hardware delivery.
#[test]
fn fresh_pdfcraft_runtime_bootstrap_pointer_feed() {
    for installed in [false, true] {
        let ctx = egui::Context::default();
        if installed {
            PdfCraftApp::install_android_runtime(&ctx).unwrap();
        }
        let p = egui::pos2(100.0, 100.0);
        let mut saw_egui_press = false;
        let mut saw_framework_press = false;
        let mut saw_framework_release = false;
        for pressed in [true, false] {
            let mut input = egui::RawInput::default();
            input.events = vec![egui::Event::PointerMoved(p), fresh_primary(p, pressed)];
            let mut output = ctx.run_ui(input, |ui| {
                saw_egui_press |= ui.ctx().input(|i| i.pointer.primary_pressed());
                let frame = craft::ui::runtime::pointer::frame(ui.ctx());
                saw_framework_press |= frame.press.is_some();
                saw_framework_release |= frame.release.is_some();
            });
            // This test observes input only; there is deliberately no painter.
            // Explicitly discard rendering deltas as required by egui 0.37.
            output.textures_delta.clear();
        }
        assert!(saw_egui_press, "egui received primary press regardless of runtime install");
        assert_eq!(saw_framework_press, installed, "framework press depends on bootstrap");
        assert_eq!(saw_framework_release, installed, "framework release depends on bootstrap");
    }
}

#[test]
fn fresh_pdfcraft_batched_native_touch_tap() {
    let mut h = harness(&[]);
    h.steps(4);
    let p = fresh_open_tile_pos(&h);
    let touch = |phase| egui::Event::Touch {
        device_id: egui::TouchDeviceId(1), id: egui::TouchId(1), phase, pos: p, force: None,
    };
    // Published adapter defers DOWN until UP identifies the tap.
    support::input::one_frame(&mut h.h, [
        touch(egui::TouchPhase::Start), egui::Event::PointerMoved(p), fresh_primary(p, true),
        touch(egui::TouchPhase::End), fresh_primary(p, false), egui::Event::PointerGone,
    ]);
    h.steps(4);
    fresh_assert_one_open(&h);
}

#[test]
fn fresh_pdfcraft_wheel_catalogue_resolves_all_slots() {
    let mut h = harness(&[1]);
    h.steps(4);
    for name in ["mouse_pointer_2", "hand", "pencil", "highlighter", "type", "eraser", "undo", "redo", "eraser", "message-square-plus", "square", "zoom_in"] {
        assert!(craft::ui::primitives::has_icon(&craft::behavior::IconId::new(name)), "missing wheel icon: {name}");
    }
}

#[test]
fn fresh_pdfcraft_wheel_gate_allows_nontext_focus_and_blocks_modal() {
    let mut h = harness(&[1]);
    h.steps(4);
    let ctx = h.ctx.clone();
    assert!(h.state().active_ids().is_some());
    assert!(!h.state().android_wheel_input_blocked(&ctx), "active document should allow the wheel");
    let focus = egui::Id::new("pdfcraft-fresh-nontext-focus");
    ctx.memory_mut(|m| m.request_focus(focus));
    assert!(ctx.egui_wants_keyboard_input(), "ordinary focus reproduced the old false-positive gate");
    assert!(!ctx.text_edit_focused());
    assert!(!h.state().android_wheel_input_blocked(&ctx), "ordinary widget focus must not block the pen");
    ctx.memory_mut(|m| m.surrender_focus(focus));
    assert!(h.execute("app.preferences"));
    h.steps(2);
    assert!(h.state().android_wheel_input_blocked(&ctx), "preferences modal must still block the pen");
    let mut home = harness(&[]);
    home.steps(2);
    assert!(home.state().android_wheel_input_blocked(&home.ctx), "no document must block the wheel");
}

#[test]
fn fresh_pdfcraft_reopened_dirty_dialog_rejects_previous_answer() {
    let mut h = harness(&[2]);
    rotate_first_page(h.state_mut());
    let ctx = h.ctx.clone();
    let mut previous = None;
    for key in [egui::Key::C, egui::Key::Escape, egui::Key::S, egui::Key::D] {
        h.state_mut().request_close_tab(&ctx, 0);
        h.steps(2);
        let serial = h.state().android_dcs_session().expect("top unsaved dialog");
        if let Some(stale) = previous {
            assert_ne!(serial, stale);
            h.state_mut().android_answer_dcs(&ctx, stale, egui::Key::D);
            assert_eq!(h.state().android_dcs_session(), Some(serial));
        }
        h.state_mut().android_answer_dcs(&ctx, serial, key);
        h.steps(3);
        assert_eq!(h.state().android_dcs_session(), None);
        if key == egui::Key::S { assert_eq!(h.files.open(), 1); h.answer(Picked::Cancelled); }
        if key != egui::Key::D { assert!(dirty(h.state(), 0)); }
        previous = Some(serial);
    }
    assert!(h.state().views.is_empty());
}


#[test]
fn fresh_pdfcraft_android_settings_survive_full_recreation() {
    use craft::theme::ModeChoice;
    let dir = tempfile::tempdir().unwrap();
    for choice in [ModeChoice::Dark, ModeChoice::Light, ModeChoice::System, ModeChoice::Dark] {
        {
            let mut h = harness(&[]);
            h.state_mut().android_attach_settings(dir.path());
            h.state_mut().set_theme_preference(choice);
            h.state_mut().android_flush_settings();
        }
        let mut reopened = harness(&[]);
        reopened.state_mut().android_attach_settings(dir.path());
        assert_eq!(reopened.state().settings_snapshot().layout.theme, Some(choice));
    }
}
