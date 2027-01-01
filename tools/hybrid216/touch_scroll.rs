//! Convert a drag over Home or a popup into one scroll stream. Android can
//! report a primary pointer alone, or both a touch and its emulated pointer.
use egui::{Event, Modifiers, PointerButton, Pos2, RawInput, TouchPhase};

#[derive(Clone, Copy, Default)]
pub struct ScrollContact {
    active: Option<Drag>,
}

#[derive(Clone, Copy)]
struct Drag {
    finger: Option<(egui::TouchDeviceId, egui::TouchId)>,
    start: Pos2,
    last: Pos2,
    moved: bool,
}

impl ScrollContact {
    pub fn route(&mut self, raw: &mut RawInput, accepts: impl Fn(Pos2) -> bool) {
        use TouchPhase::{Cancel, End, Move, Start};
        if raw
            .events
            .iter()
            .any(|e| matches!(e, Event::WindowFocused(false)))
        {
            self.active = None;
            return;
        }
        let touch = self.active.map_or_else(
            || raw.events.iter().any(|e| matches!(e, Event::Touch { .. })),
            |drag| drag.finger.is_some(),
        );
        let mut owned = self.active.is_some();
        let mut out = Vec::new();
        for event in &raw.events {
            let (finger, phase, pos) = match *event {
                Event::Touch {
                    device_id,
                    id,
                    phase,
                    pos,
                    ..
                } if touch => (Some((device_id, id)), phase, pos),
                Event::PointerButton {
                    button: PointerButton::Primary,
                    pressed,
                    pos,
                    ..
                } if !touch => (None, if pressed { Start } else { End }, pos),
                Event::PointerMoved(pos) if !touch => (None, Move, pos),
                Event::PointerGone if !touch => {
                    self.active = None;
                    continue;
                }
                // Native two-finger recognition cancels the primary contact.
                // Preserve the new midpoint and wheel even in the same frame.
                Event::MouseWheel { .. } | Event::Zoom(_) if owned => {
                    self.active = None;
                    continue;
                }
                _ => continue,
            };
            if phase == Start {
                if self.active.is_none() && accepts(pos) {
                    self.active = Some(Drag {
                        finger,
                        start: pos,
                        last: pos,
                        moved: false,
                    });
                    owned = true;
                } else {
                    self.active = None;
                }
                continue;
            }
            let Some(drag) = self.active.as_mut().filter(|d| d.finger == finger) else {
                continue;
            };
            if phase == Cancel {
                self.active = None;
                continue;
            }
            drag.moved |= pos.distance(drag.start) >= 6.0;
            if drag.moved {
                let dy = pos.y - drag.last.y;
                if dy.is_finite() && dy != 0.0 {
                    out.push(Event::PointerMoved(drag.start));
                    out.push(Event::MouseWheel {
                        unit: egui::MouseWheelUnit::Point,
                        delta: egui::vec2(0., dy),
                        phase: Move,
                        source: egui::MouseWheelSource::Trackpad,
                        modifiers: Modifiers::NONE,
                    });
                }
                drag.last = pos;
            } else if phase == End {
                out.push(Event::PointerMoved(pos));
                for pressed in [true, false] {
                    out.push(Event::PointerButton {
                        pos,
                        button: PointerButton::Primary,
                        pressed,
                        modifiers: Modifiers::NONE,
                    });
                }
            }
            if phase == End {
                self.active = None;
            }
        }
        if owned {
            let native = raw
                .events
                .iter()
                .any(|e| matches!(e, Event::MouseWheel { .. } | Event::Zoom(_)));
            raw.events.retain(|e| match e {
                Event::Touch { .. }
                | Event::PointerButton {
                    button: PointerButton::Primary,
                    ..
                }
                | Event::PointerGone => false,
                Event::PointerMoved(_) => native,
                _ => true,
            });
            if !native {
                raw.events.extend(out);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use egui::{pos2, TouchPhase::*};
    fn finger(phase: TouchPhase, y: f32) -> Event {
        Event::Touch {
            device_id: egui::TouchDeviceId(1),
            id: egui::TouchId(2),
            phase,
            pos: pos2(70., y),
            force: None,
        }
    }
    fn button(pressed: bool) -> Event {
        Event::PointerButton {
            pos: pos2(70., 100.),
            button: PointerButton::Primary,
            pressed,
            modifiers: Modifiers::NONE,
        }
    }
    #[test]
    fn touch_and_emulated_pointer_scroll_only_once() {
        let mut state = ScrollContact::default();
        let mut raw = RawInput::default();
        raw.events.extend([finger(Start, 100.), button(true)]);
        state.route(&mut raw, |_| true);
        assert!(raw.events.is_empty());
        raw.events
            .extend([finger(Move, 75.), Event::PointerMoved(pos2(70., 75.))]);
        state.route(&mut raw, |_| false);
        assert!(
            matches!(raw.events.as_slice(), [Event::PointerMoved(_),Event::MouseWheel{delta,..}] if delta.y == -25.)
        );
        raw.events = vec![finger(End, 75.), button(false)];
        state.route(&mut raw, |_| false);
        assert!(raw.events.is_empty());
    }
    #[test]
    fn pointer_fallback_taps_cancel_and_canvas() {
        let mut state = ScrollContact::default();
        let mut raw = RawInput::default();
        raw.events
            .extend([button(true), Event::PointerMoved(pos2(70., 130.))]);
        state.route(&mut raw, |_| false);
        assert!(matches!(raw.events[0], Event::PointerButton { .. }));
        state.route(&mut raw, |_| true);
        assert!(matches!(raw.events[1],Event::MouseWheel{delta,..} if delta.y == 30.));
        raw.events = vec![Event::PointerGone];
        state.route(&mut raw, |_| true);
        raw.events = vec![finger(Start, 100.), finger(End, 101.)];
        state.route(&mut raw, |_| true);
        assert!(matches!(
            raw.events.as_slice(),
            [
                Event::PointerMoved(_),
                Event::PointerButton { pressed: true, .. },
                Event::PointerButton { pressed: false, .. }
            ]
        ));
        raw.events = vec![
            finger(Start, 100.),
            finger(Cancel, 100.),
            Event::PointerMoved(pos2(70., 90.)),
            Event::Zoom(1.2),
        ];
        state.route(&mut raw, |_| true);
        assert!(matches!(
            raw.events.as_slice(),
            [Event::PointerMoved(_), Event::Zoom(_)]
        ));
    }
}
