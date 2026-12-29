from pathlib import Path
from PIL import Image
import shutil
src=Path("builder/source/deckcraft/crates/ui-egui/src")
here=Path(__file__).parent
def edit(name,old,new):
    p=src/(name+".rs")
    s=p.read_text()
    assert s.count(old)==1,(p,old,s.count(old))
    p.write_text(s.replace(old,new))
def append(name,extra):
    with (src/(name+".rs")).open("a") as out: out.write("\n"+extra+"\n")
Image.open("baseline/tools/approved-branding/assets/DeckCraft.png").convert("RGBA").resize((64,64),Image.Resampling.LANCZOS).save("/tmp/dk.png")
(src/"ribbon/dk.rgba").write_bytes(Image.open("/tmp/dk.png").tobytes())
edit("ribbon/title_bar","|ui, _| super::qat::bar(app, ui),","|ui, _| {android_menu(app,ui);super::qat::bar(app,ui);},")
append("ribbon/title_bar",(here/"android_menu.rs").read_text())
edit("app/commands",'"app.saveAsDialog" => self.save_as_dialog("deckcraft"),','"app.saveAsDialog" => self.open_backstage(backstage::Page::SaveAs),')
edit("backstage","pub file_type: &'static str,","pub file_type: &'static str,\n    pub android_save_name: Option<String>,")
edit("backstage",'file_type: "pptx",','file_type: "pptx",\n            android_save_name: None,')
edit("backstage","self.page = page;","if self.page!=page {self.android_save_name=None;} self.page=page;")
edit("app","self.keyboard(&ctx);",'''if !self.backstage.as_ref().is_some_and(|bs|bs.page==backstage::Page::SaveAs) {
            self.keyboard(&ctx);
        }''')
edit("app","let editor = !show_page && self.backstage.is_none() && self.session.active().is_some();",'''let saving = self.session.active().is_some() && self.backstage.as_ref().is_some_and(|bs|bs.page==backstage::Page::SaveAs);
        let editor = !show_page && (saving || self.backstage.is_none()) && self.session.active().is_some();''')
edit("app","show_page || self.backstage.is_some(),","show_page || (!saving && self.backstage.is_some()),")
edit("app","self.issue_captures(ui);","if !show_page {crate::android_save_as::show(self,&ctx);}\n        self.issue_captures(ui);")
edit("app/files","fn export_copies(&mut self, fmt: &str, extra: Value, instance: Option<Arc<()>>) -> SaveOutcome {",'''fn export_copies(&mut self, fmt: &str, extra: Value, instance: Option<Arc<()>>) -> SaveOutcome {
        self.export_named(fmt,extra,instance,None)
    }
    pub(crate) fn export_named(&mut self, fmt:&str, extra:Value, instance:Option<Arc<()>>, stem:Option<String>) -> SaveOutcome {''')
edit("app/files","let suggested = self.suggested_name(ext);\n        let files = match format {",'''let suggested = stem.as_ref().map(|n|format!("{n}.{ext}")).unwrap_or_else(||self.suggested_name(ext));
        let title=stem.unwrap_or(title);
        let files = match format {''')
append("lib","mod android_save_as;")
shutil.copyfile(here/"android_save_as.rs",src/"android_save_as.rs")

append("lib","pub mod android_wheel;")
shutil.copyfile(here/"android_wheel.rs",src/"android_wheel.rs")
edit("app","self.sync_backstage();\n        if !self.backstage",'''egui::glass::ensure(&ctx);
        let theme=if self.ui.brightness==crate::state::Brightness::Dark {"dark"}else{"light"};
        ctx.data_mut(|d|d.insert_temp(egui::Id::new("wc_menu_interface_theme"),theme.to_owned()));
        self.sync_backstage();
        if !crate::android_wheel::open(&ctx) && !self.backstage''')
edit("app","self.issue_captures(ui);","crate::android_wheel::show(self,&ctx); self.issue_captures(ui);")

def patch(path,a,b):
    p=Path("builder")/path
    data=p.read_text()
    assert data.count(a)==1,(path,a)
    p.write_text(data.replace(a,b))
java='templates/android/SafActivity.java'
patch(java,'public final class __CLASS__ extends NativeActivity {','''public final class __CLASS__ extends NativeActivity {
    private volatile boolean dkEnabled=true;
    private final java.util.concurrent.atomic.AtomicInteger dkPending=new java.util.concurrent.atomic.AtomicInteger();
    private int dkDevice=-1;
    private long dkRefresh;
    private boolean dkNamedPen(android.view.InputDevice d) {
        if(d==null || d.getName()==null)return false;
        String name=d.getName().toLowerCase(java.util.Locale.ROOT);
        return name.contains("magic-pencil") || name.contains("pencil") ||
            name.contains("stylus") || name.contains("honor pen");
    }
    private android.graphics.drawable.BitmapDrawable dkHoverRing;
    private boolean dkRingShown;
    private long dkJavaMotion;
    private void dkCursor(int x,int y) {
        android.view.View root=getWindow().getDecorView();
        if(x<0 || y<0 || !hasWindowFocus()){
            if(dkRingShown)root.getOverlay().remove(dkHoverRing);
            dkRingShown=false;
            return;
        }
        float dp=getResources().getDisplayMetrics().density;
        int half=Math.max(7,Math.round(8*dp));
        if(dkHoverRing==null){
            android.graphics.Bitmap b=android.graphics.Bitmap.createBitmap(2*half,2*half,android.graphics.Bitmap.Config.ARGB_8888);
            android.graphics.Canvas c=new android.graphics.Canvas(b);
            android.graphics.Paint p=new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            p.setStyle(android.graphics.Paint.Style.STROKE);
            p.setStrokeWidth(2.6f*dp);p.setColor(0xd9111111);c.drawCircle(half,half,5*dp,p);
            p.setStrokeWidth(1.25f*dp);p.setColor(0xffffffff);c.drawCircle(half,half,5*dp,p);
            p.setStyle(android.graphics.Paint.Style.FILL);
            c.drawCircle(half,half,1.6f*dp,p);
            p.setColor(0xff161616);c.drawCircle(half,half,dp,p);
            dkHoverRing=new android.graphics.drawable.BitmapDrawable(getResources(),b);
        }
        dkHoverRing.setBounds(x-half,y-half,x+half,y+half);
        if(!dkRingShown){root.getOverlay().add(dkHoverRing);dkRingShown=true;}
    }
    public long dkWheelTakeSignal(boolean enabled,long hover){
        if(hover!=0)runOnUiThread(()->{
            if(hover>0 && android.os.SystemClock.uptimeMillis()-dkJavaMotion<90)return;
            if(hover<0)dkCursor(-1,-1);
            else dkCursor((int)(hover>>32)-1,(int)hover-1);
        });
        dkEnabled=enabled;
        long now=android.os.SystemClock.uptimeMillis();
        if(enabled && now>=dkRefresh){
            dkRefresh=now+1000;
            dkDevice=-1;
            for(int id:android.view.InputDevice.getDeviceIds()){
                android.view.InputDevice d=android.view.InputDevice.getDevice(id);
                if(dkNamedPen(d) && d.supportsSource(android.view.InputDevice.SOURCE_DPAD)){dkDevice=id;break;}
                if(dkNamedPen(d))dkDevice=id;
            }
        }
        return ((long)dkDevice<<32) | dkPending.getAndSet(0);
    }
    private long dkLastSingle=-1000,dkLastDouble=-1000;
    private boolean dkPencilKey(KeyEvent event) {
        final int code=event.getKeyCode();
        if(code!=KeyEvent.KEYCODE_DPAD_DOWN && code!=KeyEvent.KEYCODE_DPAD_UP)return false;
        android.view.InputDevice device=event.getDevice();
        if(!dkEnabled || (!dkNamedPen(device) && !event.isFromSource(android.view.InputDevice.SOURCE_STYLUS)))return false;
        if(event.getAction()==KeyEvent.ACTION_UP && !event.isCanceled()){
            boolean erase=code==KeyEvent.KEYCODE_DPAD_UP;
            long now=android.os.SystemClock.uptimeMillis();
            if(now-(erase?dkLastDouble:dkLastSingle)>=650){
                if(erase)dkLastDouble=now;else dkLastSingle=now;
                dkSignal(erase);
            }
        }
        return true;
    }
    private float dkX=.5f,dkY=.5f;
    private boolean dkHeld;
    private long dkLast=-1000;
    private void dkOpen(){dkSignal(false);}
    private void dkSignal(boolean erase) {
        long now=android.os.SystemClock.uptimeMillis();
        if(!erase && now-dkLast<260) return;
        dkLast=now;
        int x=Math.max(0,Math.min(16383,Math.round(dkX*16383)));
        int y=Math.max(0,Math.min(16383,Math.round(dkY*16383)));
        if(dkEnabled)dkPending.set(((erase?2:1)<<28)|(x<<14)|y);
    }
    private android.view.View dkHoverSurface;
    private boolean dkHoverObserverInstalled=false;
    private android.view.View dkFindSurface(android.view.View view) {
        if (view==null) return null;
        if (view instanceof android.view.SurfaceView) return view;
        if (view instanceof android.view.ViewGroup) {
            android.view.ViewGroup group=(android.view.ViewGroup)view;
            for(int n=0;n<group.getChildCount();n++) {
                android.view.View found=dkFindSurface(group.getChildAt(n));
                if(found!=null) return found;
            }
        }
        return null;
    }
    private void dkInstallNativeHover() {
        if(getWindow()==null) return;
        android.view.View decor=getWindow().getDecorView();
        if(decor==null) return;
        android.view.View nativeView=dkFindSurface(decor);
        if(nativeView==null || nativeView==dkHoverSurface) return;
        nativeView.setOnHoverListener((view,event)->{
            dkPen(event);
            return false;
        });
        dkHoverSurface=nativeView;
    }
    private void dkSetupNativeHover() {
        if(getWindow()==null) return;
        android.view.View decor=getWindow().getDecorView();
        if(decor==null) return;
        if(!dkHoverObserverInstalled) {
            dkHoverObserverInstalled=true;
            decor.getViewTreeObserver().addOnGlobalLayoutListener(
                ()->dkInstallNativeHover());
        }
        decor.post(()->dkInstallNativeHover());
    }
    private boolean dkPen(MotionEvent m) {
        if(m==null || m.getPointerCount()==0)return false;
        int tool=m.getToolType(0);
        if(tool!=MotionEvent.TOOL_TYPE_STYLUS && tool!=MotionEvent.TOOL_TYPE_ERASER)return false;
        android.view.View root=getWindow().getDecorView();
        dkX=m.getX()/Math.max(1,root.getWidth());
        dkY=m.getY()/Math.max(1,root.getHeight());
        dkJavaMotion=android.os.SystemClock.uptimeMillis();
        int phase=m.getActionMasked();
        if(phase==MotionEvent.ACTION_HOVER_ENTER || phase==MotionEvent.ACTION_HOVER_MOVE)
            dkCursor(Math.round(m.getX()),Math.round(m.getY()));
        else if(phase==MotionEvent.ACTION_HOVER_EXIT || phase==MotionEvent.ACTION_DOWN || phase==MotionEvent.ACTION_CANCEL)
            dkCursor(-1,-1);
        if(!dkEnabled)return false;
        int mask=MotionEvent.BUTTON_STYLUS_PRIMARY|MotionEvent.BUTTON_STYLUS_SECONDARY|MotionEvent.BUTTON_SECONDARY;
        int action=m.getActionMasked();
        boolean down=(m.getButtonState()&mask)!=0 || (action==MotionEvent.ACTION_BUTTON_PRESS && (m.getActionButton()&mask)!=0);
        boolean was=dkHeld;
        if(action==MotionEvent.ACTION_BUTTON_RELEASE || action==MotionEvent.ACTION_CANCEL)down=false;
        dkHeld=down;
        if(down && !was)dkOpen();
        return down || (was && action==MotionEvent.ACTION_BUTTON_RELEASE);
    }''')
for sig,arg in [('dispatchTouchEvent(MotionEvent e)','e'),('dispatchGenericMotionEvent(MotionEvent event)','event')]:
    patch(java,sig+' {',sig+' {\n        if(dkPen('+arg+'))return true;')
key='public boolean dispatchKeyEvent(KeyEvent event) {'
patch(java,key,key+'''
        if(dkPencilKey(event))return true;
        if(dkEnabled && event.getKeyCode()>=308 && event.getKeyCode()<=311) {
            if(event.getAction()==KeyEvent.ACTION_DOWN && event.getRepeatCount()==0)dkOpen();
            return true;
        }''')
patch(java,'        extractAssetsIfNeeded();','        new Thread(this::extractAssetsIfNeeded,"DeckAssets").start(); dkSetupNativeHover();')
patch(java,"view.setOnHoverListener(null);","if(view!=dkHoverSurface)view.setOnHoverListener(null);")
patch(java,"super.onWindowFocusChanged(hasFocus);","super.onWindowFocusChanged(hasFocus); if(!hasFocus)dkCursor(-1,-1);")
fonts="templates/android/system_fonts.rs"
patch(fonts,"        let state = user_font_state();\n        let linked = link_fonts(&root);","        ensure_real_dir(&root);")
patch(fonts,"        report_user_fonts(linked, &state);\n        remember_font_state(state);","        // install_system_fonts schedules refresh_font_links_async on first UI pass.")
patch(fonts,"            let link = dir.join(name);","            let link = dir.join(name);\n            if std::fs::read_link(&link).ok().as_ref()==Some(&path){if from_user {user_files+=1;}continue;}")
patch("lib/build-common.sh","\nbuild_native_library\n",'''
(cd "$GITHUB_WORKSPACE" && python3 suite/deckcraft/android/platform021/glass/stage_glass.py)
build_native_library
''')

append("app/commands",'''impl crate::SlideApp {
    pub(crate) fn pen_action(&mut self,ctx:&egui::Context,cmd:&str) {
        match cmd {
            "edit.copy"=>{self.publish_clipboard(ctx,false);},
            "edit.paste"=>{self.paste(ctx,None);},
            "file.save"=>{self.save();},
            _=>{let _=self.run(cmd,serde_json::json!({}));}
        }
    }
}''')

edit("lib","pub(crate) dialogs: dialogs::DialogState,","pub(crate) android_hand: Option<craft::ui::canvas::HandTool>, pub(crate) dialogs: dialogs::DialogState,")
edit("app","dialogs: Default::default(),","android_hand: None, dialogs: Default::default(),")
edit("app/commands","self.session.set_tool(kind);","self.android_hand=None; self.session.set_tool(kind);")
edit("canvas","fn navigation() -> NavigationOptions {","pub(crate) fn navigation() -> NavigationOptions {")
edit("canvas","let result = if !app.anim_preview_active()",'''if app.android_hand.is_some() && (ui.input(|i|i.key_pressed(egui::Key::Escape)) || app.session.tool.kind!=deckcraft_engine::ToolKind::Select) {
                    app.android_hand=None;
                }
                let result = if let Some(hand)=app.android_hand.as_mut(){
                    ToolHost::new().run(ui,&pass,hand)
                }else if !app.anim_preview_active()''')

# NativeActivity may deliver the button to the input queue without a Java callback.
activity=Path("builder/vendor/android-activity/src/lib.rs")
with activity.open("a") as f:
    f.write("""
#[doc(hidden)]
pub static DK_HOVER:std::sync::atomic::AtomicI64=std::sync::atomic::AtomicI64::new(0);
#[doc(hidden)]
pub static DK_DEVICE:std::sync::atomic::AtomicI32=std::sync::atomic::AtomicI32::new(-1);
#[doc(hidden)]
pub static DK_ENABLED:std::sync::atomic::AtomicBool=std::sync::atomic::AtomicBool::new(true);
#[doc(hidden)]
pub static DK_SIGNAL:std::sync::atomic::AtomicI32=std::sync::atomic::AtomicI32::new(0);
""")
dispatch="            if let Some(ndk_event) = queue.pre_dispatch(ndk_event) {"
patch("vendor/android-activity/src/native_activity/mod.rs",dispatch,'''
            {
                use std::sync::atomic::{AtomicBool,Ordering::Relaxed};
                static HELD:AtomicBool=AtomicBool::new(false);
                if let ndk::event::InputEvent::MotionEvent(m)=&ndk_event {
                    // Only relay proximity, never synthesize a pointer press.
                    unsafe {
                        let p=m.ptr().as_ptr();
                        if ndk_sys::AMotionEvent_getPointerCount(p)>0 &&
                           matches!(ndk_sys::AMotionEvent_getToolType(p,0),2|4) {
                            match ndk_sys::AMotionEvent_getAction(p)&255 {
                                7|9=>{
                                    let x=ndk_sys::AMotionEvent_getX(p,0).max(0.).round() as i64;
                                    let y=ndk_sys::AMotionEvent_getY(p,0).max(0.).round() as i64;
                                    crate::DK_HOVER.store(((x+1)<<32)|(y+1),Relaxed);
                                }
                                0|3|10=>crate::DK_HOVER.store(-1,Relaxed),
                                _=>{}
                            }
                        }
                    }
                }
                if crate::DK_ENABLED.load(Relaxed) {
                    // The event belongs to the live queue until finish_event.
                    match &ndk_event {
                        ndk::event::InputEvent::KeyEvent(key) => unsafe {
                            let p=key.ptr().as_ptr();
                            let code=ndk_sys::AKeyEvent_getKeyCode(p);
                            let device=ndk_sys::AInputEvent_getDeviceId(p);
                            let pen=(device>=0 && device==crate::DK_DEVICE.load(Relaxed)) ||
                                (ndk_sys::AInputEvent_getSource(p)&0xc000)!=0;
                            if (308..=311).contains(&code) || (pen && matches!(code,19|20)) {
                                if ndk_sys::AKeyEvent_getAction(p)==0 && ndk_sys::AKeyEvent_getRepeatCount(p)==0 {
                                    crate::DK_SIGNAL.store(if code==19 {2}else{1},Relaxed);
                                }
                                queue.finish_event(ndk_event,true);
                                return true;
                            }
                        },
                        ndk::event::InputEvent::MotionEvent(m) => unsafe {
                            let p=m.ptr().as_ptr();
                            if ndk_sys::AMotionEvent_getPointerCount(p)>0 &&
                                matches!(ndk_sys::AMotionEvent_getToolType(p,0),2|4) {
                                let down=ndk_sys::AMotionEvent_getButtonState(p)&0x62!=0 &&
                                    !matches!(ndk_sys::AMotionEvent_getAction(p)&255,3|12);
                                if !HELD.swap(down,Relaxed) && down {crate::DK_SIGNAL.store(1,Relaxed);}
                            }
                        },
                        _=>{}
                    }
                } else {HELD.store(false,Relaxed);}
            }
'''+dispatch)
anchor='        pub fn intent_pending(&self) -> Result<usize, String> {'
patch("templates/android/saf_bridge.rs",anchor,'''        pub fn dk_read(&self,enabled:bool,hover:i64) -> Result<i64, String> {
            self.vm
                .attach_current_thread(|env| -> jni::errors::Result<i64> {
                    let activity_raw = self.app.activity_as_ptr() as jni::sys::jobject;
                    // SAFETY: AndroidApp retains this global Activity reference; as_cast_raw borrows it
                    // without taking ownership or attempting to delete the reference.
                    let activity = unsafe { env.as_cast_raw::<JObject>(&activity_raw)? };
                    let value = match env.call_method(
                        &*activity,
                        jni_str!("dkWheelTakeSignal"),
                        jni_sig!("(ZJ)J"),
                        &[JValue::Bool(enabled),JValue::Long(hover)],
                    ) {
                        Ok(value) => value.j()?,
                        Err(error) => {
                            // A missing `dkWheelTakeSignal` leaves a pending NoSuchMethodError on the shared
                            // JNI thread (which the SAF bridge also uses); clear it before returning.
                            env.exception_clear();
                            return Err(error);
                        }
                    };
                    Ok(value)
                })
                .map_err(|e| e.to_string())
        }

'''+anchor)
# Drain Java and native events without forcing continuous editor repaints.
watcher="""
        static DK_START:std::sync::Once=std::sync::Once::new();
        DK_START.call_once(||{
            let bridge=self.saf_bridge.clone_ref();
            std::thread::spawn(move || {
                use std::sync::atomic::Ordering::Relaxed;
                let mut last=None;
                while ALIVE.load(Relaxed) {
                    let on=deckcraft_ui_egui::android_wheel::enabled();
                    android_activity::DK_ENABLED.store(on,Relaxed);
                    let hover=android_activity::DK_HOVER.swap(0,Relaxed);
                    let packet=bridge.dk_read(on,hover).unwrap_or(-1i64<<32);
                    android_activity::DK_DEVICE.store((packet>>32) as i32,Relaxed);
                    let native=android_activity::DK_SIGNAL.swap(0,Relaxed);
                    let java=(packet as u32>>28) as i32;
                    let cmd=if java!=0 {java} else {native};
                    let now=std::time::Instant::now();
                    if on && cmd!=0 && last.map_or(true,|(t,c)|c!=cmd || now.duration_since(t).as_millis()>400) {
                        last=Some((now,cmd));
                        let (x,y)=if java!=0 {(((packet>>14)&16383) as f32/16383.,(packet&16383) as f32/16383.)}else{(0.5,0.5)};
                        deckcraft_ui_egui::android_wheel::pen_request(x,y,cmd==2);
                    }
                    std::thread::sleep(std::time::Duration::from_millis(if hover>0 {16}else{40}));
                }
            });
        });
"""
mark="        gpu_fallback::mark_ok();"
patch("lib/launcher_generator.py",mark,mark+watcher.replace("{","{{").replace("}","}}"))
