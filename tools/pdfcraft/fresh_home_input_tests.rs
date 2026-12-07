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
