// PhotoCraft Android panel input. Pure functions also run in host tests.
pub fn keep_burst(age_ms: u128, packet: bool, moved: bool, touch: bool, valid: bool) -> bool {
    valid && age_ms < 180 && (packet || !moved || touch)
}

pub fn smooth(delta: f32, tail: f32) -> (f32, f32) {
    if !delta.is_finite() { return (0.0, 0.0); }
    let carry = if !tail.is_finite() || delta * tail < 0.0 {0.0} else {tail};
    let pending = (delta * 0.82 + carry).clamp(-110.0,110.0);
    let step = if pending.abs()<1.0 {pending} else {(pending*0.56).clamp(-32.0,32.0)};
    (step,pending-step)
}

pub fn choose_delta(native: Option<f32>, java: f32) -> f32 {
    native.filter(|d| d.is_finite()).unwrap_or_else(|| if java.is_finite() {java} else {0.0})
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn momentum_is_short_and_scoped() {
        assert!(keep_burst(90,true,true,false,true));
        assert!(!keep_burst(180,true,false,false,true));
        assert!(!keep_burst(12,false,true,false,true));
        assert!(!keep_burst(20,true,true,true,false));
    }
    #[test] fn reverse_discards_old_tail() {
        let (step,tail)=smooth(500.,0.);
        assert_eq!(step,32.);
        assert!(smooth(-2.,tail).0<0.);
        assert_eq!(smooth(f32::NAN,tail),(0.,0.));
        let mut left=tail;
        for _ in 0..16 {left=smooth(0.,left).1;}
        assert_eq!(left,0.);
    }
    #[test] fn duplicate_streams_do_not_add() {
        assert_eq!(choose_delta(Some(9.),9.),9.);
        assert_eq!(choose_delta(Some(0.),12.),0.);
        assert_eq!(choose_delta(None,7.),7.);
        assert_eq!(choose_delta(None,f32::INFINITY),0.);
    }
}

// Convert Android horizontal scroll distance only for canvas view moves.
pub fn trackpad_canvas_pan(x: f32, y: f32) -> (f32, f32) {
    (-x, y)
}

#[test]
fn canvas_pan_changes_only_horizontal_direction() {
    assert_eq!(trackpad_canvas_pan(8., 0.), (-8., 0.));
    assert_eq!(trackpad_canvas_pan(-3., 4.), (3., 4.));
    assert_eq!(trackpad_canvas_pan(0., -6.), (0., -6.));
    assert_eq!(trackpad_canvas_pan(0., 0.), (0., 0.));
}
