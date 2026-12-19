"""Disposable PhotoCraft worktree only. Use the same egui revision as the release."""
from pathlib import Path
import re, subprocess, tomllib
here = Path(__file__).resolve().parent
up = Path('source/photocraft')
fork = Path('source/pc-egui')
rev = 'c4550042e06a4bb43b2c453464b21e247e295dff'
def run(*cmd):
    subprocess.run(cmd,check=True)
def edit(s, a, b, n=1):
    assert s.count(a)==n, (a,s.count(a))
    return s.replace(a,b)

if __name__ == '__main__':
    run('git','init','-q',str(fork))
    run('git','-C',str(fork),'fetch','--depth=1','https://github.com/storytold/egui.git',rev)
    run('git','-C',str(fork),'checkout','-q','--detach',rev)
    manifest = up/'Cargo.toml'
    src = manifest.read_text()
    packages = {tomllib.loads(p.read_text())['package']['name']:p.parent for p in (fork/'crates').glob('*/Cargo.toml') if 'package' in tomllib.loads(p.read_text())}
    for name,spec in tomllib.loads(src)['patch']['crates-io'].items():
        if spec.get('rev')==rev:
            src = edit(src, name+' = { git = "https://github.com/storytold/egui.git", rev = "'+rev+'" }',
                       name+' = { path = "'+str(packages[name].resolve())+'" }')
    assert rev not in src
    manifest.write_text(src)

eg = fork/'crates/egui/src'
gpu = fork/'crates/egui-wgpu/src'
p = eg/'layers.rs'
s = p.read_text()
s = edit(s,'all_shapes.append(&mut list.0);','pc_style_layer(order, &mut list.0);\n                    all_shapes.append(&mut list.0);',2)
s += (here/'surfaces.rs').read_text()
p.write_text(s)
p = eg/'context.rs'
s = edit(p.read_text(),'let shapes = viewport\n            .graphics','let mut shapes = viewport\n            .graphics')
anchor = '.drain(self.memory.areas().order(), &self.memory.to_global);'
s = edit(s,anchor,anchor+'\n        crate::layers::pc_composite(&mut shapes, viewport.input.viewport_rect());')
p.write_text(s)

p = gpu/'renderer.rs'
s = p.read_text()
start = s.index('    pub fn render(')
end = s.index('        profiling::function_scope!();',start)
sig = s[start:end]
s = s[:end]+'''        self.pc_range(render_pass, paint_jobs, screen_descriptor, 0);
    }

    pub(crate) fn pc_bind(&mut self, device: &wgpu::Device, view: &wgpu::TextureView) {
        let id = self.register_native_texture(device, view, wgpu::FilterMode::Linear);
        if let Some(t) = self.textures.remove(&id) {
            self.textures.insert(epaint::TextureId::User(u64::MAX-42), t);
        }
    }

'''+sig.replace('pub fn render(', 'pub(crate) fn pc_range(').replace('    ) {','        skip: usize,\n    ) {')+s[end:]
for k in ['index','vertex']:
    a = 'self.'+k+'_buffer.slices.iter()'
    s = edit(s,a,a+'.skip(skip)')
p.write_text(s)

p = gpu/'winit.rs'
s = edit(p.read_text(),'    screen_capture_state: Option<CaptureState>,','    pc_target: Option<wgpu::Texture>,\n    screen_capture_state: Option<CaptureState>,')
s = edit(s,'            screen_capture_state: None,','            pc_target: None,\n            screen_capture_state: None,')
anchor = '        let user_cmd_bufs = {'
s = edit(s,anchor,'''        let cut = clipped_primitives.iter().position(|job| matches!(&job.primitive,
            epaint::Primitive::Mesh(m) if m.texture_id == epaint::TextureId::User(u64::MAX-42)));
        let pc_view = cut.map(|_| {
            let [width,height] = screen_descriptor.size_in_pixels;
            let size = wgpu::Extent3d {width,height,depth_or_array_layers:1};
            let format = render_state.target_format;
            if self.pc_target.as_ref().is_none_or(|t| t.size()!=size || t.format()!=format) {
                self.pc_target = Some(render_state.device.create_texture(&wgpu::TextureDescriptor {
                    label: Some("pc_glass_optics"), size, format, mip_level_count:1, sample_count:1,
                    dimension:wgpu::TextureDimension::D2,
                    usage:wgpu::TextureUsages::TEXTURE_BINDING | wgpu::TextureUsages::RENDER_ATTACHMENT,
                    view_formats:&[],
                }));
            }
            let view = self.pc_target.as_ref().unwrap().create_view(&Default::default());
            render_state.renderer.write().pc_bind(&render_state.device,&view);
            view
        });
'''+anchor)
start = s.index('            let render_pass = encoder.begin_render_pass',s.index('let target_view = target_texture'))
end = s.index('            if capture && let Some(capture_state)',start)
block = s[start:end]
assert block.count('renderer.render(')==1
# Draw each callback exactly once. Prefix goes to an offscreen render attachment.
pre = block.replace('clipped_primitives,','&clipped_primitives[..split],')
post = block.replace('renderer.render(', 'renderer.pc_range(').replace('clipped_primitives,','&clipped_primitives[split..],').replace('&screen_descriptor,','&screen_descriptor,\n                skip,')
s = s[:start]+'''            let split = cut.unwrap_or(0);
            let skip = clipped_primitives[..split].iter().filter(|job|
                matches!(&job.primitive,epaint::Primitive::Mesh(_))).count();
            if let Some(back) = pc_view.as_ref() {
                let (view,resolve_target) = if resolve_target.is_some() { (view,Some(back)) } else { (back,None) };
'''+pre+'            }\n'+post+s[end:]
p.write_text(s)
p = gpu/'egui.wgsl'
s = p.read_text()
for mode in ('linear','gamma'):
    a = 'fn fs_main_'+mode+'_framebuffer(in: VertexOutput) -> @location(0) vec4<f32> {'
    i = s.index(a)
    j = s.index('    var out_color_gamma',i)
    s = s[:j]+'''    let deriv = fwidth(in.tex_coord);
    if in.tex_coord.x < -28.0 && in.tex_coord.x >= -36.01 {
        return pc_glass_optics(in, '''+('true' if mode=='linear' else 'false')+''', deriv);
    }
'''+s[j:]
    if mode in ('linear','gamma'):
        a = '    let deriv = fwidth(in.tex_coord);'
        s = s[:i]+s[i:].replace(a,a+'''
    if in.tex_coord.x > 39.99 && in.tex_coord.x <= 41.01 {
        return textureSampleLevel(r_tex_color,r_tex_sampler,in.tex_coord-vec2<f32>(40.0,0.0),0.0);
    }''',1)
p.write_text(s+(here/'optics.wgsl').read_text())

if __name__ == '__main__':
    wheel = Path('adapters/photocraft/src/stylus_wheel.rs')
    s = wheel.read_text()
    i = s.index('painter.circle_filled(c, R * scale,')
    j = s.index('for i in 0..8 {',i)
    s = s[:i]+'''let mut disk = egui::epaint::Mesh::with_texture(egui::TextureId::User(u64::MAX-42));
                let band = if dark { -36.0 } else { -38.0 };
                disk.add_rect_with_uv(egui::Rect::from_center_size(c,vec2(2.0*R*scale,2.0*R*scale)),
                    egui::Rect::from_min_max(egui::pos2(band,0.0),egui::pos2(band+1.0,1.0)),
                    Color32::from_white_alpha((255.0*self.opacity_percent/100.0) as u8));
                painter.add(Shape::mesh(disk));
                '''+s[j:]
    s = edit(s,'} else { normal }.gamma_multiply(self.opacity_percent / 100.0);',
                '} else { normal }.gamma_multiply((if active {0.78} else if i%2==0 {0.10} else {0.21}) * self.opacity_percent / 100.0);')
    wheel.write_text(s)
    bar = up/'crates/ui-egui/src/menus/bar.rs'
    s = bar.read_text()
    anchor = '    MenuBarUi::new(&model.bar)'
    s = edit(s,anchor,'''    // Preserve the reserved dock and existing title positions.
    let bounds = ui.available_rect_before_wrap();
    let h = ui.spacing().interact_size.y.min(bounds.height());
    if bounds.is_finite() && bounds.width() > 1.0 && h > 0.0 {
        let strip = egui::Rect::from_min_size(bounds.min,egui::vec2(bounds.width(),h));
        let ink = if ui.visuals().dark_mode {egui::Color32::from_white_alpha(14)}
                  else {egui::Color32::from_black_alpha(10)};
        ui.painter().rect_filled(strip,5.0,ink);
        ui.painter().hline(strip.x_range(),strip.bottom(),egui::Stroke::new(0.75,ink));
    }
'''+anchor)
    bar.write_text(s)
    run('git','-C',str(fork),'diff','--stat')
    print('Glass surfaces, wheel and WGPU renderer staged')
