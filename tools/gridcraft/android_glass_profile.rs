//! ArtCraft portable glass profile v1. Original implementation.
//! Numeric controls are inspired by LiquidGboard's public tuning interface;
//! no GPL implementation is incorporated. Renderer mapping is ArtCraft-specific.
pub const DEFAULT: [u8;10] = [30,58,53,15,40,45,70,50,50,100];
pub const THICK_GLASS: [u8;10] = [30,74,53,15,40,45,70,50,50,100];
pub const CRYSTAL: [u8;10] = [42,66,65,12,24,28,76,58,45,100];
pub const SOFT: [u8;10] = [10,45,36,0,75,62,35,50,50,100];
pub fn encode(p: [u8;10]) -> String {
    format!("ARTCRAFT-GLASS/1:{}",p.iter().map(u8::to_string).collect::<Vec<_>>().join(","))
}
pub fn decode(s:&str)->Option<[u8;10]> {
    if s.len()>128 { return None; }
    let fields=s.trim().strip_prefix("ARTCRAFT-GLASS/1:")?;
    let mut p=[0;10]; let mut count=0;
    for v in fields.split(',') {
        if count>=p.len() || v.is_empty() || !v.bytes().all(|b|b.is_ascii_digit()) {return None;}
        let n=v.parse::<u8>().ok()?;
        if n>100 || (count==9 && n!=0 && n!=100) {return None;}
        p[count]=n;count+=1;
    }
    (count==p.len()).then_some(p)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn round_trip() {
        for p in [DEFAULT,THICK_GLASS,CRYSTAL,SOFT,[0;10],[100;10]] {assert_eq!(decode(&encode(p)),Some(p));}
    }
    #[test] fn invalid_profiles_are_rejected() {
        for s in ["","ARTCRAFT-GLASS/2:30,58,53,15,40,45,70,50,50,100",
            "ARTCRAFT-GLASS/1:30,58,53,15,40,45,70,50,50,101",
            "ARTCRAFT-GLASS/1:30,58,53,15,40,45,70,50,50,1",
            "ARTCRAFT-GLASS/1:30,58,53,15,40,45,70,50,50",
            "ARTCRAFT-GLASS/1:30,58,53,15,40,45,70,50,50,100,1",
            "ARTCRAFT-GLASS/1:30,58,53,15,40,45,70,50,50,-1"] {assert_eq!(decode(s),None);}
    }
}
