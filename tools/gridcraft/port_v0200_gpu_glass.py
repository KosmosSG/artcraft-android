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
// ArtCraft optical material, adapted for WGSL from the curved lens concept in
// AndroidLiquidGlass (Backdrop), Copyright 2025 Kyant, Apache License 2.0.
// Reference: Kyant0/AndroidLiquidGlass @ e09a0cb02de6d566c9de0070fcd3329d759ea005,
// backdrop/src/commonMain/kotlin/com/kyant/backdrop/internal/Shaders.kt.
// Modified: GPU region sampling, shape optics, luminance, lighting and blur.
// See third-party/AndroidLiquidGlass-LICENSE.txt in the ArtCraft source.
struct Params { rect: vec4f, sample_rect: vec4f, optics: vec4f, lens: vec4f };
@group(0) @binding(0) var backdrop: texture_2d<f32>;
@group(0) @binding(1) var<uniform> p: Params;
@vertex fn vs_main(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
    let xy = array<vec2f,3>(vec2f(-1.,-3.),vec2f(-1.,1.),vec2f(3.,1.));
    return vec4f(xy[i],0.,1.);
}
fn tap(q: vec2f) -> vec3f {
    return textureLoad(backdrop,vec2i(clamp(q,p.sample_rect.xy,p.sample_rect.zw-vec2f(1.))),0).rgb;
}
// Smooth subpixel sampling for the optical edge; ordinary blur uses a bounded
// 25-tap kernel to keep texture fetches low on tablet GPUs.
fn subpixel(q: vec2f) -> vec3f {
    let a = floor(q);
    let f = fract(q);
    return mix(mix(tap(a),tap(a+vec2f(1.,0.)),f.x),
               mix(tap(a+vec2f(0.,1.)),tap(a+vec2f(1.,1.)),f.x),f.y);
}
fn safe_unit(v: vec2f) -> vec2f { return v / max(length(v),0.0001); }
fn shape_normal(local:vec2f,halfsize:vec2f,radius:f32)->vec2f {
    let q=abs(local)-halfsize+vec2f(radius);
    let c=max(q,vec2f(0.));
    let axis=select(vec2f(0.,1.),vec2f(1.,0.),q.x>q.y);
    return select(axis,safe_unit(c),length(c)>0.0001)*select(vec2f(-1.),vec2f(1.),local>=vec2f(0.));
}
// Circular lens sagitta adapted from Kyant's circleMap. Independent height
// and displacement; zero displacement outside the curved bevel.
fn circular_profile(x:f32)->f32 {
    let u=clamp(x,0.,1.);
    return 1.-sqrt(max(0.,1.-u*u));
}
@fragment fn fs_main(@builtin(position) pos: vec4f) -> @location(0) vec4f {
    let halfsize=(p.rect.zw-p.rect.xy)*0.5;
    let local=pos.xy-(p.rect.xy+p.rect.zw)*0.5;
    let radius=min(p.optics.x,min(halfsize.x,halfsize.y));
    let q=abs(local)-halfsize+vec2f(radius);
    let sd=length(max(q,vec2f(0.)))+min(max(q.x,q.y),0.)-radius;
    if sd>0. {discard;}
    let liquid=p.optics.w;
    let edge_height=min(p.lens.x,min(halfsize.x,halfsize.y)*0.85);
    let bevel=1.-clamp(-sd/max(edge_height,1.),0.,1.);
    let displacement=circular_profile(bevel)*p.lens.y*liquid;
    let normal=shape_normal(local,halfsize,min(radius*1.4,min(halfsize.x,halfsize.y)));
    let lens_normal=safe_unit(normal+0.85*safe_unit(local));
    let at=pos.xy-lens_normal*displacement;
    let spacing=p.optics.y*0.53;
    let weights=array<f32,5>(0.06136,0.24477,0.38774,0.24477,0.06136);
    var rgb=vec3f(0.);
    for(var iy:i32=0;iy<5;iy=iy+1){
        for(var ix:i32=0;ix<5;ix=ix+1){
            let offset=vec2f(f32(ix-2),f32(iy-2))*spacing;
            rgb+=tap(at+offset)*weights[u32(ix)]*weights[u32(iy)];
        }
    }
    // A limited, subtle spectral split at the curved rim. Keep the core
    // diffused and the actual menu labels outside the shader entirely.
    if liquid>0.5 && bevel>0.35 {
        let shift=lens_normal*displacement*p.lens.z;
        let r=subpixel(at+shift).r;
        let b=subpixel(at-shift).b;
        let clear=subpixel(at);
        rgb=mix(rgb,vec3f(r,clear.g,b),bevel*0.31);
    }
    // Adaptive tint retains relative backdrop luminance instead of hard
    // clipping all bright sheet areas to one uniform grey.
    let lum=dot(rgb,vec3f(0.2126,0.7152,0.0722));
    let sat=vec3f(lum)+(rgb-vec3f(lum))*1.12;
    // GC_ANDROID_GLASS_OPTICS_V5: preserve real backdrop colour and relative
    // luminance. Keep the middle readable; reveal stronger light transmission
    // within the bevel, where menu text normally does not occur.
    let edge_transmission=pow(bevel,2.0)*liquid;
    let dark_glass=sat*(0.40+0.22*edge_transmission)+vec3f(0.035);
    let light_glass=mix(sat,vec3f(0.96),0.56-0.23*edge_transmission);
    rgb=select(light_glass,dark_glass,p.optics.z>0.5);
    // Directional opposing reflective edges plus a soft internal bevel.
    // Distinct from an evenly bright rectangular outline.
    let scale=max(p.lens.w,0.5);
    let light_direction=vec2f(-0.707107,-0.707107);
    let lit=dot(normal,light_direction);
    let directional=pow(abs(lit),1.5);
    let primary=select(0.44,0.88,lit>0.);
    let rim=exp(-abs(sd+1.8*scale)/(1.8*scale))*directional*primary;
    // Wider light-catching bevel with a second, softer internal reflection.
    let broad=pow(bevel,2.2)*(0.14+0.29*liquid)*directional;
    let inner=exp(-abs(sd+edge_height*0.42)/max(3.8*scale,1.))*max(-lit,0.)*0.18;
    rgb*=1.-inner;
    let top_glint=exp(-max(pos.y-p.rect.y,0.)/(14.*scale))*0.055;
    rgb=mix(rgb,vec3f(0.99),clamp(rim+broad+top_glint,0.,0.93));
    return vec4f(mix(tap(pos.xy),clamp(rgb,vec3f(0.),vec3f(1.)),clamp(-sd,0.,1.)),1.);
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
        let sx=x.saturating_sub(160); let sy=y.saturating_sub(160);
        let ex=x2.saturating_add(160).min(w); let ey=y2.saturating_add(160).min(h);
        let mut src=target.as_image_copy(); src.origin=wgpu::Origin3d{x:sx,y:sy,z:0};
        let mut dst=self.snapshot.as_image_copy(); dst.origin=src.origin;
        encoder.copy_texture_to_texture(src,dst,wgpu::Extent3d{width:ex-sx,height:ey-sy,depth_or_array_layers:1});
        let data:[f32;16]=[rect.min.x*scale,rect.min.y*scale,rect.max.x*scale,rect.max.y*scale,
            sx as f32,sy as f32,ex as f32,ey as f32,m.1*scale,((if m.3{12.}else{26.})*scale).clamp(6.,42.),
            if m.2{1.}else{0.},if m.3{1.}else{0.},
            (36.*scale).clamp(16.,72.),(64.*scale).clamp(24.,92.),0.065,scale];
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
        else { format!("GPU curved lens V5: {} frame(s) queued",marks.min(6)) };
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
