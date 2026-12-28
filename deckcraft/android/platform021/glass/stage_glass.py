"""Install only in a disposable ArtCraft builder, after vendor/Android patches."""
import re, sys, shutil, subprocess, tomllib
from pathlib import Path
import renderer
from renderer import once
HERE=Path(__file__).resolve().parent
PINS=["07c20531f89717e461c0f387dd1f9649553f9321"]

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

def stage(root,app):
    m=root/'Cargo.toml'
    s=m.read_text()
    pins=set(re.findall(r'storytold/egui.git"[^\n]*rev = "([a-f0-9]{40})"',s))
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
    if 'vendor/egui-winit' in s and (vendor/'src').exists():
        dest=egui/'crates/egui-winit'
        shutil.rmtree(dest/'src')
        shutil.copytree(vendor/'src',dest/'src')
        cfg=dest/'Cargo.toml'
        if 'ndk-context' in (vendor/'Cargo.toml').read_text() and 'ndk-context' not in cfg.read_text():
            with cfg.open('a') as out:
                print("""
[target.'cfg(target_os = "android")'.dependencies]
jni = "0.22.4"
ndk-context = "0.1.1"
android-activity = {version="0.6.1",features=["game-activity"]}""",file=out)
        tomllib.loads(cfg.read_text())
        s=s.replace('path = "vendor/egui-winit"','path = "../artcraft-glass-egui/crates/egui-winit"')
    renderer.stage(egui)
    windows(egui)
    names=set()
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
    pin='c7f3ca30aba60683533097983e3a3a18eace6348'
    # Keep Cargo's original pinned graph, including its vendored PDF crates.
    # Stage the Android surface in the disposable runner's resolved checkout.
    import os
    subprocess.run(["cargo","metadata","--filter-platform","aarch64-linux-android","--format-version","1"],cwd=root,stdout=subprocess.DEVNULL,check=True)
    home=Path(os.environ.get("CARGO_HOME",Path.home()/".cargo"))
    [shared]=(home/"git/checkouts").glob("craft-libs-*/"+pin[:7]+"*")
    assert subprocess.check_output(["git","-C",str(shared),"rev-parse","HEAD"],text=True).strip()==pin
    p=shared/'crates/ui-contract/src/primitives/surface.rs'
    hook='        let mut shapes = Surface::shapes(&surface_style(tokens, kind), None, rect, Corners::All, direction, self.painter.pixels_per_point());'
    p.write_text(once(p.read_text(),hook,'''        if matches!(kind,SurfaceKind::Popup | SurfaceKind::Dialog)
            && egui::glass::panel_active(self.painter.ctx()) {
            let dark=surface_style(tokens,kind).fill.g()<128;
            self.painter.set(self.slot,egui::glass::surface(rect,false,dark));
            return;
        }
'''+hook))

    # Keep the host's top-modal mnemonic routing and Cmd+D. Prefix the resolved labels
    # before it assigns letters so the displayed keys work in all UI languages.
    dialogs=shared/'crates/ui-panels/src/dialog'
    p=dialogs/'prompt.rs'
    p.write_text(once(p.read_text(),'impl Reply {','''impl Reply {
    pub(super) fn hint(mut self, env: &Env, key: char) -> Self {
        self.label=Label::from(format!("({key}) {}",env.view().resolve(&self.label).as_str()));
        self
    }'''))
    p=dialogs/'unsaved.rs'
    p.write_text(once(p.read_text(),'let replies: Vec<Reply> = replies.into_iter().map(|(_, reply)| reply).collect();','''let replies: Vec<Reply> = replies.into_iter().map(|(answer,reply)| {
            if self.scope==CloseScope::Revert {return reply;}
            reply.hint(&env,match answer {CloseAnswer::DontSave=>'D',CloseAnswer::Cancel=>'C',CloseAnswer::Save=>'S'})
        }).collect();'''))

stage(Path("builder/source/deckcraft").resolve(),"deckcraft")
