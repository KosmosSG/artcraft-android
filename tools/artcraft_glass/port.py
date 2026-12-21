"""Carry the staged Android delta only, onto an immutable new upstream tree."""
from pathlib import Path
import subprocess as sp,sys,re,tomllib,tempfile,os
root=Path(sys.argv[1]).resolve()
app=root.name
design=app=='designcraft'
tag,sha,old,eg=('0.23.0','e5000ffe675b4e0fc1b992e2ae81367c9e4034f3','0.22.0-android.6','327a96f97134fe6b677b902a02534d4583043c4c') if design else ('0.27.0','f34b176a0ced3c852ecc5be9addffcfdbbdc1573','0.26.0-android.7','dab3e05b3ee4636814834c5d846e12ebcf133dc6')
def git(p,*args):
 return sp.check_output(['git','-C',p,*args])
def transfer(p,url,ref,expected):
 git(p,'fetch','--depth=1',url,ref)
 assert git(p,'rev-parse','FETCH_HEAD').decode().strip()==expected
 paths=git(p,'diff','--name-only','HEAD').decode().splitlines()
 print('Rebase',p,paths[:65],flush=True)
 delta={}
 for f in paths:
    if f=='Cargo.lock':continue
    b=git(p,'show','HEAD:'+f)
    local=(p/f).read_bytes() if (p/f).exists() else None
    delta[f]=(b,local)
 # Keep all untracked generated Android sources. Git refuses collisions.
 git(p,'restore','--source=HEAD','--worktree','--staged','.')
 git(p,'checkout','--detach',expected)
 failed=[]
 for f,(b,local) in delta.items():
    dst=p/f
    if local is None:
        if dst.exists() and dst.read_bytes()!=b:failed.append(f)
        else:dst.unlink(missing_ok=True)
        continue
    if not dst.exists():failed.append(f);continue
    if b==dst.read_bytes():dst.write_bytes(local);continue
    if f=='Cargo.toml':
        # Rebase the path overrides after synchronizing revision pins.
        for pattern in [rb'([\w-]+) = \{ git = "([^"]+)", rev = "([0-9a-f]{40})"']:
            versions={(k,url):v for k,url,v in re.findall(pattern,dst.read_bytes())}
            for k,url,v in re.findall(pattern,b):
                if (k,url) in versions:
                    b=b.replace(v,versions[k,url]);local=local.replace(v,versions[k,url])
    with tempfile.TemporaryDirectory() as d:
        base=Path(d)/'base';patch=Path(d)/'android'
        base.write_bytes(b);patch.write_bytes(local)
        result=sp.run(['git','merge-file','--diff3','-p',dst,base,patch],capture_output=True)
        if result.returncode and design and p==root:
            name=dst.name
            s=dst.read_text()
            if name=='icons.rs':continue
            if name=='app_bar.rs':
                s=s.replace('let app_ref: &DesignApp = app;', 'let app_cell = RefCell::new(&mut *app);').replace('(app_ref, ui,','(&**app_cell.borrow(), ui,')
                s=s.replace('app_mark(crate::channel::current()).show(ui);','crate::menus::dc_launcher_menu(&mut **app_cell.borrow_mut(), ui); ui.add_space(4.0);')
                assert 'dc_launcher_menu' in s
            elif name=='about.rs':
                key='rect: Rect, color: Color32) {'
                s=s.replace(key,key+'\n    #[cfg(target_os = "android")] { crate::android_approved_brand::paint(painter, rect); return; }',1)
            elif name=='dialogs.rs':
                k='    let shortcuts = app.ui.dialog.as_ref()'
                s=s.replace(k,'''    if app.ui.dialog.as_ref().is_some_and(|d| matches!(d.id.as_str(),"dcSaveAs"|"closeDocument")) {
        if enabled { dc_android_modal(app, ctx); }
        return;
    }
'''+k,1)
                key='    match d.id.as_str() {\n        "colorTheme" =>'
                assert key in s
                pos=s.index(key,s.index('fn confirm_part1'))
                s=s[:pos]+s[pos:].replace(key,'''    match d.id.as_str() {
        "dcSaveAs" => app.run("app.saveDialog", json!({"androidFormat": d.s("format"), "androidFilename": d.s("filename"), "androidUid": d.fields.get("uid").cloned()})),
        "colorTheme" =>''',1)
                source=local.decode()
                start=source.index('    if d.id == "closeDocument" && result.is_none() {')
                keys=source[start:source.index('        }\n    }',source.index('        match action {',start))+15]
                s+='''
fn dc_android_modal(app:&mut DesignApp,ctx:&egui::Context) {
    let Some(mut d)=app.ui.dialog.clone() else {return};
    let mut result=None;
    let save=d.id=="dcSaveAs";
    egui::Modal::new(egui::Id::new(("dc_android",save))).show(ctx,|ui|{
        ui.set_width(398.0);
        ui.spacing_mut().interact_size.y=34.0;
        ui.heading(if save {"Save As"} else {"Unsaved Changes"});
        ui.separator();
        let mut valid=true;
        if save {
            ui.label("File name");
            let mut filename=d.s("filename");
            let response=ui.add(egui::TextEdit::singleline(&mut filename).id_salt("dc_save_filename").desired_width(f32::INFINITY));
            if !d.b("dcFocused") { response.request_focus(); d.fields.insert("dcFocused".into(),json!(true)); }
            d.fields.insert("filename".into(),json!(filename));
            ui.label("File format");
            let mut fmt=d.s("format");
            let options=[("designcraft","DesignCraft Document (.designcraft)"),("idml","Adobe InDesign Markup (.idml)")];
            egui::ComboBox::from_id_salt("dc_save_format_desktop").width(ui.available_width()).selected_text(options[usize::from(fmt=="idml")].1).show_ui(ui,|ui|{
                for (id,label) in options {ui.selectable_value(&mut fmt,id.to_owned(),label);}
            });
            d.fields.insert("format".into(),json!(fmt));
            match crate::menus::run::dc_save_filename::full_name(&filename,&fmt) {
                Ok(name)=>{ui.label(format!("File to save: {name}"));},
                Err(e)=>{ui.colored_label(ui.visuals().error_fg_color,e); valid=false;}
            }
            if fmt=="idml" {ui.label("IDML may not retain all DesignCraft features.");}
        } else {
            let name=app.session.documents().iter().find(|doc|Some(doc.uid)==d.fields.get("uid").and_then(Value::as_u64)).map(|doc|doc.title().to_string()).unwrap_or_else(||"this document".to_owned());
            ui.label(format!("Save changes to {name} before closing?"));
        }
        ui.add_space(8.0);
        ui.horizontal_wrapped(|ui|{
            if !save && ui.button("Don't Save (D)").clicked(){d.fields.insert("discard".into(),json!(true));result=Some(true);}
            if ui.button(if save {"Cancel"} else {"Cancel (C)"}).clicked(){result=Some(false);}
            if ui.add_enabled(valid,egui::Button::new(if save {"Choose location"} else {"Save (S)"})).clicked(){result=Some(true);}
        });
        if !egui::Popup::is_any_open(ctx) {
            if ui.input(|i|i.key_pressed(egui::Key::Escape)){result=Some(false);}
            else if valid && ui.input(|i|i.key_pressed(egui::Key::Enter)){result=Some(true);}
        }
    });
'''+keys+'''
    app.ui.dialog=Some(d);
    match result { Some(true)=>{if let Err(e)=confirm(app){eprintln!("{e}");}}, Some(false)=>{cancel(app);}, None=>{} }
}
'''
            elif name in ['system.rs','run.rs','cursors.rs','ui_commands.rs']:
                def resolve(m):
                    new,base,android=m.groups()
                    if name=='system.rs':return '        dirs.extend(["/system/fonts","/product/fonts"].map(std::path::PathBuf::from));\n'+new
                    if name=='cursors.rs':return new.replace('cfg!(target_arch = "wasm32")','cfg!(any(target_arch = "wasm32", target_os = "android"))')
                    if 'use super::export' in new:return android.split('use super::export')[0]+new
                    if not base.strip():return android+new
                    raise RuntimeError(f)
                s=re.sub(r'^<<<<<<< [^\n]*\n(.*?)^\|{7} [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n',resolve,result.stdout.decode(),flags=re.S|re.M)
            else:raise RuntimeError(f)
            assert '<<<<<<<' not in s
            dst.write_text(s)
            continue
        if result.returncode and not design:
            def join(m):
                new,base,android=m.groups()
                if f.endswith('/app.rs'):
                    if 'self.feed_synthetic' in base:return android.replace('self.feed_synthetic(raw_input);','self.feed_input(raw_input, Some(ctx));')
                    if 'hold_mini_flowchart_keys' in new:return android+new
                if f.endswith('/viewer.rs'):
                    if 'multiview::input_id' in new:return android.split('    let resp =')[0]+new
                    if 'ec_touch_center' in android and not new:
                        key='    let hover_pos = resp.hover_pos().or_else(|| if resp.contains_pointer() { ui.input(|i| i.pointer.hover_pos()) } else { None });'
                        moved.append((key,android[android.index('    // Android'):].rstrip()))
                        return ''
                raise RuntimeError(f)
            moved=[]
            merged=re.sub(r'^<<<<<<< [^\n]*\n(.*?)^\|{7} [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n',join,result.stdout.decode(),flags=re.S|re.M)
            for key,repl in moved:
                assert merged.count(key)==1
                merged=merged.replace(key,repl)
            assert '<<<<<<<' not in merged
            dst.write_text(merged)
            continue
        if result.returncode and design:
            import difflib
            print('DELTA',f)
            print(''.join(difflib.unified_diff(b.decode().splitlines(True),local.decode().splitlines(True),n=1))[:22000])
        if result.returncode:
            failed.append(f)
            for conflict in re.findall(r'<<<<<<<.*?>>>>>>>[^\n]*',result.stdout.decode(errors='replace'),re.S):
                print('Conflict',f,conflict[:1800])
        else:dst.write_bytes(result.stdout)
 if failed:raise RuntimeError('Resolve upstream conflicts: '+str(failed))
transfer(root,'https://github.com/storytold/'+app+'.git','refs/tags/v'+tag,sha)
if design:transfer(root.parent/'designcraft-egui','https://github.com/storytold/egui.git',eg,eg)
cargo=root/'Cargo.toml'
assert tomllib.loads(cargo.read_text())['workspace']['package']['version']==tag
launch=Path.cwd()/'Cargo.toml'
assert launch.is_relative_to(root) and launch!=cargo
s=launch.read_text()
assert old in s or tag+'-android.1' in s,s[:800]
s=s.replace(old,tag+'-android.1')
if not design:s=s.replace('16870007','16871001')
if not design:
 s=s.replace('cpal = "0.16"','cpal = { workspace = true }')
 audio=root/"apps/effectcraft/src/audio_out.rs"
 (launch.parent/"src/audio_out.rs").write_bytes(audio.read_bytes())
launch.write_text(s)
print('Android launcher',launch,s[:300])
if design:
 icons=root/'crates/ui-egui/src/icons.rs'
 with icons.open('a') as out:
    out.write('\npub fn paint_android(p:&Painter,r:Rect,name:&str,c:Color32){paint(p,&Env::of_root(p.ctx()).tokens,r,name,c);}\n')
 src=launch.parent/'src'
 wheel=src/'v016_android/dc_stylus_wheel.rs'
 wheel.write_text(wheel.read_text().replace('designcraft_ui_egui::icons::paint(', 'designcraft_ui_egui::icons::paint_android('))
 host=src/'v016_android.rs'
 host.write_text(host.read_text().replace('purpose: "android-font".into(), target: None, wanted: Vec::new()','purpose: "android-font".into(), ..Default::default()'))
