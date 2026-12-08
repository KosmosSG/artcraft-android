// DesignCraft-only ESC policy. Android may map unhandled ESC to BACK.
pub fn dc_is_editor_escape(code: i32, source: i32, device: i32, scan: i32, flags: i32) -> bool {
    const KEYBOARD: i32 = 0x101;
    const FALLBACK: i32 = 0x400;
    code == 111 || (code == 4 && device > 0 && (source & KEYBOARD) == KEYBOARD
        && (scan == 1 || (flags & FALLBACK) != 0))
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn hardware_escape_and_fallback() {
        assert!(dc_is_editor_escape(111, 0x101, 6, 1, 0));
        assert!(dc_is_editor_escape(4, 0x101, 6, 1, 0));
        assert!(dc_is_editor_escape(4, 0x101, 6, 0, 0x400));
    }
    #[test] fn preserve_system_back_and_other_keys() {
        assert!(!dc_is_editor_escape(4, 0x101, -1, 0, 0x400));
        assert!(!dc_is_editor_escape(4, 0x1002, 6, 1, 0));
        assert!(!dc_is_editor_escape(4, 0x101, 6, 158, 0));
        assert!(!dc_is_editor_escape(29, 0x101, 6, 30, 0));
    }
}
