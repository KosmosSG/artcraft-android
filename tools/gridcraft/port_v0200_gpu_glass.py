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
struct Params { rect: vec4f, sample_rect: vec4f, optics: vec4f, lens: vec4f, tune: vec4f };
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
// GC_ANDROID_GLASS_SEPARABLE_V6: blur the captured backdrop before
// refraction, instead of sampling a sparse 5x5 grid after bending it.
// 13 normalized taps per axis; reuse region textures for each marked surface.
fn diffuse(q:vec2f,axis:vec2f)->vec4f {
    let spacing=clamp(p.optics.y/6.,0.,5.);
    var rgb=vec3f(0.);
    var total=0.;
    for(var i:i32=-6;i<=6;i=i+1){
        let x=f32(i)/3.;
        let w=exp(-0.5*x*x);
        rgb+=subpixel(q+axis*f32(i)*spacing)*w;
        total+=w;
    }
    return vec4f(rgb/total,1.);
}
@fragment fn fs_blur_x(@builtin(position) pos:vec4f)->@location(0) vec4f {
    return diffuse(pos.xy-vec2f(0.5),vec2f(1.,0.));
}
@fragment fn fs_blur_y(@builtin(position) pos:vec4f)->@location(0) vec4f {
    return diffuse(pos.xy-vec2f(0.5),vec2f(0.,1.));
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
    let lens_normal=safe_unit(normal+p.tune.x*safe_unit(local));
    let at=pos.xy-vec2f(0.5)-lens_normal*displacement;
    // Lens and dispersion now read from the already diffused backdrop.
    var rgb=subpixel(at);
    if liquid>0.5 && bevel>0.18 {
        let shift=lens_normal*displacement*p.lens.z;
        let dispersed=vec3f(subpixel(at+shift).r,rgb.g,subpixel(at-shift).b);
        rgb=mix(rgb,dispersed,bevel*0.65);
    }
    let lum=dot(rgb,vec3f(0.2126,0.7152,0.0722));
    let sat=clamp(vec3f(lum)+(rgb-vec3f(lum))*(1.+0.26*p.tune.w),vec3f(0.),vec3f(1.));
    // GC_ANDROID_GLASS_OPTICS_V5 retained for staging compatibility.
    // Near the rim, the rounded glass collects and transmits light from
    // the surrounding scene, rather than drawing a uniform metallic frame.
    let scale=max(p.lens.w,0.5);
    let edge_transmission=pow(bevel,1.45)*liquid;
    let exterior=subpixel(pos.xy-vec2f(0.5)+normal*min(edge_height*0.48,20.*scale));
    let reflected=mix(sat,exterior,0.42*edge_transmission*p.tune.w);
    let dark_body=sat*mix(0.48,0.22,p.tune.y)+vec3f(0.035);
    let light_body=mix(sat,vec3f(0.96),mix(0.50,0.92,p.tune.y));
    let body=select(light_body,dark_body,p.optics.z>0.5);
    let clear_edge=mix(reflected,vec3f(0.96),0.08);
    rgb=mix(body,clear_edge,edge_transmission*0.79);
    let direction=vec2f(-0.707107,-0.707107);
    let lit=dot(normal,direction);
    let directional=pow(abs(lit),1.8);
    let source_lum=dot(exterior,vec3f(0.2126,0.7152,0.0722));
    let brightness=clamp(max(lum,source_lum),0.,1.);
    // Highlights change with the actual backdrop, including colored content.
    let rim=exp(-abs(sd+1.6*scale)/(1.35*scale))*directional
        *(0.09+0.37*brightness)*select(0.60,1.,lit>0.);
    let gleam=pow(bevel,2.4)*(0.04+0.21*brightness)*directional*liquid;
    let inner=exp(-abs(sd+edge_height*0.45)/max(3.*scale,1.))*max(-lit,0.)*0.12;
    rgb*=1.-inner;
    let light_color=mix(vec3f(0.96),exterior,0.36*p.tune.w);
    rgb=mix(rgb,light_color,clamp((rim+gleam)*p.tune.z,0.,0.74));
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
pub(crate) struct GlassState { snapshot:wgpu::Texture, scratch:wgpu::Texture, pipeline:wgpu::RenderPipeline, blur_x:wgpu::RenderPipeline, blur_y:wgpu::RenderPipeline }
impl GlassState {
    pub(crate) fn new(device:&wgpu::Device,size:wgpu::Extent3d,format:wgpu::TextureFormat)->Self {
        let shader=device.create_shader_module(wgpu::include_wgsl!("artcraft_glass.wgsl"));
        let make_pipeline=|entry: &str| device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
            label:Some("artcraft_glass"), layout:None,
            vertex:wgpu::VertexState{module:&shader,entry_point:Some("vs_main"),compilation_options:Default::default(),buffers:&[]},
            fragment:Some(wgpu::FragmentState{module:&shader,entry_point:Some(entry),compilation_options:Default::default(),targets:&[Some(format.into())]}),
            primitive:Default::default(),depth_stencil:None,multisample:Default::default(),multiview_mask:None,cache:None,
        });
        let pipeline=make_pipeline("fs_main");
        let blur_x=make_pipeline("fs_blur_x");
        let blur_y=make_pipeline("fs_blur_y");
        let texture=|label| device.create_texture(&wgpu::TextureDescriptor{
            label:Some(label),size,mip_level_count:1,sample_count:1,dimension:wgpu::TextureDimension::D2,format,
            usage:wgpu::TextureUsages::COPY_DST|wgpu::TextureUsages::TEXTURE_BINDING|wgpu::TextureUsages::RENDER_ATTACHMENT,view_formats:&[],
        });
        let snapshot=texture("artcraft_glass_backdrop");
        let scratch=texture("artcraft_glass_blur_scratch");
        Self{snapshot,scratch,pipeline,blur_x,blur_y}
    }
    pub(crate) fn matches(&self,tex:&wgpu::Texture)->bool {
        self.snapshot.size()==tex.size() && self.snapshot.format()==tex.format()
    }
    pub(crate) fn draw(&self,device:&wgpu::Device,encoder:&mut wgpu::CommandEncoder,target:&wgpu::Texture,view:&wgpu::TextureView,rect:epaint::Rect,clip:epaint::Rect,m:Marker,scale:f32,tune:[u8;10]) {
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
        // GC_ANDROID_GLASS_LIVE_UNIFORMS_V7: bounded tuning mapped at draw time.
        let v=tune.map(|n|f32::from(n.min(100))/100.);
        let data:[f32;20]=[rect.min.x*scale,rect.min.y*scale,rect.max.x*scale,rect.max.y*scale,
            sx as f32,sy as f32,ex as f32,ey as f32,m.1*scale,((if m.3{15.}else{28.})*scale*(v[4]/0.40)).clamp(0.,30.),
            if m.2{1.}else{0.},if m.3{1.}else{0.},
            (32.*scale*(v[1]/0.58)).clamp(1.,64.),(60.*scale*(v[0]/0.30)).clamp(0.,88.),(0.06*v[3]/0.15).clamp(0.,0.20),scale,
            (0.85*v[2]/0.53).clamp(0.,1.6),v[5],(v[6]/0.70).clamp(0.,1.5),v[9]];
        let params=device.create_buffer_init(&wgpu::util::BufferInitDescriptor{label:Some("glass_params"),contents:bytemuck::cast_slice(&data),usage:wgpu::BufferUsages::UNIFORM});
        let snapshot_view=self.snapshot.create_view(&Default::default());
        let scratch_view=self.scratch.create_view(&Default::default());
        // Blur X into scratch and Y back into snapshot. Sampling and rendering
        // never use the same texture in one pass. Padded bounds prevent stale
        // pixels outside the current region from being sampled by the lens.
        for (pipeline,input,output) in [
            (&self.blur_x,&snapshot_view,&scratch_view),
            (&self.blur_y,&scratch_view,&snapshot_view),
        ] {
            if v[4] == 0. { break; }
            let bind=device.create_bind_group(&wgpu::BindGroupDescriptor {
                label:Some("glass_blur_bind"),layout:&pipeline.get_bind_group_layout(0),
                entries:&[
                    wgpu::BindGroupEntry{binding:0,resource:wgpu::BindingResource::TextureView(input)},
                    wgpu::BindGroupEntry{binding:1,resource:params.as_entire_binding()},
                ],
            });
            let mut pass=encoder.begin_render_pass(&wgpu::RenderPassDescriptor{
                label:Some("glass_blur_axis"),color_attachments:&[Some(wgpu::RenderPassColorAttachment{
                    view:output,resolve_target:None,ops:wgpu::Operations{load:wgpu::LoadOp::Load,store:wgpu::StoreOp::Store},depth_slice:None})],
                depth_stencil_attachment:None,timestamp_writes:None,occlusion_query_set:None,multiview_mask:None,
            });
            pass.set_scissor_rect(sx,sy,ex-sx,ey-sy);
            pass.set_pipeline(pipeline);
            pass.set_bind_group(0,&bind,&[]);
            pass.draw(0..3,0..1);
        }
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
                let tune=self.context.data(|d|d.get_temp::<[u8;10]>(egui::Id::new("gc.glass.tune.v1"))).unwrap_or([30,58,53,15,40,45,70,50,50,100]);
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
                        if count<6 {glass.draw(&render_state.device,&mut encoder,target_texture,&target_view,rect,clipped_primitives[end].clip_rect,m,screen_descriptor.pixels_per_point,tune);count+=1;}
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
        else { format!("GPU adjustable lens V7: {} frame(s) queued",marks.min(6)) };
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
