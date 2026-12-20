"""Install only in a disposable ArtCraft builder, after vendor/Android patches."""
import re, sys, shutil, subprocess, tomllib
from pathlib import Path
import renderer
from renderer import once
HERE=Path(__file__).resolve().parent
PINS=["b9770908e0f304896f9658d239a7b29cf8af1564","6d518fc799681571963842f95b55a6b68431b15a","c4550042e06a4bb43b2c453464b21e247e295dff","f5025284445ea19c35f746d96fc0b75468b3f560","6efc317490d9aaac118cd7a2bc9471b0a2eca96d"]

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
        let style=if lens {ctx.style_of(crate::Theme::Light)} else {ctx.global_style()};''')
    a='        let window_title_frame = title_frame.unwrap_or(window_frame);'
    s=once(s,a,'''        let window_frame=crate::glass::frame(ctx,window_frame,wheel,18);
        let window_title_frame=if lens {window_frame} else {title_frame.unwrap_or(window_frame)};''')
    a='        let mut area_content_ui = area.content_ui(ctx);'
    w.write_text(once(s,a,a+'\n        if lens {crate::glass::light_visuals(&mut area_content_ui);}'))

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
        subprocess.run(['git','init','-q',str(egui)],check=True)
        def git(*args):return subprocess.check_output(['git','-C',str(egui),*args],text=True).strip()
        git('fetch','--depth=1','https://github.com/storytold/egui.git',pin)
        git('checkout','--detach','FETCH_HEAD')
        assert git('rev-parse','HEAD')==pin
        # Keep app-specific Android JNI, IME and pointer edits in the local workspace.
        vendor=root/'vendor/egui-winit'
        if 'vendor/egui-winit' in s and (vendor/'src').exists() and app not in ('effectcraft','photocraft','pdfcraft'):
            dest=egui/'crates/egui-winit'
            pinned=(dest/'src/lib.rs').read_text()
            start=pinned.index('/// The inner size and outer position of a window in physical pixels')
            stop=pinned.index('#[cfg(test)]\nmod recreated_window_bounds_tests',start)
            geometry=pinned[start:stop]
            assert 'pub struct RecreatedWindowBounds' in geometry
            shutil.rmtree(dest/'src')
            shutil.copytree(vendor/'src',dest/'src')
            # Android has no desktop tool-window flag. Preserve the JNI bridge.
            bridge_src=dest/'src/lib.rs'
            data=bridge_src.read_text()+'\n'+geometry+"""
/// Android does not consume desktop launch notification tokens.
pub fn create_winit_window_attributes_with_startup_notify(
    ctx: &egui::Context, builder: ViewportBuilder, _startup_notify: bool,
) -> winit::window::WindowAttributes {
    create_winit_window_attributes(ctx,builder)
}
"""
            bridge_src.write_text(once(data,'    } = viewport_builder;', '        tool_window: _,\n    } = viewport_builder;'))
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
    # No Android wheel in these two apps. Keep the selector accessible from About.
    count=0
    for path in (root/'crates/ui-egui/src').rglob('*.rs'):
        src=path.read_text()
        marker='ui.add(egui::Label::new(egui::RichText::new("You are using an unofficial android port'
        if marker in src:
            src=src.replace(marker,'egui::glass::panel_menu(ui);\n                '+marker,1)
            path.write_text(src)
            count+=1
    assert count==1, ('About UI anchor',count)
    print('Clear Glass active with About appearance controls',app)
if __name__=='__main__':stage(Path(sys.argv[1]).resolve(),sys.argv[2])
