// This module runs before IME pre-dispatch on the NativeActivity queue.
#[cfg(feature = "native-activity")]
mod vc_button {
    use std::{sync::Mutex,time::{Instant,Duration}};
    #[derive(Default)]
    struct Buttons {
        on: bool, ids: Vec<i32>, pairing: Option<Instant>, candidates: Vec<i32>,
        paired: Option<i32>, hover: Option<(i32,Instant)>, queue: Vec<u8>,
        held: Option<(i32,i32,Instant)>, last: [Option<Instant>;2],
    }
    static BUTTONS: std::sync::LazyLock<Mutex<Buttons>> =
        std::sync::LazyLock::new(|| Mutex::new(Buttons::default()));
    pub fn vc_stylus_configure(on:bool, ids:&[i32]) {
        if let Ok(mut b)=BUTTONS.lock() {
            if !on { *b=Buttons::default(); return; }
            b.on=true;
            b.ids=ids.iter().copied().filter(|id| *id>0).take(32).collect();
        }
    }
    pub fn vc_button_pair(ids:&[i32]) {
        if let Ok(mut b)=BUTTONS.lock() {
            if !b.on {return;}
            b.paired=None;
            b.pairing=Some(Instant::now());
            b.candidates=ids.to_vec();
            b.last=[None,None];
            b.held=None;
        }
    }
    pub fn vc_hover_device(id:i32) {
        if id>0 { if let Ok(mut b)=BUTTONS.lock() {b.hover=Some((id,Instant::now()));} }
    }
    pub fn vc_stylus_native_capture(id:i32, code:i32, action:i32, repeat:i32, source:i32)->bool {
        if !matches!(code,19|20|308|309) || !matches!(action,0|1) {return false;}
        let Ok(mut b)=BUTTONS.lock() else {return false};
        if !b.on || id<=0 {return false;}
        let now=Instant::now();
        let hovering=b.hover.filter(|(_,at)| now.duration_since(*at)<Duration::from_secs(3));
        let verified=matches!(code,308|309) || source & 0xc000 != 0 || b.ids.contains(&id)
            || hovering.is_some_and(|(device,_)| device==id);
        let pairing=b.pairing.is_some_and(|t| now.duration_since(t)<Duration::from_secs(15));
        if pairing && repeat==0 && (verified || (code==20 && hovering.is_some() && b.candidates.contains(&id))) {
            b.paired=Some(id);
            b.pairing=None;
            b.queue.push(100); // UI confirmation only
        }
        if !verified && b.paired!=Some(id) {return false;}
        if repeat!=0 {return true;}
        let paired_edge=b.held.is_some_and(|(d,k,at)| d==id && k==code && now.duration_since(at)<Duration::from_secs(4));
        if action==1 {
            b.held=None;
            if paired_edge {return true;}
        } else {b.held=Some((id,code,now));}
        let index=(code==19) as usize;
        if b.queue.len()<16 && b.last[index].is_none_or(|t| now.duration_since(t)>=Duration::from_millis(650)) {
            b.queue.push(if code==19 {19} else {20});
            b.last[index]=Some(now);
        }
        true
    }
    pub fn vc_stylus_native_take()->Vec<u8> {
        BUTTONS.lock().map(|mut b| std::mem::take(&mut b.queue)).unwrap_or_default()
    }
    #[test]
    fn routes() {
        vc_stylus_configure(true,&[11]);
        assert!(!vc_stylus_native_capture(7,20,0,0,0x101));
        vc_hover_device(11);
        assert!(vc_stylus_native_capture(11,20,0,0,0x101));
        assert!(vc_stylus_native_capture(11,20,1,0,0x101));
        assert!(vc_stylus_native_capture(11,20,0,1,0x101));
        assert_eq!(vc_stylus_native_take(),[20]);
        vc_stylus_configure(false,&[]);
        vc_stylus_configure(true,&[]);
        assert!(vc_stylus_native_capture(12,20,1,0,0x8002));
        assert_eq!(vc_stylus_native_take(),[20]);
        vc_hover_device(22);
        assert!(vc_stylus_native_capture(22,19,1,0,0x101));
        assert_eq!(vc_stylus_native_take(),[19]);
        vc_button_pair(&[33]);
        assert!(!vc_stylus_native_capture(7,20,1,0,0x101));
        assert!(vc_stylus_native_capture(33,20,1,0,0x101));
        assert_eq!(vc_stylus_native_take(),[100,20]);
        vc_stylus_configure(false,&[]);
        assert!(!vc_stylus_native_capture(33,20,1,0,0x101));
        assert!(!vc_stylus_native_capture(11,308,0,0,0x4002));
    }
}
#[cfg(feature = "native-activity")]
pub use vc_button::*;
