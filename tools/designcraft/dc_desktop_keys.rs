// Android KeyEvent codes and normalized meta-state masks. Keep clipboard,
// tool letters, ESC and ordinary Ctrl+Z on their existing validated paths.
pub fn desktop_chord(code: i32, meta: i32) -> Option<i32> {
    let ctrl = meta & 0x7000 != 0;
    let shift = meta & 0xc1 != 0;
    let alt = meta & 0x32 != 0;
    if !ctrl || meta & 0x70000 != 0 { return None; }
    let supported = match code {
        47 => !(shift && alt),
        54 => shift && !alt,
        42 | 43 | 33 | 34 | 44 => !shift && !alt,
        _ => false,
    };
    supported.then_some(code | if shift { 256 } else { 0 } | if alt { 512 } else { 0 })
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn file_chords() {
        assert_eq!(desktop_chord(47, 0x1000), Some(47));
        assert_eq!(desktop_chord(47, 0x1001), Some(303));
        assert_eq!(desktop_chord(47, 0x1002), Some(559));
        for k in [42, 43, 33, 34, 44] { assert_eq!(desktop_chord(k, 0x1000), Some(k)); }
        assert_eq!(desktop_chord(54, 0x1001), Some(310));
    }
    #[test] fn leave_other_input_untouched() {
        for k in [31, 50, 52, 111, 4, 51, 54] {
            assert_eq!(desktop_chord(k, 0x1000), None);
        }
        assert_eq!(desktop_chord(47, 0), None);
        assert_eq!(desktop_chord(47, 0x1003), None);
        assert_eq!(desktop_chord(47, 0x11000), None);
    }
}
