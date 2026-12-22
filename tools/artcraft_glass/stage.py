"""Install only in a disposable ArtCraft builder, after vendor/Android patches."""
import re, sys, shutil, subprocess, tomllib
from pathlib import Path
import renderer
from renderer import once
HERE=Path(__file__).resolve().parent
PINS=["dab3e05b3ee4636814834c5d846e12ebcf133dc6","b9770908e0f304896f9658d239a7b29cf8af1564","6d518fc799681571963842f95b55a6b68431b15a","c4550042e06a4bb43b2c453464b21e247e295dff","f5025284445ea19c35f746d96fc0b75468b3f560","6efc317490d9aaac118cd7a2bc9471b0a2eca96d"]

def windows(egui):
    src=egui/'crates/egui/src'
    shutil.copy2(HERE/'glass.rs',src/'glass.rs')
    with (src/'lib.rs').open('a') as out:out.write('\n/// Android panel and wheel appearance.\npub mod glass;\n')
    w=src/'containers/window.rs'
    s=w.read_text()
    a='        let style = ctx.global_style();'
    s=once(s,a,'''        crate::glass::ensure(ctx);
        let wheel=crate::glass::wheel_layer(area.id) ||
            title.text().as_deref().unwrap_or("").contains("Stylus Wheel");
        let lens=if wheel {crate::glass::wheel(ctx)} else {crate::glass::panel_active(ctx)};
        let style=ctx.global_style();''')
    a='        let window_title_frame = title_frame.unwrap_or(window_frame);'
    s=once(s,a,'''        let window_frame=crate::glass::frame(ctx,window_frame,wheel,18);
        let window_title_frame=if lens {window_frame} else {title_frame.unwrap_or(window_frame)};''')
    s=once(s,'let mut header_frame = frame.shadow(Shadow::NONE);\n        if active {','''let mut header_frame = frame.shadow(Shadow::NONE);
        if frame.fill == crate::Color32::from_white_alpha(1) && frame.stroke.width==0.5 && frame.stroke.color.b()==210 {
            // Keep a single continuous glass pane under the header.
            header_frame=header_frame.fill(crate::Color32::from_white_alpha(if active {13} else {6})).stroke(crate::Stroke::NONE);
        } else if active {''')
    w.write_text(s)
    modal=src/'containers/modal.rs'
    anchor='            let frame = frame.unwrap_or_else(|| Frame::popup(ui.style()));'
    modal.write_text(once(modal.read_text(),anchor,anchor+'''
            crate::glass::ensure(ui.ctx());
            let frame=if crate::glass::panel_active(ui.ctx()) && frame.fill.a()!=0 {
                crate::glass::panel_frame(frame,false,ui.visuals().dark_mode)
            } else {frame};'''))

def wheel(s,app):
    win=re.search(r'Window::new\("(?:Stylus Wheel[^"]*|Customize Stylus Wheel)"\)',s)
    if not win:raise ValueError('Missing wheel settings window')
    match=re.search(r'\.show\(&?ctx,\s*\|ui\|\s*\{',s[win.end():])
    i=win.end()+match.end()
    s=s[:i]+'\n                egui::glass::settings(ui);'+s[i:]
    white='Color32::from_black_alpha(24)'
    ink='if ui.ctx().global_style().visuals.dark_mode {Color32::from_gray(242)}else{Color32::from_gray(30)}'
    def wrap(s,start,end,call):
        i=s.index(start);j=s.index(end,i)
        return s[:i]+'let glass=egui::glass::lens('+call+');\n        if !glass {\n        '+s[i:j]+'}\n        '+s[j:]
    if app=='effectcraft':
        a=s.index('let painter = ui.painter();',s.index('fn paint(&self, ui:'))
        s=s[:a]+wrap(s[a:],'let painter = ui.painter();','for slot in 0..8','ui.painter(),center,R*scale').replace('let painter = ui.painter();','',1)
        s=once(s,'let glass=egui::glass::lens(', 'let painter=ui.painter(); let glass=egui::glass::lens(')
        s=once(s,'points, shade, stroke','points, if glass && !active {'+white+'.gamma_multiply(self.opacity_percent/100.0)} else {shade}, stroke')
        s=once(s,'let color = Color32::from_rgb(232, 232, 243);','let color=if glass && !active {'+ink+'} else {Color32::from_rgb(232,232,243)};')
    elif app=='filmcraft':
        s=wrap(s,'// PhotoCraft: twelve close','let symbols=Self::icon_atlas','painter,center,radius')
        s=once(s,'if active { ACCENT } else { base }','if active { ACCENT } else if glass {'+white+'} else { base }')
        for token in ['Color32::WHITE','Color32::from_gray(220)']:
            a=s.index(token,s.index('painter.image(symbols.id()'))
            s=s[:a]+'(if glass && !active {'+ink+'} else {'+token+'})'+s[a+len(token):]
    elif app=='lightcraft':
        s=wrap(s,'if p.soft_shadow {','let active = hover.and_then','&painter,c,R*k')
        s=once(s,'mix(normal, CYAN, 0.70) } else { normal }','mix(normal, CYAN, 0.70) } else if glass {'+white+'} else { normal }')
        for token in ['Color32::from_rgb(225, 231, 235)','Color32::from_gray(185)']:
            a=s.index(token,s.index('icon(&painter, at'))
            s=s[:a]+'if glass && !hover {'+ink+'} else {'+token+'}'+s[a+len(token):]
    elif app in ('wordcraft','designcraft'):
        word=app=='wordcraft'
        if word:
            s=wrap(s,'// WC_ANDROID7_SOFT','let sector_width = TAU','painter,center,radius')
            s=once(s,'points, background, Stroke','points, if glass && !highlighted {'+white+'.gamma_multiply(opacity)} else {background}, Stroke')
            s=once(s,'(size / 284.0).clamp(0.75, 1.35));','(size / 284.0).clamp(0.75, 1.35),if glass && !highlighted {'+ink+'} else {Color32::WHITE});')
            s=once(s,'Color32::from_rgb(225, 231, 240));','if glass && !highlighted {'+ink+'} else {Color32::from_rgb(225, 231, 240)});')
        else:
            s=wrap(s,'// A short, feathered shadow','let dark_a =','&p,center,radius')
            s=once(s,'let fill = if selection == Some(i) { pink }','let fill = if selection == Some(i) { pink } else if glass { Color32::from_black_alpha(self.alpha()/8) }')
            s=once(s,'Self::wheel_icon(&p, icon, ITEMS[self.slots[i]].1);','let ink=if glass && selection!=Some(i){'+ink+'} else {Color32::WHITE}; Self::wheel_icon(&p,icon,ITEMS[self.slots[i]].1,ink);')
            s=once(s,'(radius * 0.088).max(10.0)), Color32::WHITE);','(radius * 0.088).max(10.0)), ink);')
        i=s.index('fn paint_icon(' if word else 'fn wheel_icon(')
        j=s.index('pub fn paint(' if word else 'fn draw(',i)
        s=s[:i]+s[i:j].replace(') {',', ink:Color32) {',1).replace('Color32::WHITE','ink')+s[j:]
    elif app=='cadcraft':
        s=wrap(s,'// Identical compact 12-layer','for k in 0..8','painter,center,radius')
        s=once(s,'mix(normal, BRAND, 0.76) } else { normal }','mix(normal, BRAND, 0.76) } else if glass {'+white+'} else { normal }')
        s=once(s,'tinted(Color32::from_rgb(208, 204, 207), opacity)','tinted(if glass && !active {'+ink+'} else {Color32::from_rgb(208,204,207)},opacity)')
    elif app in ('pdfcraft','photocraft','vectorcraft'):
        s=wrap(s,'// Close, feathered shadow','for i in 0..8','&painter,c,R*scale')
        a=s.index('let glass=egui::glass::lens(')
        i=s.index('let fill = if active',a)
        j=s.index('painter.circle_stroke(c, R',i)
        seg=s[i:j].replace('let fill = if active','let fill = if glass && !active {'+white+'} else if active')
        if app=='pdfcraft':
            seg=seg.replace('else { text }','else if glass {'+ink+'} else { text }').replace(', text_muted);',', if glass {'+ink+'} else {text_muted});')
        if app=='photocraft':
            seg=seg.replace('theme.text,','if glass {'+ink+'} else {theme.text},').replace('theme.text_dim);','if glass {'+ink+'} else {theme.text_dim});')
        if app=='vectorcraft':
            seg=seg.replace('(if active { Color32::from_rgb(255, 185, 79) }','(if glass && !active {'+ink+'} else if active { Color32::from_rgb(255, 185, 79) }').replace('(if dark { Color32::from_rgb(190, 190, 191) }','(if glass && !active {'+ink+'} else if dark { Color32::from_rgb(190, 190, 191) }')
        s=s[:i]+seg+s[j:]
    else:raise ValueError(app)
    # Neutral outer glass rim, logo-colour stroke on the hub only.
    s=re.sub(r'(?m)^[ \t]*\w+\.circle_stroke\(\s*(?:center|c)\s*,\s*(?:R \* scale|radius(?: - 1\.5)?)\s*,[^;]+?\);','',s)

    s=once(s,'ctx.style_of(egui::Theme::Dark).as_ref()', 'ctx.global_style().as_ref()')
    s=once(s,'.fill(Color32::from_rgb(48, 48, 50))','.fill(ctx.global_style().visuals.window_fill)')
    s=once(s,'Color32::from_rgba_unmultiplied(176, 176, 179, 88)', 'if glass && !ui.visuals().dark_mode {Color32::from_black_alpha(90)} else {Color32::from_white_alpha(84)}')
    s=s.replace(' * 0.32' ,' * 0.37')
    assert 'radius * 0.37, Stroke::new(2.0, ACCENT)' in s
    return s

def stage(root,app):
    subprocess.run([sys.executable,str(HERE/'port.py'),str(root)],check=True)
    m=root/'Cargo.toml'
    s=m.read_text()
    pins=set(re.findall(r'storytold/egui.git"[^\n]*rev = "([a-f0-9]{40})"',s))
    if app=='designcraft':
        # The reviewed Android builder already materializes the pinned fork.
        egui=root.parent/'designcraft-egui'
        assert '../designcraft-egui/crates/egui' in s and egui.is_dir()
        renderer.stage(egui)
        windows(egui)
    else:
        assert len(pins)==1 and pins.issubset(PINS),pins
        pin=pins.pop()
        egui=root.parent/'artcraft-glass-egui'
        subprocess.run(['git','init','-q',str(egui)],check=True)
        def git(*args):return subprocess.check_output(['git','-C',str(egui),*args],text=True).strip()
        git('fetch','--depth=1','https://github.com/storytold/egui.git',pin)
        git('checkout','--detach','FETCH_HEAD')
        assert git('rev-parse','HEAD')==pin
        # Keep app-specific Android JNI, IME and pointer edits in the local workspace.
        vendor=root/'vendor/egui-winit'
        if 'vendor/egui-winit' in s and (vendor/'src').exists() and app != 'effectcraft':
            dest=egui/'crates/egui-winit'
            shutil.rmtree(dest/'src')
            shutil.copytree(vendor/'src',dest/'src')
            cfg=dest/'Cargo.toml'
            # The builder decides NativeActivity vs GameActivity. Import only
            # actual Android bridge dependencies without selecting a backend.
            import json
            def bridge(path):
                targets=tomllib.loads(path.read_text()).get('target',{})
                return {k:v for t,d in targets.items() if t.replace(' ','')=='cfg(target_os="android")'
                        for k,v in d.get('dependencies',{}).items() if k in ('jni','ndk-context','android-activity')}
            def inline(v):
                if isinstance(v,dict):return '{ '+', '.join(k+' = '+inline(val) for k,val in v.items())+' }'
                return json.dumps(v)
            existing=bridge(cfg)
            import io
            out=io.StringIO()
            for k,v in bridge(vendor/'Cargo.toml').items():
                if k not in existing:
                    print("""\ntarget.'cfg(target_os = "android")'.dependencies."""+k+' = '+inline(v),file=out)
            cfg.write_text(out.getvalue()+"\n"+cfg.read_text())
            tomllib.loads(cfg.read_text())
            s=s.replace('path = "vendor/egui-winit"','path = "../artcraft-glass-egui/crates/egui-winit"')
        renderer.stage(egui)
        windows(egui)
        # Match the builder's Vulkan recovery: release the native surface
        # before recreating it after SAF or a background/resume transition.
        if 'vendor/egui-wgpu' in s:
            w=egui/'crates/egui-wgpu/src/winit.rs'
            code=w.read_text()
            start=code.index('let Some(old_state) = self.surfaces.remove(&viewport_id)')
            at=code.index('let surface = self.instance.create_surface(',start)
            tail=code[at:]
            fields=['window_width','window_height','resizing']
            for field in fields:
                tail=once(tail,'old_state.'+field,'saved_'+field)
            w.write_text(code[:at]+''.join('let saved_'+k+'=old_state.'+k+';\n        ' for k in fields)+'drop(old_state);\n        '+tail)
            s=s.replace('path = "vendor/egui-wgpu"','path = "../artcraft-glass-egui/crates/egui-wgpu"')
        names=set()
        if '../artcraft-glass-egui/crates/egui-wgpu' in s:names.add('egui-wgpu')
        def local(match):
            k=match[1]
            assert (egui/'crates'/k/'Cargo.toml').is_file(),k
            names.add(k)
            return f'{k} = {{ path = "../artcraft-glass-egui/crates/{k}" }}'
        s=re.sub(r'^([\w-]+) = \{ git = "https://github.com/storytold/egui.git", rev = "'+pin+r'" \}',local,s,flags=re.M)
        assert {'egui','egui-wgpu','eframe'}<=names,names
        tomllib.loads(s)
        m.write_text(s)
    # Custom framework menus paint behind transparent egui frames.
    pin='4b2db88329881496f2c1311ec43f22f86d582008' if app=='designcraft' else 'a754ce614e68eaa6f767c8ede383085666f89264'
    shared=root.parent/'glass-craft-libs'
    url='https://github.com/storytold/craft-libs'
    subprocess.run(['git','init','-q',str(shared)],check=True)
    subprocess.run(['git','fetch','--depth=1',url,pin],cwd=shared,check=True)
    subprocess.run(['git','checkout','-q','--detach',pin],cwd=shared,check=True)
    needed={pkg['name'] for pkg in tomllib.loads((root/'Cargo.lock').read_text())['package'] if pkg.get('source','').startswith('git+'+url+'?rev='+pin)}
    patches={}
    for cargo in shared.rglob('Cargo.toml'):
        try:name=tomllib.loads(cargo.read_text()).get('package',{}).get('name')
        except (ValueError,UnicodeError):continue
        if name in needed and 'tests' not in cargo.parts and 'fixtures' not in cargo.parts:
            assert name not in patches,name
            patches[name]=cargo.parent
    assert 'craft-ui-contract' in patches
    with m.open('a') as out:
        print('\n[patch."'+url+'"]',file=out)
        for name,target in sorted(patches.items()):print(f'{name} = {{ path = "{target}" }}',file=out)
    p=shared/'crates/ui-contract/src/primitives/surface.rs'
    hook='        let mut shapes = Surface::shapes(&surface_style(tokens, kind), None, rect, Corners::All, direction, self.painter.pixels_per_point());'
    p.write_text(once(p.read_text(),hook,'''        if matches!(kind,SurfaceKind::Popup | SurfaceKind::Dialog)
            && egui::glass::panel_active(self.painter.ctx()) {
            let dark=surface_style(tokens,kind).fill.g()<128;
            self.painter.set(self.slot,egui::glass::surface(rect,false,dark));
            return;
        }
'''+hook))
    for dep,version in [('serde_json','1.0.157'),('url','2.5.9')]:
        locked=tomllib.loads((root/'Cargo.lock').read_text())['package']
        if any(p['name']==dep and tuple(map(int,p['version'].split('.'))) < tuple(map(int,version.split('.'))) for p in locked):
            subprocess.run(['cargo','update','-p',dep,'--precise',version],check=True)
    subprocess.run(['cargo','metadata','--format-version','1','--filter-platform','aarch64-linux-android'],stdout=subprocess.DEVNULL,check=True)
    if app=='designcraft':
        import os
        Path(os.environ['RUNNER_TEMP'],'dc-cargo-lock.sha256').write_bytes(subprocess.check_output(['sha256sum','../../Cargo.lock']))
    found=[]
    menus=[]
    paths=[root]
    adapter=root.parent.parent/'adapters'/app
    if adapter.is_dir() and app in ('photocraft','vectorcraft'):paths.append(adapter)
    for p in (file for directory in paths for file in directory.rglob('*.rs')):
        if any(k in p.relative_to(root.parent.parent).parts for k in ['vendor','target','.git']): continue
        src=p.read_text()
        new,n=re.subn(r'(\.menu_button\("Appearance",\s*\|ui\|\s*\{)',r'\1 egui::glass::panel_menu(ui);',src)
        if n:menus.append(str(p))
        if 'Window::new("Stylus Wheel' in src or 'Window::new("Customize Stylus Wheel")' in src:
            new=wheel(new,app)
            found.append(str(p))
        if new!=src:p.write_text(new)
    print('Glass wheel and Appearance menu hooks:',found,menus,flush=True)
    assert found,'No wheel found'
    ac_finish(root,app)

def ac_finish(root,app):
    # Menu commands stay owned by each app. Move whole independent menu closures only.
    targets=[root,root.parent.parent/'adapters'/app]
    if app=='designcraft':
        file=root/'apps/designcraft-android/src/lib.rs'
        s=file.read_text()
        marker='let shell = AndroidShell::new('
        assert s.count(marker)==1
        s=s.replace(marker,'''let mut inner=inner;
            inner.install_framework(&cc.egui_ctx);
            let shell = AndroidShell::new(''')
        file.write_text(s)
    saves=[]
    for t in targets:
        if not t.exists():continue
        for file in t.rglob('*Activity.java'):
            s=file.read_text()
            if '"Save As"' not in s and '"Choose location"' not in s:continue
            if 'pcWatchGlass(' in s:
                s=s.replace('glass=glassMode!=0 && dark;', 'glass=glassMode!=0; if(glass)dark=true;').replace('glass=material!=0 && dark;', 'glass=material!=0; if(glass)dark=true;')
                s=s.replace('glass=glassMode!=0; if(glass)dark=true;', 'glass=glassMode!=0;').replace('glass=material!=0; if(glass)dark=true;', 'glass=material!=0;')
                if app=='wordcraft':
                    s=s.replace('String[] exts, boolean dark) {','String[] exts, boolean appDark) {\n        final boolean dark=wcGlassMode()!=0 || appDark;')
                if app=='cadcraft':s=s.replace('boolean dark = !lightTheme;', 'boolean dark = cadGlassMode()!=0 || !lightTheme;')
            else:
                if app=='effectcraft' and 'ecShowProjectSaveDialog' in s:
                    i=s.index('boolean dark =',s.index('private void ecShowProjectSaveDialog'))
                    s=s[:i]+s[i:].replace('boolean dark =','boolean dark = acGlassMode()!=0 || ',1)
                    s=s.replace('        body.addView(footer);',AC_PREVIEW+'\n        body.addView(footer);',1)
                # Replace only the file-format spinner. Keep its adapter and selection callbacks.
                start=s.index('"Save As"') if '"Save As"' in s else s.index('"Choose location"')
                hit=re.search(r'\b(\w+)\.show\(\);',s[start:])
                if not hit:
                    print('Review save path',file);continue
                end=start+hit.end()
                region=s[start:end]
                region=re.sub(r'new (?:android\.widget\.)?Spinner\(this,\s*(?:android\.widget\.)?Spinner.MODE_DROPDOWN\)',r'''acGlassMode()==0 ? new android.widget.Spinner(this,android.widget.Spinner.MODE_DROPDOWN) : new android.widget.Spinner(this,android.widget.Spinner.MODE_DIALOG){
                    @Override public boolean performClick(){
                        String[] names=new String[getCount()];
                        for(int i=0;i<names.length;i++) names[i]=String.valueOf(getItemAtPosition(i));
                        pcShowFormats(this,names,acGlassMode()==2);return true;
                    }
                }''',region)
                s=s[:start]+region+'\n        acSaveWindow('+hit[1]+');'+s[end:]
                j=s.rindex('}')
                s=s[:j]+AC_JAVA+s[j:]
            file.write_text(s)
            saves.append(str(file))
        for file in t.rglob('*.rs'):
            if set(file.parts)&{'target','vendor','.git'}:continue
            s=file.read_text()
            if 'fn dc_launcher_menu(' in s and 'dc-launcher-icon.rgba' in s:
                i=s.index("let image = egui::Image::from_texture((texture.id()",s.index("fn dc_launcher_menu("))
                j=s.index("egui::containers::menu::MenuButton::from_button(button)",i)
                k=s.index("\n}",j)
                s=s[:i]+"""let button=egui::Button::new("").frame(false).min_size(egui::vec2(28.0,32.0));
    let (dc_response,_) = """+s[j:k]+"""
    ui.painter().image(texture.id(),egui::Rect::from_center_size(dc_response.rect.center(),egui::Vec2::splat(20.0)),
        egui::Rect::from_min_max(egui::pos2(0.,0.),egui::pos2(1.,1.)),egui::Color32::WHITE);"""+s[k:]
                file.write_text(s)
            if file.name=='app_bar.rs' and 'dc_launcher_menu' in s:
                i=s.index('let home = {')
                j=s.index('if home.clicked() {',i)
                s=s[:i]+"""let home=ui.push_id("app_bar_home",|ui|ui.add(egui::Button::new("").frame(false).selected(no_doc).min_size(egui::vec2(28.,32.)))).inner.on_hover_text(tr("Home"));
                    let tint=ui.style().interact(&home).fg_stroke.color;
                    let c=home.rect.center();
                    let points=[(-9.,-1.),(0.,-9.),(9.,-1.),(7.,-1.),(7.,8.),(2.,8.),(2.,2.),(-2.,2.),(-2.,8.),(-7.,8.),(-7.,-1.)];
                    ui.painter().add(egui::Shape::closed_line(points.into_iter().map(|(x,y)|c+egui::vec2(x,y)).collect(),egui::Stroke::new(1.55,tint)));
                    """+s[j:]
                file.write_text(s)
            if file.name=='v016_android.rs' and 'fn handle_keys(' in s:
                i=s.index('let dialog =',s.index('fn handle_keys('))
                s=s[:i]+"""let pen=android_activity::dc_stylus_native_hover_sample()
            .or_else(||bridge.dc_stylus_hover_point().ok().flatten())
            .map(|(x,y)|egui::pos2(x,y)/ctx.pixels_per_point());
        egui::glass::menu_hover(raw,pen);
        """+s[i:]
                file.write_text(s)
            if '"Appearance"' not in s or 'egui::glass::panel_menu(ui);' not in s:continue
            pattern=r'ui\.menu_button\("(App Updates|Appearance|Stylus Wheel|Touch Shortcut Pad|About [^"]+)",\s*\|ui\|\s*\{'
            groups=[]
            for m in re.finditer(pattern,s):
                depth=1
                for b in re.finditer('[{}]',s[m.end():]):
                    depth+=1 if b[0]=='{' else -1
                    if not depth:
                        k=m.end()+b.end()
                        if s[k:k+2]==');':groups.append((m.start(),k+2,m[1]))
                        break
            print('Menu sections',file,[g[2] for g in groups])
            rank={'App Updates':0,'Appearance':1,'Stylus Wheel':2,'Touch Shortcut Pad':3}
            while groups:
                run=[groups.pop(0)]
                while groups and re.fullmatch(r'(?:\s|ui\.separator\(\);|//[^\n]*\n)*',s[run[-1][1]:groups[0][0]]):
                    run.append(groups.pop(0))
                if len(run)>1:
                    order=sorted(run,key=lambda item:rank.get(item[2],4))
                    block='\n'.join(('ui.separator();\n' if i and label!='Appearance' else '')+s[x:y] for i,(x,y,label) in enumerate(order))
                    if not groups:s=s[:run[0][0]]+block+s[run[-1][1]:]
            s=s.replace('egui::glass::panel_menu(ui);','ui.set_min_width(150.0); egui::glass::panel_menu(ui);')
            s=s.replace('ui.menu_button("Appearance",','ui.spacing_mut().interact_size.y=24.0; ui.spacing_mut().item_spacing.y=5.0; ui.menu_button("Appearance",')
            file.write_text(s)
    print('Save As glass:',saves,flush=True)
    if app in ('effectcraft','wordcraft','vectorcraft','cadcraft'):assert saves,app

AC_JAVA='    private int acDp(float value) {\n        return Math.round(value * getResources().getDisplayMetrics().density);\n    }\n    // Compact desktop-inspired dialog. Android\'s native provider picker is step two.\n    private android.graphics.drawable.GradientDrawable acShape(int fill, int stroke, int radius) {\n        android.graphics.drawable.GradientDrawable bg = new android.graphics.drawable.GradientDrawable();\n        bg.setColor(fill);\n        bg.setCornerRadius(acDp(radius));\n        bg.setStroke(acDp(1), stroke);\n        return bg;\n    }\n\n    private int acGlassMode() {\n        String base=System.getenv("XDG_CONFIG_HOME");\n        if (base==null) base=System.getenv("HOME");\n        java.io.File dir=base==null ? getFilesDir() : new java.io.File(base);\n        java.io.File pref=new java.io.File(dir,"artcraft-panel-style.v1");\n        if (!pref.exists()) return 2;\n        try(java.io.FileInputStream in=new java.io.FileInputStream(pref)){\n            int mode=in.read();\n            return mode==\'2\'?2:mode==\'1\'?1:0;\n        } catch(java.io.IOException | SecurityException ignored){return 0;}\n    }\n    private void pcWatchGlass(android.view.View target, boolean clear, android.view.Window window) {\n        target.getViewTreeObserver().addOnPreDrawListener(new android.view.ViewTreeObserver.OnPreDrawListener() {\n            final int[] xy=new int[2];\n            int x,y,width,height;\n            Runnable capture=() -> pcFormatBackdrop(target,clear,window);\n            @Override public boolean onPreDraw() {\n                target.getLocationOnScreen(xy);\n                if (width!=target.getWidth() || height!=target.getHeight() || x!=xy[0] || y!=xy[1]) {\n                    width=target.getWidth(); height=target.getHeight(); x=xy[0]; y=xy[1];\n                    target.removeCallbacks(capture);\n                    target.post(capture);\n                }\n                return true;\n            }\n        });\n    }\n\n    private android.graphics.drawable.GradientDrawable pcFormatTint(boolean clear) {\n        android.graphics.drawable.GradientDrawable tint = new android.graphics.drawable.GradientDrawable(android.graphics.drawable.GradientDrawable.Orientation.TL_BR,\n                clear ? new int[]{0x680a0a0a,0x80050505,0x72090909}\n                      : new int[]{0xbf202020,0xcc121212,0xc51a1a1a});\n        tint.setCornerRadius(acDp(12));\n        tint.setStroke(acDp(1),0x48ffffff);\n        return tint;\n    }\n\n    // Spinner owns a separate popup window. Sample the app surface once at its\n    // actual location after layout. Never include the keyboard or other apps.\n    private void pcFormatBackdrop(android.view.View list, boolean clear, android.view.Window window) {\n        if (android.os.Build.VERSION.SDK_INT < 26 || !list.isAttachedToWindow()) return;\n        final int w=list.getWidth(), h=list.getHeight();\n        if (w<=0 || h<=0) return;\n        int[] xy=new int[2], origin=new int[2];\n        list.getLocationOnScreen(xy);\n        getWindow().getDecorView().getLocationOnScreen(origin);\n        int x=xy[0]-origin[0], y=xy[1]-origin[1];\n        if (x<0 || y<0) return;\n        int step=2;\n        android.graphics.Bitmap bmp=android.graphics.Bitmap.createBitmap(Math.max(2,w/step),\n                Math.max(2,h/step),android.graphics.Bitmap.Config.ARGB_8888);\n        try {\n            android.view.PixelCopy.request(getWindow(),new android.graphics.Rect(x,y,x+w,y+h),bmp,\n                status -> {\n                    if (status!=android.view.PixelCopy.SUCCESS || !list.isAttachedToWindow()\n                            || list.getWidth()!=w || list.getHeight()!=h) return;\n                    pcSmoothBackdrop(bmp, clear, () -> {\n                        if (!list.isAttachedToWindow() || list.getWidth()!=w || list.getHeight()!=h) return;\n                        android.graphics.BitmapShader photo=new android.graphics.BitmapShader(bmp,\n                                android.graphics.Shader.TileMode.CLAMP,android.graphics.Shader.TileMode.CLAMP);\n                        android.graphics.Matrix m=new android.graphics.Matrix();\n                        m.setScale((float)w/bmp.getWidth(),(float)h/bmp.getHeight());\n                        photo.setLocalMatrix(m);\n                        float[] corners=new float[8];\n                        java.util.Arrays.fill(corners,(float)acDp(12));\n                        android.graphics.drawable.ShapeDrawable plate=new android.graphics.drawable.ShapeDrawable(\n                            new android.graphics.drawable.shapes.RoundRectShape(corners,null,null));\n                        plate.getPaint().setFilterBitmap(true);\n                        plate.getPaint().setAntiAlias(true);\n                        plate.getPaint().setShader(photo);\n                        if (android.os.Build.VERSION.SDK_INT>=33 && list.isHardwareAccelerated()) {\n                            try {\n                                android.graphics.RuntimeShader lens=new android.graphics.RuntimeShader(\n                                    "uniform shader scene; uniform float2 size; uniform float rad;"+\n                                    "half4 main(float2 p){float2 v=p-size*0.5;float2 q=abs(v)-size*0.5+rad;"+\n                                    "float2 a=max(q,float2(0.0));float d=length(a)+min(max(q.x,q.y),0.0)-rad;"+\n                                    "float2 n=length(a)>0.001?sign(v)*a/max(length(a),0.001):"+\n                                    "(q.x>q.y?float2(sign(v.x),0.0):float2(0.0,sign(v.y)));"+\n                                    "float t=clamp(-d/24.0,0.0,1.0);float k=(1.0/pow(1.0+4.0*t,2.0)-0.04)/0.96;"+\n                                    "float2 off=-n*k*min(72.0,size.x*0.28);half4 c=scene.eval(p+off);"+\n                                    "c.r=scene.eval(p+off*(1.0-0.02*k)).r;c.b=scene.eval(p+off*(1.0+0.02*k)).b;"+\n                                    "float spec=pow(abs(dot(n,float2(0.866,0.5))),4.5)*max(0.0,1.0-abs(d+1.0)/2.0);"+\n                                    "return half4(c.rgb+half3(spec*0.68),1.0);}");\n                                lens.setInputShader("scene",photo);\n                                lens.setFloatUniform("size",(float)w,(float)h);\n                                lens.setFloatUniform("rad",(float)acDp(12));\n                                plate.getPaint().setShader(lens);\n                            } catch (RuntimeException unsupported) { /* retain filtered bitmap */ }\n                        }\n                        int[] now=new int[2];\n                        list.getLocationOnScreen(now);\n                        if (now[0]!=xy[0] || now[1]!=xy[1]) return;\n                        android.graphics.drawable.LayerDrawable glass=new android.graphics.drawable.LayerDrawable(\n                            new android.graphics.drawable.Drawable[]{plate,pcFormatTint(clear)});\n                        if (window!=null) window.setBackgroundDrawable(glass);\n                        else list.setBackground(glass);\n                    });\n                },new android.os.Handler(android.os.Looper.getMainLooper()));\n        } catch (IllegalArgumentException | IllegalStateException ignored) { /* retain tint */ }\n    }\n    private android.graphics.drawable.StateListDrawable pcSaveButtons(boolean primary) {\n        android.graphics.drawable.StateListDrawable states = new android.graphics.drawable.StateListDrawable();\n        states.addState(new int[]{-android.R.attr.state_enabled},acShape(0x24000000,0x28ffffff,22));\n        states.addState(new int[]{android.R.attr.state_pressed},acShape(0x52ffffff,0xccffffff,22));\n        states.addState(new int[]{android.R.attr.state_focused},acShape(0x39ffffff,0xffffffff,22));\n        states.addState(new int[]{android.R.attr.state_hovered},acShape(0x32ffffff,0x99ffffff,22));\n        states.addState(new int[]{},acShape(primary ? 0x60474b51 : 0x38000000,\n                primary ? 0xc0ffffff : 0xc0ffffff,22));\n        return states;\n    }\n\n    // Filter the small PixelCopy buffer off the UI thread. Never blur labels or controls.\n    private static void pcSmoothBackdrop(android.graphics.Bitmap bitmap, boolean clear, Runnable apply) {\n        android.os.AsyncTask.THREAD_POOL_EXECUTOR.execute(() -> {\n            int w=bitmap.getWidth(), h=bitmap.getHeight(), radius=clear ? 6 : 9;\n            int[] pixels=new int[w*h], scratch=new int[w*h];\n            bitmap.getPixels(pixels,0,w,0,0,w,h);\n            for (int i=0;i<3;i++) {\n                pcBlurRows(pixels,scratch,w,h,radius);\n                pcBlurRows(scratch,pixels,h,w,radius);\n            }\n            bitmap.setPixels(pixels,0,w,0,0,w,h);\n            new android.os.Handler(android.os.Looper.getMainLooper()).post(apply);\n        });\n    }\n\n    // Transpose on write, so the next pass filters the other axis.\n    private static void pcBlurRows(int[] src,int[] dst,int width,int height,int radius) {\n        int count=2*radius+1;\n        for (int y=0;y<height;y++) {\n            int base=y*width, r=0, g=0, b=0;\n            for (int x=-radius;x<width+radius;x++) {\n                int add=src[base+Math.max(0,Math.min(width-1,x))];\n                r+=(add>>>16)&255;\n                g+=(add>>>8)&255;\n                b+=add&255;\n                if (x<radius) continue;\n                dst[(x-radius)*height+y]=0xff000000 | (((r+radius)/count)<<16)\n                        | (((g+radius)/count)<<8) | ((b+radius)/count);\n                int sub=src[base+Math.max(0,x-2*radius)];\n                r-=(sub>>>16)&255;\n                g-=(sub>>>8)&255;\n                b-=sub&255;\n            }\n        }\n    }\n    private void pcShowFormats(android.widget.Spinner anchor, String[] labels, boolean clear) {\n        if (!anchor.isAttachedToWindow()) return;\n        android.widget.ScrollView scroll=new android.widget.ScrollView(this);\n        scroll.setBackground(pcFormatTint(false));\n        scroll.setOutlineProvider(new ViewOutlineProviderForFormats());\n        scroll.setClipToOutline(true);\n        scroll.setOverScrollMode(android.view.View.OVER_SCROLL_NEVER);\n        android.widget.LinearLayout rows=new android.widget.LinearLayout(this);\n        rows.setOrientation(android.widget.LinearLayout.VERTICAL);\n        rows.setPadding(0,acDp(4),0,acDp(4));\n        scroll.addView(rows);\n        android.graphics.Rect visible=new android.graphics.Rect();\n        anchor.getWindowVisibleDisplayFrame(visible);\n        int[] loc=new int[2];\n        anchor.getLocationOnScreen(loc);\n        int room=Math.max(visible.bottom-loc[1]-anchor.getHeight(),loc[1]-visible.top);\n        int height=Math.min(acDp(8+48*Math.min(7,labels.length)),Math.max(acDp(48),room-acDp(6)));\n        android.widget.PopupWindow popup=new android.widget.PopupWindow(scroll,anchor.getWidth(),height,true);\n        popup.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(android.graphics.Color.TRANSPARENT));\n        popup.setOutsideTouchable(true);\n        popup.setElevation(acDp(8));\n        popup.setInputMethodMode(android.widget.PopupWindow.INPUT_METHOD_NEEDED);\n        int current=Math.max(0,anchor.getSelectedItemPosition());\n        for (int i=0;i<labels.length;i++) {\n            final int index=i;\n            android.widget.TextView row=new android.widget.TextView(this);\n            row.setSingleLine(true);\n            row.setEllipsize(android.text.TextUtils.TruncateAt.END);\n            row.setTextSize(16);\n            row.setGravity(android.view.Gravity.CENTER_VERTICAL);\n            row.setFocusable(true);\n            row.setSelected(i==current);\n            if (android.os.Build.VERSION.SDK_INT>=26) row.setDefaultFocusHighlightEnabled(false);\n            pcFormatRow(row,i==current,labels[i]);\n            row.setOnClickListener(v -> { anchor.setSelection(index); popup.dismiss(); });\n            row.setOnKeyListener((v,key,event) -> {\n                if (key!=android.view.KeyEvent.KEYCODE_ESCAPE) return false;\n                if (event.getAction()==android.view.KeyEvent.ACTION_UP) popup.dismiss();\n                return true;\n            });\n            rows.addView(row,new android.widget.LinearLayout.LayoutParams(android.widget.LinearLayout.LayoutParams.MATCH_PARENT,acDp(48)));\n        }\n        android.view.View.OnAttachStateChangeListener listener=new android.view.View.OnAttachStateChangeListener() {\n            public void onViewAttachedToWindow(android.view.View v) {}\n            public void onViewDetachedFromWindow(android.view.View v) { popup.dismiss(); }\n        };\n        anchor.addOnAttachStateChangeListener(listener);\n        popup.setOnDismissListener(() -> anchor.removeOnAttachStateChangeListener(listener));\n        pcWatchGlass(scroll,clear,null);\n        popup.showAsDropDown(anchor);\n        scroll.post(() -> {\n            if (!popup.isShowing()) return;\n            android.view.View chosen=rows.getChildAt(current);\n            if (!scroll.isInTouchMode()) chosen.requestFocus();\n            scroll.scrollTo(0,Math.max(0,chosen.getTop()-(scroll.getHeight()-chosen.getHeight())/2));\n        });\n    }\n\n    private final class ViewOutlineProviderForFormats extends android.view.ViewOutlineProvider {\n        @Override public void getOutline(android.view.View v,android.graphics.Outline outline) {\n            outline.setRoundRect(0,0,v.getWidth(),v.getHeight(),acDp(12));\n        }\n    }\n\n    private android.graphics.drawable.Drawable pcMenuHighlight(int fill, int edge) {\n        return new android.graphics.drawable.InsetDrawable(\n                acShape(fill,edge,7),acDp(5),acDp(2),acDp(5),acDp(2));\n    }\n\n    private void pcFormatRow(android.widget.TextView item, boolean chosen, String label) {\n        android.graphics.drawable.StateListDrawable states = new android.graphics.drawable.StateListDrawable();\n        for (int state : new int[]{android.R.attr.state_pressed,android.R.attr.state_hovered,\n                android.R.attr.state_focused}) {\n            states.addState(new int[]{state}, pcMenuHighlight(\n                    state == android.R.attr.state_pressed ? 0x52ffffff : 0x32ffffff,0x66ffffff));\n        }\n        states.addState(new int[]{},pcMenuHighlight(chosen ? 0x46585960 : 0,chosen ? 0x86ffffff : 0));\n        item.setBackgroundTintList(null);\n        item.setBackground(states);\n        if (item instanceof android.widget.CheckedTextView)\n            ((android.widget.CheckedTextView)item).setCheckMarkDrawable(null);\n        android.text.SpannableString row = new android.text.SpannableString("✓  " + label);\n        if (!chosen) row.setSpan(new android.text.style.ForegroundColorSpan(android.graphics.Color.TRANSPARENT),\n                0,1,android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);\n        item.setText(row);\n        item.setContentDescription(label);\n        item.setTextColor(android.graphics.Color.WHITE);\n        item.setPadding(acDp(15),acDp(10),acDp(12),acDp(10));\n    }\n\n    private void acSurface(android.view.View v, boolean dark) {\n        int ink=dark?0xffffffff:0xff141416;\n        int edge=dark?0x66ffffff:0x66000000;\n        if(v instanceof android.widget.TextView) {\n            android.widget.TextView t=(android.widget.TextView)v;\n            t.setTextColor(ink);\n            if(t instanceof android.widget.EditText) {\n                t.setBackgroundTintList(null);\n                t.setBackground(acShape(dark?0x46000000:0x76ffffff,edge,9));\n            } else if(t instanceof android.widget.Button || "Choose location".contentEquals(t.getText()) || "Cancel".contentEquals(t.getText())) {\n                t.setBackgroundTintList(null);\n                t.setBackground(pcSaveButtons(!"Cancel".equalsIgnoreCase(t.getText().toString())));\n                t.setTextColor(0xffffffff);\n            }\n        } else if(v instanceof android.widget.Spinner) {\n            android.widget.Spinner sp=(android.widget.Spinner)v;\n            sp.setBackgroundTintList(null);\n            sp.setBackground(acShape(dark?0x46000000:0x76ffffff,edge,9));\n            if(sp.getSelectedView() instanceof android.widget.TextView)\n                ((android.widget.TextView)sp.getSelectedView()).setTextColor(ink);\n        } else if(v instanceof android.view.ViewGroup) {\n            android.view.ViewGroup group=(android.view.ViewGroup)v;\n            if(group instanceof android.widget.LinearLayout || group instanceof android.widget.ScrollView) group.setBackground(null);\n            for(int n=0;n<group.getChildCount();n++) acSurface(group.getChildAt(n),dark);\n        }\n    }\n    private void acSaveWindow(android.app.Dialog d) {\n        int mode=acGlassMode();\n        if(mode==0 || d.getWindow()==null)return;\n        android.view.Window w=d.getWindow();\n        android.view.View root=w.getDecorView();\n        android.view.View body=w.findViewById(android.R.id.content);\n        if(body==null)return;\n        acSurface(body,true);\n        w.setDimAmount(0.34f);\n        w.setBackgroundDrawable(pcFormatTint(false));\n        pcWatchGlass(root,mode==2,w);\n    }\n'
AC_PREVIEW='        android.widget.TextView preview=new android.widget.TextView(this);\n        preview.setTextSize(13);\n        preview.setTextColor(fg);\n        preview.setPadding(0,ecDp(8),0,0);\n        body.addView(preview);\n        Runnable refreshName=()->{\n            String raw=filename.getText().toString().trim();\n            String suffix=ecProjectExtension(raw);\n            if(!suffix.isEmpty())raw=raw.substring(0,raw.length()-suffix.length()).trim();\n            preview.setText(raw.isEmpty() ? "Enter a file name" : "File to save: "+raw+(formats.getSelectedItemPosition()==1?".ecprojx":".ecproj"));\n        };\n        formats.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener(){\n            public void onItemSelected(android.widget.AdapterView<?> p,android.view.View v,int i,long n){refreshName.run();}\n            public void onNothingSelected(android.widget.AdapterView<?> p){refreshName.run();}\n        });\n        filename.addTextChangedListener(new android.text.TextWatcher(){\n            public void beforeTextChanged(CharSequence v,int i,int n,int c){}\n            public void onTextChanged(CharSequence v,int i,int n,int c){refreshName.run();}\n            public void afterTextChanged(android.text.Editable v){}\n        });\n        refreshName.run();\n'

if __name__=='__main__':stage(Path(sys.argv[1]).resolve(),sys.argv[2])


