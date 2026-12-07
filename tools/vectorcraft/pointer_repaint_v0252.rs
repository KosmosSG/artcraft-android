//! Pointer repaint helpers ported from storytold/egui 8358d9ab9e0313462ffdb5bdc6980014c65d2a10.
//! Preserve real mouse button state independently of simulated touchscreen input.
use egui::ViewportId;

pub(super) fn pointer_move_needs_repaint(
    ctx: &egui::Context,
    viewport_id: ViewportId,
    bypass_gate: bool,
    from: Option<egui::Pos2>,
    to: egui::Pos2,
) -> bool {
    bypass_gate || ctx.pointer_move_needs_pass(viewport_id, from, to)
}

/// The mouse buttons held down: one bit per named button, and a count of the `Other` buttons.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(super) struct HeldMouseButtons {
    named: u8,
    other: u16,
}

impl HeldMouseButtons {
    pub(super) fn set(&mut self, button: winit::event::MouseButton, pressed: bool) {
        use winit::event::MouseButton;
        let bit = match button {
            MouseButton::Left => 1,
            MouseButton::Right => 1 << 1,
            MouseButton::Middle => 1 << 2,
            MouseButton::Back => 1 << 3,
            MouseButton::Forward => 1 << 4,
            MouseButton::Other(_) => {
                self.other = if pressed {
                    self.other.saturating_add(1)
                } else {
                    self.other.saturating_sub(1)
                };
                return;
            }
        };
        if pressed {
            self.named |= bit;
        } else {
            self.named &= !bit;
        }
    }

    pub(super) fn any(self) -> bool {
        self.named != 0 || self.other != 0
    }

    pub(super) fn clear(&mut self) {
        *self = Self::default();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use winit::event::MouseButton;

    #[test]
    fn releasing_one_button_keeps_other_drag_active() {
        let mut held = HeldMouseButtons::default();
        held.set(MouseButton::Left, true);
        held.set(MouseButton::Right, true);
        held.set(MouseButton::Left, false);
        assert!(held.any());
        held.set(MouseButton::Right, false);
        assert!(!held.any());
    }

    #[test]
    fn focus_loss_clears_all_buttons_and_unmatched_release_is_safe() {
        let mut held = HeldMouseButtons::default();
        held.set(MouseButton::Other(7), false);
        assert!(!held.any());
        held.set(MouseButton::Back, true);
        held.set(MouseButton::Other(7), true);
        held.set(MouseButton::Other(8), true);
        held.set(MouseButton::Other(7), false);
        assert!(held.any());
        held.clear();
        assert!(!held.any());
    }

    #[test]
    fn repaint_gate_respects_default_and_bypasses_for_drag() {
        let ctx = egui::Context::default();
        let viewport = ViewportId::ROOT;
        let at = egui::pos2(10.0, 20.0);
        assert!(pointer_move_needs_repaint(&ctx, viewport, false, Some(at), at));
        ctx.set_pointer_move_gate(Some(std::sync::Arc::new(|_, _, _, _| false)));
        assert!(!pointer_move_needs_repaint(&ctx, viewport, false, Some(at), at));
        assert!(pointer_move_needs_repaint(&ctx, viewport, true, Some(at), at));
        ctx.set_pointer_move_gate(None);
        assert!(pointer_move_needs_repaint(&ctx, viewport, false, Some(at), at));
    }
}
