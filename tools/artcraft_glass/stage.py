"""Install only in a disposable ArtCraft builder, after vendor/Android patches."""
import re, sys, shutil, subprocess, tomllib
from pathlib import Path
import renderer
from renderer import once
HERE=Path(__file__).resolve().parent
PINS=["c81dc5608eb54a4c3ab3894ac1bc4401a1c1befe"]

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
    white='Color32::from_black_alpha(25)'
    ink='Color32::from_gray(242)'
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
            s=once(s,'let fill = if selection == Some(i) { pink }','let fill = if selection == Some(i) { pink } else if glass { Color32::from_white_alpha(self.alpha()/3) }')
            s=once(s,'Self::wheel_icon(&p, icon, ITEMS[self.slots[i]].1);','let ink=if glass && selection!=Some(i){'+ink+'} else {Color32::WHITE}; Self::wheel_icon(&p,icon,ITEMS[self.slots[i]].1,ink);')
            s=once(s,'(radius * 0.088).max(10.0)), Color32::WHITE);','(radius * 0.088).max(10.0)), ink);')
        i=s.index('fn paint_icon(' if word else 'fn wheel_icon(')
        j=s.index('pub fn paint(' if word else 'fn draw(',i)
        s=s[:i]+s[i:j].replace(') {',', ink:Color32) {',1).replace('Color32::WHITE','ink')+s[j:]
    elif app=='cadcraft':
        s=wrap(s,'// Identical compact 12-layer','let sector =','painter,center,radius')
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
    return s

def stage(root,app):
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
        src=root.parent.parent.parent/'egui-source'
        assert subprocess.check_output(['git','-C',str(src),'rev-parse','HEAD'],text=True).strip()==pin
        shutil.copytree(src,egui,ignore=shutil.ignore_patterns('.git'))
        # Keep app-specific Android JNI, IME and pointer edits in the local workspace.
        vendor=root/'vendor/egui-winit'
        if 'vendor/egui-winit' in s and (vendor/'src').exists() and app not in ('effectcraft','photocraft','pdfcraft'):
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
if __name__=='__main__':stage(Path(sys.argv[1]).resolve(),sys.argv[2])

