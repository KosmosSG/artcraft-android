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
    private static native void dkWheel(float x,float y,boolean erase);
    private long dkLastSingle=-1000,dkLastDouble=-1000;
    private boolean dkPencilKey(KeyEvent event) {
        final int code=event.getKeyCode();
        if(code!=KeyEvent.KEYCODE_DPAD_DOWN && code!=KeyEvent.KEYCODE_DPAD_UP)return false;
        android.view.InputDevice device=event.getDevice();
        if(device==null || device.getName()==null)return false;
        String name=device.getName().toLowerCase(java.util.Locale.ROOT);
        if(!name.contains("magic-pencil") && !name.contains("magic pencil") && !name.contains("magicpencil"))return false;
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
        try {
            System.loadLibrary("deckcraft_android");
            dkWheel(dkX,dkY,erase);
        } catch(UnsatisfiedLinkError e) {android.util.Log.e("DeckCraft","Wheel bridge unavailable",e);}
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
        if(event.getKeyCode()==308 || event.getKeyCode()==309) {
            if(event.getAction()==KeyEvent.ACTION_DOWN && event.getRepeatCount()==0)dkOpen();
            return true;
        }''')
patch(java,'        extractAssetsIfNeeded();','        new Thread(this::extractAssetsIfNeeded,"DeckAssets").start(); dkSetupNativeHover();')
fonts="templates/android/system_fonts.rs"
patch(fonts,"        let state = user_font_state();\n        let linked = link_fonts(&root);","        ensure_real_dir(&root);")
patch(fonts,"        report_user_fonts(linked, &state);\n        remember_font_state(state);","        // install_system_fonts schedules refresh_font_links_async on first UI pass.")
patch(fonts,"            let link = dir.join(name);","            let link = dir.join(name);\n            if std::fs::read_link(&link).ok().as_ref()==Some(&path){if from_user {user_files+=1;}continue;}")
patch("lib/build-common.sh","\nbuild_native_library\n",'''
(cd "$GITHUB_WORKSPACE" && python3 suite/deckcraft/android/platform021/glass/stage_glass.py)
cat >> src/lib.rs <<'RUST'

#[unsafe(no_mangle)]
pub extern "system" fn Java_com_artcraft_deckcraft_candidate_1v0210a6_DeckCraftActivity_dkWheel(
    _: *mut std::ffi::c_void, _: *mut std::ffi::c_void, x:f32, y:f32, erase:u8
) {
    deckcraft_ui_egui::android_wheel::pen_request(x,y,erase!=0);

}
RUST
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
