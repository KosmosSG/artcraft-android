// Physical keys only. An IME commit, auto-repeat or orphaned key-up cannot answer.
use egui::{Event, Key, RawInput};

#[derive(Default)]
pub struct DialogKeys {
    session: Option<u64>,
    armed: Option<Key>,
}

impl DialogKeys {
    pub fn route(&mut self, session: Option<u64>, raw: &mut RawInput) -> Option<Key> {
        if self.session != session {
            self.session = session;
            self.armed = None;
        }
        session?;
        let mut answer = None;
        raw.events.retain(|event| match event {
            Event::WindowFocused(false) => {
                self.armed = None;
                answer = None;
                true
            }
            Event::Key { key, pressed, repeat, modifiers, .. } => {
                if *pressed {
                    self.armed = if !*repeat && *modifiers == egui::Modifiers::NONE
                        && matches!(key, Key::D | Key::C | Key::S | Key::Escape)
                    { Some(*key) } else { None };
                } else if self.armed.take() == Some(*key) && *modifiers == egui::Modifiers::NONE && answer.is_none() {
                    answer = Some(*key);
                }
                false
            }
            Event::Ime(_) | Event::Text(_) | Event::Paste(_) | Event::Copy | Event::Cut => false,
            _ => true,
        });
        answer
    }
}

// Palette dismissal is non-destructive and may receive an IME-forwarded
// release without a corresponding egui press. Do not route when closed.
pub fn route_palette_escape(open: bool, raw: &mut RawInput) -> bool {
    if !open { return false; }
    let mut close = false;
    raw.events.retain(|event| {
        if let Event::Key { key: Key::Escape, repeat, modifiers, .. } = event {
            if *modifiers == egui::Modifiers::NONE {
                close |= !*repeat;
                return false;
            }
        }
        true
    });
    close
}

#[cfg(test)]
mod dialog_tests {
    use super::*;
    fn key(key: Key, pressed: bool, repeat: bool, modifiers: egui::Modifiers) -> Event {
        Event::Key { key, pressed, repeat, modifiers, physical_key: Some(key) }
    }
    #[test]
    fn palette_escape_repeated_press_or_ime_release_preserves_other_keys() {
        let plain = egui::Modifiers::NONE;
        for pressed in [true, false, true, false] {
            let text = Event::Text("search".into());
            let mut raw = RawInput { events: vec![text.clone(), key(Key::Escape, pressed, false, plain)], ..Default::default() };
            assert!(route_palette_escape(true, &mut raw));
            assert_eq!(raw.events, vec![text]);
            let esc = key(Key::Escape, pressed, false, plain);
            let mut closed = RawInput { events: vec![esc.clone()], ..Default::default() };
            assert!(!route_palette_escape(false, &mut closed));
            assert_eq!(closed.events, vec![esc]);
        }
        let mut raw = RawInput { events: vec![key(Key::Escape, true, true, plain), key(Key::Escape, true, false, egui::Modifiers::CTRL)], ..Default::default() };
        assert!(!route_palette_escape(true, &mut raw));
        assert_eq!(raw.events.len(), 1);
    }
    #[test]
    fn repeated_openings_require_a_fresh_unmodified_pair_on_the_same_dialog() {
        let mut keys = DialogKeys::default();
        let mut route = |session, events| {
            let mut raw = RawInput { events, ..Default::default() };
            let answer = keys.route(session, &mut raw);
            (answer, raw.events)
        };
        let plain = egui::Modifiers::NONE;
        for (i, choice) in [Key::C, Key::Escape, Key::S, Key::D, Key::C].into_iter().enumerate() {
            let old = Some(i as u64 * 2);
            let new = Some(i as u64 * 2 + 1);
            assert_eq!(route(old, vec![key(Key::D, true, false, plain)]).0, None);
            assert_eq!(route(new, vec![key(Key::D, false, false, plain), key(Key::D, true, true, plain),
                key(Key::D, false, false, plain), Event::Text("d".into()), Event::Copy]), (None, vec![]));
            assert_eq!(route(new, vec![key(Key::D, true, false, egui::Modifiers::CTRL),
                key(Key::D, false, false, plain)]).0, None);
            route(new, vec![key(Key::D, true, false, plain), Event::WindowFocused(false)]);
            assert_eq!(route(new, vec![key(Key::D, false, false, plain)]).0, None);
            assert_eq!(route(new, vec![key(choice, true, false, plain)]).0, None);
            assert_eq!(route(new, vec![key(choice, false, false, plain)]).0, Some(choice));
            let editor = key(Key::W, true, false, egui::Modifiers::CTRL);
            assert_eq!(route(None, vec![editor.clone()]), (None, vec![editor]));
        }
    }
}
