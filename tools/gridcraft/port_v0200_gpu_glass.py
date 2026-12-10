#!/usr/bin/env python3
"""Pinned egui GPU glass pilot, only for disposable GridCraft candidates."""
from pathlib import Path
import argparse
import re
import tomllib
import subprocess

PIN = "b9770908e0f304896f9658d239a7b29cf8af1564"
def once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError("Glass anchor drift: " + old[:120])
    return s.replace(old,new,1)

WGSL = r'''
struct Params { rect: vec4f, sample_rect: vec4f, optics: vec4f };
@group(0) @binding(0) var backdrop: texture_2d<f32>;
@group(0) @binding(1) var<uniform> p: Params;
@vertex fn vs_main(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
    let xy = array<vec2f,3>(vec2f(-1.,-3.),vec2f(-1.,1.),vec2f(3.,1.));
    return vec4f(xy[i],0.,1.);
}
fn tap(q: vec2f) -> vec3f {
    return textureLoad(backdrop,vec2i(clamp(q,p.sample_rect.xy,p.sample_rect.zw-vec2f(1.))),0).rgb;
}
@fragment fn fs_main(@builtin(position) pos: vec4f) -> @location(0) vec4f {
    let center = (p.rect.xy+p.rect.zw)*0.5;
    let halfsize = (p.rect.zw-p.rect.xy)*0.5;
    let radius = min(p.optics.x,min(halfsize.x,halfsize.y));
    let local = pos.xy-center;
    let q = abs(local)-halfsize+vec2f(radius);
    let sd = length(max(q,vec2f(0.)))+min(max(q.x,q.y),0.)-radius;
    if sd > 0.0 { discard; }
    let edge = exp(-max(-sd,0.)/9.);
    // Rounded rectangle SDF normal, not a radial distortion of the whole slab.
    let corner = max(q,vec2f(0.));
    let axis = select(vec2f(0.,1.),vec2f(1.,0.),q.x>q.y);
    let outward = select(axis,normalize(corner+vec2f(0.00001)),length(corner)>0.001);
    let normal = outward*select(vec2f(-1.),vec2f(1.),local>=vec2f(0.));
    let liquid = p.optics.w;
    let at = pos.xy - normal * edge * (23. * liquid);
    let spacing = p.optics.y * 0.42;
    var rgb = vec3f(0.);
    var total = 0.;
    for (var iy:i32=-2;iy<=2;iy=iy+1) {
        for (var ix:i32=-2;ix<=2;ix=ix+1) {
            let v=vec2f(f32(ix),f32(iy));
            let weight=exp(-dot(v,v)*0.40);
            rgb += tap(at+v*spacing)*weight;
            total += weight;
        }
    }
    rgb /= total;
    let dark = p.optics.z > 0.5;
    let lum = dot(rgb,vec3f(0.2126,0.7152,0.0722));
    // Retain hue and backdrop variation without allowing white text to
    // disappear over a bright sheet. Tint is handled here once, not twice.
    let dark_glass = rgb * min(0.72,0.36/max(lum,0.01)) + vec3f(0.035);
    let light_glass = mix(rgb,vec3f(0.96),0.55);
    rgb = select(light_glass,dark_glass,dark);
    let directional = clamp(0.55 - normal.y*0.40 - normal.x*0.20,0.,1.);
    let specular = edge*directional*(0.12+0.29*liquid);
    let rim = exp(-abs(sd+1.8)/1.5)*directional*(0.08+0.22*liquid);
    let sheen = exp(-max(pos.y-p.rect.y,0.)/24.)*(0.025+0.055*liquid);
    rgb = mix(rgb,vec3f(0.98),clamp(specular+rim+sheen,0.,0.60));
    return vec4f(mix(tap(pos.xy),rgb,clamp(-sd,0.,1.)),1.);
}
'''
RUST = r'''
// GC_ANDROID_GPU_BACKDROP_V3: region-copy only; no CPU readback.
use wgpu::util::DeviceExt as _;
pub(crate) type Marker = (&'static str,f32,bool,bool);
pub(crate) fn marker(p: &epaint::ClippedPrimitive) -> Option<(epaint::Rect,Marker)> {
    let epaint::Primitive::Callback(c)=&p.primitive else {return None;};
    let m=c.callback.downcast_ref::<Marker>()?;
    (m.0=="gc.optical.glass.v3").then_some((c.rect,*m))
}
pub(crate) struct GlassState { snapshot:wgpu::Texture, pipeline:wgpu::RenderPipeline }
impl GlassState {
    pub(crate) fn new(device:&wgpu::Device,size:wgpu::Extent3d,format:wgpu::TextureFormat)->Self {
        let shader=device.create_shader_module(wgpu::include_wgsl!("artcraft_glass.wgsl"));
        let pipeline=device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
            label:Some("artcraft_glass"), layout:None,
            vertex:wgpu::VertexState{module:&shader,entry_point:Some("vs_main"),compilation_options:Default::default(),buffers:&[]},
            fragment:Some(wgpu::FragmentState{module:&shader,entry_point:Some("fs_main"),compilation_options:Default::default(),targets:&[Some(format.into())]}),
            primitive:Default::default(),depth_stencil:None,multisample:Default::default(),multiview_mask:None,cache:None,
        });
        let snapshot=device.create_texture(&wgpu::TextureDescriptor{
            label:Some("artcraft_glass_backdrop"),size,mip_level_count:1,sample_count:1,dimension:wgpu::TextureDimension::D2,format,
            usage:wgpu::TextureUsages::COPY_DST|wgpu::TextureUsages::TEXTURE_BINDING,view_formats:&[],
        });
        Self{snapshot,pipeline}
    }
    pub(crate) fn matches(&self,tex:&wgpu::Texture)->bool {
        self.snapshot.size()==tex.size() && self.snapshot.format()==tex.format()
    }
    pub(crate) fn draw(&self,device:&wgpu::Device,encoder:&mut wgpu::CommandEncoder,target:&wgpu::Texture,view:&wgpu::TextureView,rect:epaint::Rect,clip:epaint::Rect,m:Marker,scale:f32) {
        let clip=rect.intersect(clip);
        let w=target.width(); let h=target.height();
        let x=(clip.min.x*scale).floor().clamp(0.,w as f32) as u32;
        let y=(clip.min.y*scale).floor().clamp(0.,h as f32) as u32;
        let x2=(clip.max.x*scale).ceil().clamp(0.,w as f32) as u32;
        let y2=(clip.max.y*scale).ceil().clamp(0.,h as f32) as u32;
        if x2<=x || y2<=y {return;}
        let sx=x.saturating_sub(64); let sy=y.saturating_sub(64);
        let ex=x2.saturating_add(64).min(w); let ey=y2.saturating_add(64).min(h);
        let mut src=target.as_image_copy(); src.origin=wgpu::Origin3d{x:sx,y:sy,z:0};
        let mut dst=self.snapshot.as_image_copy(); dst.origin=src.origin;
        encoder.copy_texture_to_texture(src,dst,wgpu::Extent3d{width:ex-sx,height:ey-sy,depth_or_array_layers:1});
        let data:[f32;12]=[rect.min.x*scale,rect.min.y*scale,rect.max.x*scale,rect.max.y*scale,
            sx as f32,sy as f32,ex as f32,ey as f32,m.1*scale,((if m.3{16.}else{25.})*scale).clamp(8.,44.),
            if m.2{1.}else{0.},if m.3{1.}else{0.}];
        let params=device.create_buffer_init(&wgpu::util::BufferInitDescriptor{label:Some("glass_params"),contents:bytemuck::cast_slice(&data),usage:wgpu::BufferUsages::UNIFORM});
        let snapshot_view=self.snapshot.create_view(&Default::default());
        let bind=device.create_bind_group(&wgpu::BindGroupDescriptor{
            label:Some("glass_bind"),layout:&self.pipeline.get_bind_group_layout(0),
            entries:&[wgpu::BindGroupEntry{binding:0,resource:wgpu::BindingResource::TextureView(&snapshot_view)},
            wgpu::BindGroupEntry{binding:1,resource:params.as_entire_binding()}],
        });
        let mut pass=encoder.begin_render_pass(&wgpu::RenderPassDescriptor{
            label:Some("glass_region"),color_attachments:&[Some(wgpu::RenderPassColorAttachment{
                view,resolve_target:None,ops:wgpu::Operations{load:wgpu::LoadOp::Load,store:wgpu::StoreOp::Store},depth_slice:None})],
            depth_stencil_attachment:None,timestamp_writes:None,occlusion_query_set:None,multiview_mask:None,
        });
        pass.set_scissor_rect(x,y,x2-x,y2-y);pass.set_pipeline(&self.pipeline);pass.set_bind_group(0,&bind,&[]);pass.draw(0..3,0..1);
    }
}
'''
FRAME = r'''
        // GC_ANDROID_OPTICAL_FRAME_V3: only GridCraft glass rim tokens opt in.
        let recipe = if stroke.color == Color32::from_rgb(177,194,183) { Some((true,true)) }
            else if stroke.color == Color32::from_rgb(210,226,217) { Some((false,true)) }
            else if stroke.color == Color32::from_rgb(115,125,120) { Some((true,false)) }
            else if stroke.color == Color32::from_rgb(188,199,192) { Some((false,false)) }
            else { None };
        if fill.a() < 255 {
            if let Some((dark,liquid)) = recipe {
                let marker=Shape::Callback(epaint::PaintCallback{
                    rect:widget_rect,callback:std::sync::Arc::new(("gc.optical.glass.v3",corner_radius.nw as f32,dark,liquid)),
                });
                let mut shapes=Vec::with_capacity(3);
                if shadow != Default::default() { shapes.push(Shape::from(shadow.as_shape(widget_rect,corner_radius))); }
                shapes.push(marker); shapes.push(frame_shape);
                return Shape::Vec(shapes);
            }
        }
'''
SEGMENT = r'''
            if glass_active {
                if self.gc_glass_state.as_ref().is_none_or(|s| !s.matches(target_texture)) {
                    self.gc_glass_state=Some(crate::artcraft_glass::GlassState::new(&render_state.device,target_texture.size(),target_texture.format()));
                }
                let glass=self.gc_glass_state.as_ref().expect("glass state");
                let mut start=0; let mut offset=0; let mut first=true; let mut count=0;
                for end in 0..=clipped_primitives.len() {
                    let mark=clipped_primitives.get(end).and_then(crate::artcraft_glass::marker);
                    if mark.is_none() && end!=clipped_primitives.len() {continue;}
                    let jobs=&clipped_primitives[start..end];
                    {
                        let pass=encoder.begin_render_pass(&wgpu::RenderPassDescriptor{
                            label:Some("glass_scene"),color_attachments:&[Some(wgpu::RenderPassColorAttachment{
                                view:&target_view,resolve_target:None,depth_slice:None,
                                ops:wgpu::Operations{load:if first{wgpu::LoadOp::Clear(wgpu::Color{r:clear_color[0] as f64,g:clear_color[1] as f64,b:clear_color[2] as f64,a:clear_color[3] as f64})}else{wgpu::LoadOp::Load},store:wgpu::StoreOp::Store},
                            })],depth_stencil_attachment:None,timestamp_writes:None,occlusion_query_set:None,multiview_mask:None,
                        });
                        renderer.render_range(&mut pass.forget_lifetime(),jobs,&screen_descriptor,offset);
                    }
                    first=false; offset+=jobs.iter().filter(|p|matches!(&p.primitive,epaint::Primitive::Mesh(_))).count();
                    if let Some((rect,m))=mark {
                        if count<6 {glass.draw(&render_state.device,&mut encoder,target_texture,&target_view,rect,clipped_primitives[end].clip_rect,m,screen_descriptor.pixels_per_point);count+=1;}
                    }
                    start=end+1;
                }
            } else {
'''
def stage(builder):
    egui=builder/"source/artcraft-glass-egui"
    root=builder/"source/gridcraft"
    assert subprocess.check_output(["git","-C",str(egui),"rev-parse","HEAD"],text=True).strip()==PIN
    manifest=root/"Cargo.toml"
    s=manifest.read_text()
    def local(m):
        name=m.group(1)
        assert (egui/"crates"/name/"Cargo.toml").is_file(),name
        return f'{name} = {{ path = "../artcraft-glass-egui/crates/{name}" }}'
    s,n=re.subn(r'^([A-Za-z0-9_-]+) = \{ git = "https://github.com/storytold/egui.git", rev = "'+PIN+r'" \}$',local,s,flags=re.M)
    assert n>=14,n
    tomllib.loads(s);manifest.write_text(s)
    shell=builder/"lib/build-common.sh"
    shell.write_text(once(shell.read_text(), "entry = 'egui-winit = { path = \"vendor/egui-winit\" }'", "entry = 'egui-winit = { path = \"../artcraft-glass-egui/crates/egui-winit\" }'"))
    frame=egui/"crates/egui/src/containers/frame.rs"
    frame.write_text(once(frame.read_text(),"        if shadow == Default::default() {\n            frame_shape",FRAME+"\n        if shadow == Default::default() {\n            frame_shape"))
    wgpu=egui/"crates/egui-wgpu/src"
    (wgpu/"artcraft_glass.rs").write_text(RUST);(wgpu/"artcraft_glass.wgsl").write_text(WGSL)
    p=wgpu/"lib.rs";p.write_text(once(p.read_text(),"pub mod winit;","mod artcraft_glass;\npub mod winit;"))
    p=wgpu/"renderer.rs";s=p.read_text()
    anchor="        profiling::function_scope!();\n\n        let pixels_per_point = screen_descriptor.pixels_per_point;"
    s=once(s,anchor,"        self.render_range(render_pass,paint_jobs,screen_descriptor,0);\n    }\n    pub(crate) fn render_range(&self, render_pass: &mut wgpu::RenderPass<'static>, paint_jobs: &[epaint::ClippedPrimitive], screen_descriptor: &ScreenDescriptor, mesh_offset: usize) {\n"+anchor)
    s=once(s,"let mut index_buffer_slices = self.index_buffer.slices.iter();","let mut index_buffer_slices = self.index_buffer.slices.iter().skip(mesh_offset);")
    s=once(s,"let mut vertex_buffer_slices = self.vertex_buffer.slices.iter();","let mut vertex_buffer_slices = self.vertex_buffer.slices.iter().skip(mesh_offset);")
    warning='log::warn!("Unknown paint callback: expected '+chr(96)+'egui_wgpu::Callback'+chr(96)+'");'
    s=once(s,warning,"if crate::artcraft_glass::marker(clipped_primitive).is_none() { "+warning+" }")
    p.write_text(s)
    p=wgpu/"capture.rs";s=p.read_text()
    start=s.index("        // Blit to the surface");end=s.index("\n        buffer\n",start)
    blit=s[start:end]
    s=s[:start]+"        self.present(output_frame,encoder);\n"+s[end:]
    i=s.index("    /// Handles copying from the ")
    s=s[:i]+"    pub(crate) fn present(&self, output_frame: Option<&wgpu::SurfaceTexture>, encoder: &mut wgpu::CommandEncoder) {\n"+blit+"\n    }\n\n"+s[i:]
    p.write_text(s)
    p=wgpu/"winit.rs";s=p.read_text()
    s=once(s,"    screen_capture_state: Option<CaptureState>,","    screen_capture_state: Option<CaptureState>,\n    gc_glass_state: Option<crate::artcraft_glass::GlassState>,")
    s=once(s,"            screen_capture_state: None,","            screen_capture_state: None,\n            gc_glass_state: None,")
    s=once(s,"        let mut capture_buffer = None;",'''        // GC_ANDROID_GLASS_DIAGNOSTICS_V4
        let marks=clipped_primitives.iter().filter(|p|crate::artcraft_glass::marker(p).is_some()).count();
        let capable=self.options.msaa_samples<=1 && self.options.depth_stencil_format.is_none()
            && surface_state.width<=4096 && surface_state.height<=4096;
        let glass_active=capable && marks>0;
        let status=if !capable {
            format!("GPU fallback: MSAA {}, depth {}, {}x{}", self.options.msaa_samples,self.options.depth_stencil_format.is_some(),surface_state.width,surface_state.height)
        } else if marks==0 { "GPU ready; no glass frames submitted".to_owned() }
        else { format!("GPU optical pass: {} frame(s) queued",marks.min(6)) };
        let changed=self.context.data_mut(|d| {
            let k=egui::Id::new("gc.glass.gpu.capable");
            let sk=egui::Id::new("gc.glass.gpu.status");
            let changed=d.get_temp::<bool>(k)!=Some(capable) || d.get_temp::<String>(sk).as_ref()!=Some(&status);
            if changed { d.insert_temp(k,capable);d.insert_temp(sk,status); }
            changed
        });
        if changed { self.context.request_repaint_of(viewport_id); }
        if !glass_active { self.gc_glass_state=None; }
        let mut capture_buffer = None;''')
    s=once(s,"let target_texture = if capture {","let target_texture = if capture || glass_active {")
    anchor='            let render_pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {\n                label: Some("egui_render"),'
    s=once(s,anchor,SEGMENT+anchor)
    anchor="            if capture && let Some(capture_state) = &mut self.screen_capture_state {"
    s=once(s,anchor,"            }\n            if glass_active && !capture && let Some(state)=&self.screen_capture_state { state.present(output_frame.as_ref(),&mut encoder); }\n"+anchor)
    p.write_text(s)
    print("PASS: staged GPU region blur and edge lens; actual device rendering pending")
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("builder",type=Path);stage(ap.parse_args().builder)
