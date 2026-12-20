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
    # Patch the exact framework checkout, including its internal path dependencies.
    shared = Path('source/pc-craft')
    pin = '5645472602bd6021c93542c3706c83d58ee1795d'
    run('git','init','-q',str(shared))
    run('git','-C',str(shared),'fetch','--depth=1','https://github.com/storytold/craft-libs',pin)
    run('git','-C',str(shared),'checkout','-q','--detach',pin)
    needed = {pkg['name'] for pkg in tomllib.loads((up/'Cargo.lock').read_text())['package']
              if pkg.get('source','').startswith('git+https://github.com/storytold/craft-libs?rev='+pin)}
    src += '\n[patch."https://github.com/storytold/craft-libs"]\n'
    for cargo in sorted((shared/'crates').glob('*/Cargo.toml')):
        name = tomllib.loads(cargo.read_text()).get('package',{}).get('name')
        if name in needed:
            src += f'{name} = {{ path = "{cargo.parent.resolve()}" }}\n'
            needed.remove(name)
    assert 'craft-ui-contract' not in needed and 'craft-ui-contract = { path' in src
    manifest.write_text(src)
    p = shared/'crates/ui-contract/src/primitives/surface.rs'
    hook = '        let mut shapes = Surface::shapes(&surface_style(tokens, kind), None, rect, Corners::All, direction, self.painter.pixels_per_point());'
    p.write_text(edit(p.read_text(),hook,'''        // Keep the same material while scrolling, at rest and during submenu transitions.
        if matches!(kind, SurfaceKind::Popup | SurfaceKind::Dialog) && egui::layers::pc_glass_enabled() {
            let fill = surface_style(tokens,kind).fill;
            let shape = if matches!(kind, SurfaceKind::Dialog) {
                egui::layers::pc_dialog(rect,fill.g() < 128,&self.painter)
            } else {
                egui::layers::pc_popup(rect,fill.g() < 128,&self.painter)
            };
            if self.painter.ctx().data(|d| d.get_temp::<bool>(egui::Id::new("pc_layer_style_form")).unwrap_or(false)) {
                egui::layers::pc_style_controls(&self.painter,self.slot,fill.g()<128,matches!(kind,SurfaceKind::Popup));
            }
            self.painter.set(self.slot,shape);
            return;
        }
'''+hook))
    host=shared/'crates/imaging/src/ui/layer_style/hosted.rs'
    a='        let shown = FormDialog::new(label.clone(), Bind::bound(&mut *draft))'
    code=edit(host.read_text(),a,'''        let pc_key = egui::Id::new("pc_layer_style_form");
        ui.ctx().data_mut(|d| d.insert_temp(pc_key,true));
'''+a)
    anchor='        // `picked` is this pass'
    host.write_text(edit(code,anchor,'        ui.ctx().data_mut(|d| { d.remove::<bool>(pc_key); });\n'+anchor))
    print('Bound Liquid Glass to shared popup and dialog backgrounds')

eg = fork/'crates/egui/src'
gpu = fork/'crates/egui-wgpu/src'
p = eg/'layers.rs'
s = p.read_text()
s += (here/'surfaces.rs').read_text()
p.write_text(s)
p = eg/'containers/popup.rs'
s = edit(p.read_text(),'            let inner = frame.show(ui, content).inner;','''            let inner = if matches!(kind, PopupKind::Menu | PopupKind::Popup) && frame.fill.a() != 0 && crate::layers::pc_glass_enabled() {
                let slot = ui.painter().add(crate::Shape::Noop);
                let mut clear = frame;
                clear.fill = crate::Color32::TRANSPARENT;
                clear.shadow = Default::default();
                clear.stroke.color = crate::Color32::TRANSPARENT;
                let shown = clear.show(ui,content);
                let bounds = shown.response.rect - clear.outer_margin;
                ui.painter().set(slot,crate::layers::pc_popup(bounds,ui.visuals().dark_mode,ui.painter()));
                shown.inner
            } else { frame.show(ui,content).inner };''')
p.write_text(s)
# egui::Window hosts the wheel settings, pad settings and other floating tools.
# Reserve the material before controls, using the final drag/resize bounds.
p = eg/'containers/window.rs'
anchor = '            let outer_response = window_frame.show(&mut area_content_ui, |ui| {'
s = edit(p.read_text(),anchor,'''            let mut pc_frame = window_frame;
            let pc_slot = if crate::layers::pc_glass_enabled() && window_frame.fill.a() != 0 {
                pc_frame.fill = crate::Color32::TRANSPARENT;
                pc_frame.stroke.color = crate::Color32::TRANSPARENT;
                pc_frame.shadow = Default::default();
                Some(area_content_ui.painter().add(crate::Shape::Noop))
            } else { None };
            let outer_response = pc_frame.show(&mut area_content_ui, |ui| {''')
anchor = '            let outer_rect = outer_response.response.rect;'
s = edit(s,anchor,anchor+'''
            if let Some(slot) = pc_slot {
                let rect = outer_rect - window_frame.outer_margin;
                area_content_ui.painter().set(slot,crate::layers::pc_dialog(rect, window_frame.fill.g() < 128,area_content_ui.painter()));
            }''')
anchor = '        if expanded {\n            header_frame.corner_radius.sw = 0;'
s = edit(s,anchor,'''        if crate::layers::pc_glass_enabled() && frame.fill.a() != 0 {
            header_frame.fill = if frame.fill.g() < 128 {
                crate::Color32::from_white_alpha(if active {22} else {10})
            } else { crate::Color32::from_black_alpha(if active {18} else {8}) };
            header_frame.stroke.color = crate::Color32::TRANSPARENT;
        }
'''+anchor)
p.write_text(s)

p = gpu/'renderer.rs'
s = p.read_text()
start = s.index('    pub fn render(')
end = s.index('        profiling::function_scope!();',start)
sig = s[start:end]
s = s[:end]+'''        self.pc_range(render_pass, paint_jobs, screen_descriptor, 0);
    }

    pub(crate) fn pc_bind(&mut self, device: &wgpu::Device, view: &wgpu::TextureView) {
        let sampler = device.create_sampler(&wgpu::SamplerDescriptor {
            mag_filter: wgpu::FilterMode::Linear, min_filter: wgpu::FilterMode::Linear,
            ..Default::default()
        });
        let flags = device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
            label:Some("pc_glass_optics"), contents:bytemuck::bytes_of(&[0u32,1,0,0]),
            usage:wgpu::BufferUsages::UNIFORM,
        });
        let bind_group = device.create_bind_group(&wgpu::BindGroupDescriptor {
            label:Some("pc_glass_optics"), layout:&self.texture_bind_group_layout,
            entries:&[
                wgpu::BindGroupEntry {binding:0,resource:wgpu::BindingResource::TextureView(view)},
                wgpu::BindGroupEntry {binding:1,resource:wgpu::BindingResource::Sampler(&sampler)},
                wgpu::BindGroupEntry {binding:2,resource:flags.as_entire_binding()},
            ],
        });
        self.textures.insert(epaint::TextureId::User(u64::MAX-42), Texture {
            texture:None,bind_group,options:None,
        });
    }

'''+sig.replace('pub fn render(', 'pub(crate) fn pc_range(').replace('    ) {','        skip: usize,\n    ) {')+s[end:]
for k in ['index','vertex']:
    a = 'self.'+k+'_buffer.slices.iter()'
    s = edit(s,a,a+'.skip(skip)')
# Build the workspace copy after tessellation. It must never inherit popup
# clipping, opacity, transforms, or egui's visibility culling.
start = s.index('    pub fn update_buffers(')
end = s.index('        profiling::function_scope!();',start)
sig = s[start:end]
s = s[:end]+'''        self.pc_upload(device,queue,encoder,paint_jobs,screen_descriptor,&[])
    }

'''+sig.replace('pub fn update_buffers(', 'pub(crate) fn pc_upload(').replace('    ) -> Vec','        restore: &[epaint::ClippedPrimitive],\n    ) -> Vec')+s[end:]
s = edit(s,'paint_jobs.iter().fold((0, 0)', 'paint_jobs.iter().chain(restore).fold((0, 0)')
s = edit(s,'} in paint_jobs {','} in paint_jobs.iter().chain(restore) {',2)
p.write_text(s)

p = gpu/'winit.rs'
s = edit(p.read_text(),'    screen_capture_state: Option<CaptureState>,','    pc_target: Option<wgpu::Texture>,\n    pc_pyramid: Option<PcPyramid>,\n    screen_capture_state: Option<CaptureState>,')
s = edit(s,'            screen_capture_state: None,','            pc_target: None,\n            pc_pyramid: None,\n            screen_capture_state: None,')
anchor = '        let user_cmd_bufs = {'
s = edit(s,anchor,'''        let cut = clipped_primitives.iter().position(|job| matches!(&job.primitive,
            epaint::Primitive::Mesh(m) if m.texture_id == epaint::TextureId::User(u64::MAX-42)));
        let need_blur = cut.is_some_and(|start| clipped_primitives[start..].iter().any(|job| matches!(&job.primitive,\n            epaint::Primitive::Mesh(m) if m.texture_id == epaint::TextureId::User(u64::MAX-42) && m.vertices.iter().any(|v| v.uv.x > -38.5))));
        let pc_view = cut.map(|_| {
            let [width,height] = screen_descriptor.size_in_pixels;
            let size = wgpu::Extent3d {width,height,depth_or_array_layers:1};
            let format = render_state.target_format;
            if self.pc_target.as_ref().is_none_or(|t| t.size()!=size || t.format()!=format) {
                self.pc_target = Some(render_state.device.create_texture(&wgpu::TextureDescriptor {
                    label: Some("pc_glass_optics"), size, format, mip_level_count:if width.max(height) >= 8 {4} else {1}, sample_count:1,
                    dimension:wgpu::TextureDimension::D2,
                    usage:wgpu::TextureUsages::TEXTURE_BINDING | wgpu::TextureUsages::RENDER_ATTACHMENT,
                    view_formats:&[],
                }));
                let view = self.pc_target.as_ref().unwrap().create_view(&Default::default());
                render_state.renderer.write().pc_bind(&render_state.device,&view);
                self.pc_pyramid = Some(PcPyramid::new(&render_state.device,self.pc_target.as_ref().unwrap()));
            }
            self.pc_pyramid.as_ref().unwrap().views[0].clone()
        });
        let restore = cut.map(|_| {
            let [w,h] = screen_descriptor.size_in_pixels;
            let rect = egui::Rect::from_min_size(egui::Pos2::ZERO,
                egui::vec2(w as f32,h as f32)/screen_descriptor.pixels_per_point);
            let mut quad = epaint::Mesh::with_texture(epaint::TextureId::User(u64::MAX-42));
            quad.add_rect_with_uv(rect,egui::Rect::from_min_max(egui::pos2(40.0,0.0),egui::pos2(41.0,1.0)),egui::Color32::WHITE);
            epaint::ClippedPrimitive {clip_rect:rect,primitive:epaint::Primitive::Mesh(quad)}
        });
'''+anchor)
s = edit(s,'renderer.update_buffers(', 'renderer.pc_upload(')
s = edit(s,'                &screen_descriptor,\n            )\n        };','                &screen_descriptor,\n                restore.as_slice(),\n            )\n        };')
start = s.index('            let render_pass = encoder.begin_render_pass',s.index('let target_view = target_texture'))
end = s.index('            if capture && let Some(capture_state)',start)
block = s[start:end]
assert block.count('renderer.render(')==1
# Draw each callback exactly once. Prefix goes to an offscreen render attachment.
pre = block.replace('clipped_primitives,','&clipped_primitives[..split],')
post = block.replace('renderer.render(', 'renderer.pc_range(').replace('clipped_primitives,','&clipped_primitives[split..],').replace('&screen_descriptor,','&screen_descriptor,\n                skip,')
post = edit(post, '            renderer.pc_range(\n                &mut render_pass.forget_lifetime(),','''            let mut pass = render_pass.forget_lifetime();
            if restore.is_some() {
                let offset = skip + clipped_primitives[split..].iter().filter(|j|
                    matches!(&j.primitive,epaint::Primitive::Mesh(_))).count();
                renderer.pc_range(&mut pass,restore.as_slice(),&screen_descriptor,offset);
            }
            renderer.pc_range(
                &mut pass,''')
s = s[:start]+'''            let split = cut.unwrap_or(0);
            let skip = clipped_primitives[..split].iter().filter(|job|
                matches!(&job.primitive,epaint::Primitive::Mesh(_))).count();
            if let Some(back) = pc_view.as_ref() {
                let (view,resolve_target) = if resolve_target.is_some() { (view,Some(back)) } else { (back,None) };
'''+pre+'''                if need_blur {
                    self.pc_pyramid.as_ref().unwrap().encode(&mut encoder);
                }
            }
'''+post+s[end:]
p.write_text(s+'\n'+(here/'pyramid.rs').read_text())
(gpu/'pc_down.wgsl').write_text((here/'pc_down.wgsl').read_text())
p = gpu/'egui.wgsl'
s = p.read_text()
for mode in ('linear','gamma'):
    a = 'fn fs_main_'+mode+'_framebuffer(in: VertexOutput) -> @location(0) vec4<f32> {'
    i = s.index(a)
    j = i+len(a)
    s = s[:j]+'''
    if r_tex_flags[1] == 1u {
        let deriv = fwidth(in.tex_coord);
        if in.tex_coord.x > 39.0 {
            return vec4<f32>(textureLoad(r_tex_color,vec2<i32>(in.position.xy),0).rgb,1.0);
        }
        return pc_glass_optics(in, '''+('true' if mode=='linear' else 'false')+''', deriv);
    }
'''+s[j:]
p.write_text(s+(here/'optics.wgsl').read_text())

if __name__ == '__main__':
    wheel = Path('adapters/photocraft/src/stylus_wheel.rs')
    s = wheel.read_text()
    anchor = 'let settings_path = files_dir.map('
    s = edit(s,anchor,'if let Some(dir) = files_dir.as_deref() { egui::layers::pc_load_appearance(dir); }\n        '+anchor)
    i = s.index('painter.circle_filled(c, R * scale,')
    j = s.index('for i in 0..8 {',i)
    s = s[:i]+'''let glass = egui::layers::pc_glass_enabled();
                if !glass {
                    '''+s[i:j]+'''
                } else {
                let mut disk = egui::epaint::Mesh::with_texture(egui::TextureId::User(u64::MAX-42));
                let band = if dark { -36.0 } else { -38.0 };
                let material = if egui::layers::pc_clear() {2.0} else {0.0};
                disk.add_rect_with_uv(egui::Rect::from_center_size(c,vec2(2.0*R*scale,2.0*R*scale)),
                    egui::Rect::from_min_max(egui::pos2(band,material),egui::pos2(band+1.0,material+1.0)),
                    Color32::from_white_alpha((255.0*self.opacity_percent/100.0) as u8));
                painter.add(Shape::mesh(disk));\n                }
                '''+s[j:]
    s = edit(s,'} else { normal }.gamma_multiply(self.opacity_percent / 100.0);',
                '} else { normal }.gamma_multiply((if !glass {1.0} else if active {0.78} else if i%2==0 {0.10} else {0.21}) * self.opacity_percent / 100.0);')

    # Keep hit testing in the coordinate system of the last frame the user saw.
    s = edit(s, 'opened_at: Instant,', 'opened_at: Instant,\n    shown_pose: (f32,f32),')
    s = edit(s, 'action: None, opened_at: Instant::now(),','action: None, opened_at: Instant::now(), shown_pose: (1.0,0.0),')
    s = edit(s,'self.opened_at = Instant::now();','self.opened_at = Instant::now();\n                    self.shown_pose = (self.scale(),0.0);')
    s = edit(s,'fn hit(center: Pos2, pos: Pos2, scale: f32)', 'fn hit(center: Pos2, pos: Pos2, scale: f32, angle: f32)')
    s = edit(s,'.atan2(vector.x).to_degrees() + 112.5','.atan2(vector.x).to_degrees() - angle + 112.5')
    s = edit(s,'Self::hit(center, pos, self.scale())','Self::hit(center, pos, self.shown_pose.0, self.shown_pose.1)')
    a = s.index('let t = (self.opened_at.elapsed()')
    b = s.index('let size = SIZE * scale;',a)
    s = s[:a]+'''let t = (self.opened_at.elapsed().as_secs_f32() / 0.22).clamp(0.0,1.0);
        if t < 1.0 { ctx.request_repaint(); }
        let remaining = (1.0 - t).powi(3);
        let angle = -36.0 * remaining;
        let scale = (1.0 - 0.14 * remaining) * self.scale();
        self.shown_pose = (scale,angle);
        '''+s[b:]
    s = edit(s,'Self::hit(center, p, scale)', 'Self::hit(center, p, scale, angle)')
    s = edit(s,'self.paint_wheel(ui, rect, self.scale(), None);','self.paint_wheel(ui, rect, self.scale(), None, 0.0);')
    s = edit(s,'self.paint_wheel(ui, rect, scale, highlighted);','self.paint_wheel(ui, rect, scale, highlighted, angle);')
    s = edit(s,'scale: f32, highlighted: Option<usize>)','scale: f32, highlighted: Option<usize>, rotation: f32)')
    s = edit(s,'let degrees = -90.0 + i as f32 * 45.0;', 'let degrees = -90.0 + rotation + i as f32 * 45.0;')
    s = edit(s,'FontId::proportional(11.0), theme.text_dim);','FontId::proportional(11.0), if glass {theme.text} else {theme.text_dim});')
    anchor='                for slot in 0..8 {'
    i=s.index(anchor,s.index('let customize_response = egui::Window::new'))
    s=s[:i]+'''                let wheel_layer = ui.layer_id();
                let first_control = ui.ctx().graphics_mut(|g|g.entry(wheel_layer).next_idx());
'''+s[i:]
    anchor='                ui.label("Actual-size preview appears beside this window.");'
    s=edit(s,anchor,'                egui::layers::pc_wheel_controls(ui,first_control);\n'+anchor)
    wheel.write_text(s)

    pen = wheel.parent/'pen_input.rs'
    anchor = '        // PhotoCraft supplies a custom bitmap'
    pen.write_text(edit(pen.read_text(),anchor,'''        // Only a genuine hover sample gets the lens. Preserve bitmap hotspot and tool size.
        if self.hover == Some(pos) && !self.down && egui::layers::pc_glass_enabled() {
            painter.add(egui::layers::pc_pen_lens(pos));
        }
'''+anchor))

    bar = up/'crates/ui-egui/src/menus/bar.rs'
    s = bar.read_text()
    anchor = '    MenuBarUi::new(&model.bar)'
    s = edit(s,anchor,'''    // Preserve the reserved dock and existing title positions.
    let bounds = ui.available_rect_before_wrap();
    let h = ui.spacing().interact_size.y.min(bounds.height());
    if egui::layers::pc_glass_enabled() && bounds.is_finite() && bounds.width() > 1.0 && h > 0.0 {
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

    tools = up/'crates/ui-egui/src/panels/toolbar.rs'
    anchor = 'pub fn toolbar(app: &mut PhotocraftApp, ui: &mut egui::Ui) {'
    tools.write_text(edit(tools.read_text(),anchor,anchor+'''
    // The rail has its own layout slot. Avoid a second full canvas pass for docked UI.
    let rail_bounds = ui.available_rect_before_wrap().shrink(1.0);
    if egui::layers::pc_glass_enabled() && rail_bounds.is_finite() && rail_bounds.width() < 180.0 && rail_bounds.height() > 48.0 {
        let (tint,rim) = if ui.visuals().dark_mode {
            (egui::Color32::from_rgba_unmultiplied(50,83,108,42), egui::Color32::from_white_alpha(42))
        } else {
            (egui::Color32::from_white_alpha(62), egui::Color32::from_black_alpha(28))
        };
        ui.painter().rect_filled(rail_bounds,9.0,tint);
        ui.painter().rect_stroke(rail_bounds,9.0,egui::Stroke::new(0.8,rim),egui::StrokeKind::Inside);
    }
'''))

    adapter = Path('adapters/photocraft/Cargo.toml')
    adapter.write_text(edit(adapter.read_text(), 'version = "0.24.6-android.1"', 'version = "0.24.6-android.2"'))
    assert tomllib.loads(adapter.read_text())['package']['version']=='0.24.6-android.2'

    brand = up/'crates/ui-egui/src/panels/brand.rs'
    anchor = 'ui.menu_button("Appearance", |ui| {'
    brand.write_text(edit(brand.read_text(),anchor,anchor+'''
                let mut glass = egui::layers::pc_glass_enabled();
                if ui.checkbox(&mut glass, "Liquid Glass menus").changed() {
                    if let Err(err) = egui::layers::pc_set_appearance(glass) {
                        ui.label(format!("Could not save appearance ({err})"));
                    } else {
                        ui.ctx().request_repaint();
                        ui.close();
                    }
                }
                if glass {
                    ui.menu_button("Glass material", |ui| {
                        let mut clear=egui::layers::pc_clear();
                        for (value,name) in [(false,"Regular"),(true,"Clear")] {
                            if ui.radio_value(&mut clear,value,name).changed() {
                                if let Err(err)=egui::layers::pc_set_clear(clear) {
                                    ui.label(format!("Could not save glass material ({err})"));
                                } else {
                                    ui.ctx().request_repaint();
                                    ui.close();
                                }
                            }
                        }
                    });
                    ui.menu_button("Stylus hover cursor", |ui| {
                        let mut style = egui::layers::pc_cursor_style();
                        for (value,name) in [(0,"Clear"),(1,"Ice blue"),(2,"Clear + Precision")] {
                            if ui.radio_value(&mut style,value,name).changed() {
                                if let Err(err) = egui::layers::pc_set_cursor_style(style) {
                                    ui.label(format!("Could not save cursor ({err})"));
                                } else {
                                    ui.ctx().request_repaint();
                                    ui.close();
                                }
                            }
                        }
                    });
                }
                ui.separator();
'''))
    pads = [p for p in wheel.parent.rglob('*.rs') if 'artcraft_android_edge_pad_left' in p.read_text()]
    assert len(pads)==1,pads
    pad = pads[0]
    s = pad.read_text()
    s = edit(s,'panel.exact_size(layout::WIDTH).show(ui, |ui| {','''let glass = egui::layers::pc_glass_enabled();
        let panel = if glass {panel.frame(egui::Frame::NONE)} else {panel};
        panel.exact_size(if glass {56.0} else {layout::WIDTH}).show(ui, |ui| {''')
    s = edit(s,'let r = ui.max_rect();','''let mut r = ui.max_rect();
            if glass && r.height() > 380.0 {
                r.max.y -= 18.0;
            }''')
    s = edit(s,'        painter.rect_filled(full, 0.0, tk.chrome);','''        let glass = egui::layers::pc_glass_enabled();
        if !glass { painter.rect_filled(full,0.0,tk.chrome); }''')
    anchor = 'self.paint(&painter, &layout, &config, mode, tk);'
    s = edit(s,anchor,'''if glass {
            // Preserve the native pad hit region. Group controls without a full-height cover.
            let mut bank = egui::Rect::from_center_size(layout.center, egui::vec2(2.0,2.0)*layout.ring_outer);
            for key in &layout.keys { bank = bank.union(*key); }
            let line = if ctx.global_style().visuals.dark_mode {egui::Color32::from_white_alpha(48)}
                       else {egui::Color32::from_black_alpha(44)};
            for rect in [bank,layout.screen_mode.union(layout.keyboard)] {
                painter.rect(rect.expand(4.0),12.0,tk.card.gamma_multiply(0.88),
                    Stroke::new(0.8,line),egui::StrokeKind::Inside);
            }
        }
        '''+anchor)
    s = edit(s,'p.rect(*rect, tk.radius, fill, Stroke::new(if down { 2.0 } else { 1.0 }, tk.field_border), egui::StrokeKind::Inside);',
        '''if egui::layers::pc_glass_enabled() {
                let face = if down || key_color.is_some() {fill} else {fill.gamma_multiply(0.65)};
                p.rect(*rect,8.0,face,Stroke::new(if down {1.5} else {0.6},tk.field_border),egui::StrokeKind::Inside);
            } else {
                p.rect(*rect, tk.radius, fill, Stroke::new(if down {2.0} else {1.0}, tk.field_border), egui::StrokeKind::Inside);
            }''')
    pad.write_text(s)
    print('Enabled classic/glass switch, saved preference and compact shortcut pad')

    activity = Path('adapters/photocraft/java/com/artcraft/photocraft/PhotoCraftActivity.java')
    s = activity.read_text()
    start = s.index('    private void showSaveFormatPicker(long id, String suggestedName) {')
    end = s.index('    private int pcDp(float value)',start)
    d = s[start:end]
    d = edit(d,'String current = extensionOf(suggestedName);',
        'final boolean pcGlass = pcGlassForSave();\n        String current = extensionOf(suggestedName);')
    a = 'window.setBackgroundDrawable(pcRounded(Color.rgb(31, 31, 31), Color.rgb(70, 70, 70), 12));'
    d = edit(d,a,'if (pcGlass) pcSaveGlass(dialog,window); else '+a)
    d = edit(d,'field.setColor(Color.rgb(48, 48, 48));','field.setColor(pcGlass ? 0x54000000 : Color.rgb(48, 48, 48));')
    d = edit(d,'filename.setBackground(pcRounded(Color.rgb(48, 48, 48), Color.rgb(82, 82, 82), 7));',
        'filename.setBackground(pcRounded(pcGlass ? 0x54000000 : Color.rgb(48, 48, 48), pcGlass ? 0x58ffffff : Color.rgb(82, 82, 82), 7));')
    a='format.setPopupBackgroundDrawable(pcRounded(Color.rgb(39, 39, 39), Color.rgb(79, 79, 79), 8));'
    d=edit(d,a,'''final boolean pcClear = pcGlass && pcClearMaterial();
        if (pcGlass) format.setPopupBackgroundDrawable(pcFormatTint(pcClear));
        else '''+a)
    a='if (dropdown) {\n                    item.setBackgroundColor(position == format.getSelectedItemPosition()'
    d=edit(d,a,'''if (dropdown && pcGlass) {
                    boolean chosen = position == format.getSelectedItemPosition();
                    pcFormatRow(item, chosen, SAVE_FORMATS[position]);
                } else '''+a)
    a='@Override public View getDropDownView(int position, View convertView, android.view.ViewGroup parent) {'
    d=edit(d,a,'''private android.view.ViewGroup pcList;
            '''+a+'''
                if (pcGlass && parent instanceof android.widget.ListView && pcList!=parent) {
                    pcList=parent;
                    android.widget.ListView list=(android.widget.ListView)parent;
                    list.setSelector(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
                    list.setDivider(null);
                    list.setClipToOutline(true);
                    parent.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
                        @Override public void onViewAttachedToWindow(View v) {
                            v.post(() -> pcFormatBackdrop(parent,pcClear));
                        }
                        @Override public void onViewDetachedFromWindow(View v) { v.setBackground(null); }
                    });
                    if (parent.isAttachedToWindow()) parent.post(() -> pcFormatBackdrop(parent,pcClear));
                }''')
    d=edit(d,'field.setStroke(pcDp(1), Color.rgb(82, 82, 82));',
        'field.setStroke(pcDp(1), pcGlass ? 0x58ffffff : Color.rgb(82, 82, 82));')
    d=edit(d,'filename.setSelectAllOnFocus(true);',
        'if (pcGlass) filename.setHighlightColor(0x45ffffff);\n        filename.setSelectAllOnFocus(true);')
    d=edit(d,'button.setBackground(states);',
        'button.setBackground(pcGlassForSave() ? pcSaveButtons(primary) : states);')
    activity.write_text(s[:start]+(here/'save_glass.java.inc').read_text()+d+s[end:])
    print('PASS native Save As and shared dialog and floating window glass, independent workspace copy')

    s = brand.read_text()
    i = s.index('            ui.menu_button("Stylus Wheel", |ui| {')
    j = s.index('                    crate::menus::artcraft_queue_pc_menu_action(34);',i)
    k = s.index('            });',s.index('action(ui, "Customization", 35);',j))+len('            });')
    s = s[:i]+'''            let wheel_on = ui.ctx().data(|d|
                d.get_temp::<bool>(egui::Id::new("pc_stylus_wheel_enabled")).unwrap_or(false));
            ui.menu_button("Stylus Wheel", |ui| {
                let mut enabled = wheel_on;
                if ui.checkbox(&mut enabled, "Enable Stylus Wheel").changed() {
'''+s[j:k]+s[k:]
    brand.write_text(s)
    print('PASS wheel submenu checkbox only, animated hit geometry and pen hover lens staged')

    # Keep the tool-specific image (including the brush outline) and remove only
    # the generic double black/white circle on actual glass pen hover.
    pen.write_text(edit(pen.read_text(),'_ => { painter.circle_stroke(pos,6.0,stroke); }',
        '_ => { if !egui::layers::pc_glass_enabled() { painter.circle_stroke(pos,6.0,stroke); } }'))
    dial = up/'crates/ui-egui/src/canvas/document_display.rs'
    s = dial.read_text()
    anchor = '        RotateView::new("Rotate View", Bind::bound(&mut rotation), shown.flip_x).show_at(ui, dial);'
    s = edit(s,anchor,'''        // Preserve RotateView hit testing, focus and rotation logic; hide only its solid plate.
        let old_opacity = ui.opacity();
        if egui::layers::pc_glass_enabled() { ui.set_opacity(0.0); }
'''+anchor+'''
        if egui::layers::pc_glass_enabled() { ui.set_opacity(old_opacity); }''')
    a = s.index('    painter.circle_filled(r.center()',s.index('fn paint_android_compass'))
    b = s.index('    // Document up:',a)
    s = s[:a]+'''    let glass = egui::layers::pc_glass_enabled();
    if glass {
        painter.add(egui::layers::pc_compass(r));
        if hover {
            painter.circle_stroke(r.center(),r.width()*0.5-1.0,Stroke::new(1.0,t.accent));
        }
    } else {
'''+s[a:b]+'''    }
'''+s[b:]
    s = edit(s,'egui::FontId::proportional(9.0), t.text_faint);',
        'egui::FontId::proportional(9.0), if glass {egui::Color32::WHITE} else {t.text_faint});')
    dial.write_text(s)
    print("PASS compass, native rotation gesture and three pen hover styles staged")
