#!/usr/bin/env python3
"""DeckCraft port of GridCraft Android.11 Build #7, commit 2afb17f83b8b85901dad5971282ef176841731ed. Disposable candidate only."""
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
// QWEA0/Liquid-Glass-Android, GlassLensRenderer.kt @ 09006632f03cd07eb5341a27b16175eee0fcd1ab
// https://github.com/QWEA0/Liquid-Glass-Android/blob/09006632f03cd07eb5341a27b16175eee0fcd1ab/liquidglass/src/main/java/com/example/liquidglass/GlassLensRenderer.kt
// Adapted from AGSL to WGSL for GridCraft; ported to DeckCraft. Modified sampling, contrast, interaction and lighting.
//
// MIT License
//
// Copyright (c) 2025-2026 pandadog
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all
// copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
// SOFTWARE.
//
struct Params { rect: vec4f, sample_rect: vec4f, optics: vec4f, lens: vec4f, tune: vec4f, motion: vec4f };
@group(0) @binding(0) var backdrop: texture_2d<f32>;
@group(0) @binding(1) var<uniform> p: Params;
// BackdropLuminanceMeter: a tiny GPU history per visible pane. No CPU readback.
@group(0) @binding(3) var meter: texture_2d<f32>;
@fragment fn fs_meter() -> @location(0) vec4f {
    var sum=0.;
    for(var y=0;y<24;y++) {
        for(var x=0;x<24;x++) {
            let uv=(vec2f(f32(x),f32(y))+vec2f(0.5))/24.;
            let v=clamp(mix(p.rect.xy,p.rect.zw,uv),p.sample_rect.xy,p.sample_rect.zw-vec2f(1.));
            sum+=dot(textureLoad(backdrop,vec2i(v),0).rgb,vec3f(0.2126,0.7152,0.0722));
        }
    }
    let prev=textureLoad(meter,vec2i(0),0);
    let avg=sum/576.;
    let smoothed=select(avg,mix(prev.r,avg,0.35),prev.a>0.5 && p.motion.w<0.5);
    let bright=select(smoothed>0.60,smoothed>0.45,prev.g>0.5 && p.motion.w<0.5);
    return vec4f(smoothed,select(0.,1.,bright),0.,1.);
}
@vertex fn vs_main(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
    let xy = array<vec2f,3>(vec2f(-1.,-3.),vec2f(-1.,1.),vec2f(3.,1.));
    return vec4f(xy[i],0.,1.);
}
fn tap(q: vec2f) -> vec3f {
    return textureLoad(backdrop,vec2i(clamp(q,p.sample_rect.xy,p.sample_rect.zw-vec2f(1.))),0).rgb;
}
fn subpixel(q: vec2f) -> vec3f {
    let a = floor(q);
    let f = fract(q);
    return mix(mix(tap(a),tap(a+vec2f(1.,0.)),f.x),
               mix(tap(a+vec2f(0.,1.)),tap(a+vec2f(1.,1.)),f.x),f.y);
}
// DK_ANDROID_GLASS_SEPARABLE_V6: blur the captured backdrop before
// refraction, instead of sampling a sparse 5x5 grid after bending it.
// Full-resolution contiguous Gaussian. No gaps between texels or block upscaling.
fn diffuse(q:vec2f,axis:vec2f)->vec4f {
    let sigma=clamp(p.optics.y,2.,9.);
    var rgb=tap(q);
    var total=1.;
    for(var i=1;i<=18;i=i+1){
        let x=f32(i)/sigma;
        let weight=exp(-0.5*x*x);
        let delta=axis*f32(i);
        rgb+=(tap(q+delta)+tap(q-delta))*weight;
        total+=2.*weight;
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
// The last pass reuses the horizontal blur scratch space for the sharp scene.
@group(0) @binding(2) var scene: texture_2d<f32>;
fn raw_at(q:vec2f)->vec3f {
    return textureLoad(scene,vec2i(clamp(q,p.sample_rect.xy,p.sample_rect.zw-vec2f(1.))),0).rgb;
}
fn clear_at(q:vec2f)->vec3f {
    let a=floor(q);
    let f=fract(q);
    return mix(mix(raw_at(a),raw_at(a+vec2f(1.,0.)),f.x),
        mix(raw_at(a+vec2f(0.,1.)),raw_at(a+vec2f(1.)),f.x),f.y);
}
// Keep the center diffuse, with no displacement beneath menu labels.
@fragment fn fs_main(@builtin(position) pos:vec4f)->@location(0) vec4f {
    let halfsize=(p.rect.zw-p.rect.xy)*0.5;
    let local=pos.xy-(p.rect.xy+p.rect.zw)*0.5;
    let radius=min(p.optics.x,min(halfsize.x,halfsize.y));
    let q=abs(local)-halfsize+vec2f(radius);
    let depth=radius-length(max(q,vec2f(0.)))-min(max(q.x,q.y),0.);
    if depth<0. { discard; }
    let px=max(0.5,p.lens.w);
    let n=shape_normal(local,halfsize,radius);
    // PhotoCraft Glass 16, expressed in framebuffer pixels for region copies.
    let scale=px;
    let short_side=2.*min(halfsize.x,halfsize.y);
    let dist=-depth;
    let clear_material=p.tune.w>0.5;
    let light=p.optics.z<0.5;
    let press=p.tune.z;
    let base=pos.xy-vec2f(0.5);
    let weights=vec3f(0.2126,0.7152,0.0722);
    let bevel = clamp(short_side*0.30,2.0,48.0);
    let reach = min(160.0,0.70*short_side*min(1.0,short_side/max(110.0*scale,1.0)));
    let t = clamp(-dist/bevel,0.0,1.0);
    let slope = (1.0/pow(1.0+4.0*t,2.0)-0.04)/0.96;
    let delta=pos.xy-p.tune.xy;
    let sigma=clamp(short_side*0.5,1.,110.*scale);
    let bump=press*exp(-dot(delta,delta)/(0.30*sigma*sigma));
    let refr=min(reach*(1.+0.6*press),short_side*0.49);
    let offset=-n*slope*refr-delta*(bump*min(0.18,refr/(sigma*5.)));
    let lens=base+offset;
    var rgb=subpixel(lens);
    if slope>0.002 {
        let shift=offset*(0.10*slope);
        let soften=n*(2.*slope);
        let a=subpixel(lens-shift-soften).r+subpixel(lens-shift+soften).r;
        let b=subpixel(lens-soften).g+subpixel(lens+soften).g;
        let c=subpixel(lens+shift-soften).b+subpixel(lens+shift+soften).b;
        rgb=mix(rgb,vec3f(a,b,c)*0.5,0.30*slope);
    }
    let lum = dot(rgb,weights);
    let sat = max(rgb.r,max(rgb.g,rgb.b))-min(rgb.r,min(rgb.g,rgb.b));
    let room = 1.0-smoothstep(0.2,0.85,sat);
    let hl = 1.0-smoothstep(0.75,0.98,lum);
    let vivid = mix(vec3<f32>(lum),rgb,1.0+0.26*mix(0.3,1.0,room*hl));
    // Compress highlights smoothly to preserve foreground contrast on mixed artwork.
    let pane_lum = textureLoad(meter,vec2i(0),0).r;
    let e = smoothstep(0.35,0.75,mix(lum,pane_lum,0.10));
    let tint = mix(vec3<f32>(0.12,0.155,0.19),vec3<f32>(0.075,0.09,0.12),e);
    let regular = mix(vivid/(1.0+1.20*lum),tint,0.29);
    let transparent_ink = min(vivid*(0.76-0.35*e),vec3<f32>(0.42));
    let ink = select(regular,transparent_ink,clear_material);
    let paper = max(mix(vivid,vec3<f32>(0.96,0.98,1.0),select(0.74,0.57,clear_material)-0.24*lum),vec3<f32>(0.68));
    let facing = dot(n,-safe_unit(p.motion.xy));
    let front = pow(max(facing,0.0),4.5);
    let back = pow(max(-facing,0.0),4.5);
    let band_w = clamp(bevel*0.30,2.0,clamp(short_side*0.05,2.0,6.0));
    let d = dist;
    let cov = clamp(0.5-d/1.5,0.0,1.0);
    let glow_in = clamp((-d-1.0)/2.0,0.0,1.0);
    let glow = glow_in*pow(clamp(1.0-(-d-3.0)/band_w,0.0,1.0),1.5)*cov;
    let hair = clamp(1.0-abs(d+1.0)/2.0,0.0,1.0)*cov;
    let spec = (hair*0.70*(front+back)+glow*0.10*front)*(1.0-0.35*press);
    let result = clamp(select(ink,max(paper,vec3f(0.64)),light)+vec3<f32>(spec),vec3<f32>(0.0),vec3<f32>(1.0));
    return vec4f(mix(raw_at(base),result,cov*p.motion.z),1.);
}
'''
RUST = r'''
#[used]
static GLASS_NOTICE: [u8; include_bytes!("glass-license.txt").len()] = *include_bytes!("glass-license.txt");
// DK_ANDROID_GPU_BACKDROP_V3: region-copy only; no CPU readback.
use wgpu::util::DeviceExt as _;
pub(crate) type Marker = (&'static str,f32,bool,bool);
pub(crate) fn marker(p: &epaint::ClippedPrimitive) -> Option<(epaint::Rect,Marker)> {
    let epaint::Primitive::Callback(c)=&p.primitive else {return None;};
    let m=c.callback.downcast_ref::<Marker>()?;
    (m.0=="dk.optical.glass.v3" || m.0=="dk.wheel.glass").then_some((c.rect,*m))
}
#[derive(Default)]
struct Motion { last:f64, opened:f64, down:bool, since:f64, from:f32, press:f32, point:[f32;2] }
pub(crate) struct GlassState {
    history:[[wgpu::Texture;2];6], flip:[usize;6], meter:wgpu::RenderPipeline,
    motion:[Motion;6], snapshot:wgpu::Texture, scratch:wgpu::Texture, pipeline:wgpu::RenderPipeline, blur_x:wgpu::RenderPipeline, blur_y:wgpu::RenderPipeline }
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
        let history=std::array::from_fn(|_|std::array::from_fn(|_|device.create_texture(&wgpu::TextureDescriptor{
            label:Some("glass_meter"),size:wgpu::Extent3d{width:1,height:1,depth_or_array_layers:1},
            mip_level_count:1,sample_count:1,dimension:wgpu::TextureDimension::D2,format,
            usage:wgpu::TextureUsages::TEXTURE_BINDING|wgpu::TextureUsages::RENDER_ATTACHMENT,view_formats:&[],
        })));
        Self{snapshot,scratch,pipeline,blur_x,blur_y,history,flip:[0;6],meter:make_pipeline("fs_meter"),motion:Default::default()}
    }
    pub(crate) fn matches(&self,tex:&wgpu::Texture)->bool {
        self.snapshot.size()==tex.size() && self.snapshot.format()==tex.format()
    }
    pub(crate) fn draw(&mut self,device:&wgpu::Device,encoder:&mut wgpu::CommandEncoder,target:&wgpu::Texture,view:&wgpu::TextureView,rect:epaint::Rect,clip:epaint::Rect,m:Marker,scale:f32,touch:[f32;3],slot:usize,ctx:&egui::Context) {
        let now=ctx.input(|i|i.time);
        let a=&mut self.motion[slot];
        let fresh=a.last==0. || now-a.last>0.55;
        if fresh {*a=Motion{opened:now,..Default::default()};}
        a.last=now;
        let down=touch[2]>0.;
        if down!=a.down {a.down=down;a.since=now;a.from=a.press;}
        if down {a.point=[touch[0],touch[1]];}
        let t=((now-a.since)/if down{0.18}else{0.32}).clamp(0.,1.) as f32;
        a.press=a.from+((if down{1.0}else{0.0})-a.from)*(1.-(1.-t)*(1.-t));
        let enter=((now-a.opened)/0.25).clamp(0.,1.) as f32;
        let reveal=1.-(1.-enter).powi(3);
        if enter<1. || t<1. {ctx.request_repaint();}
        let (light,clear)=ctx.data(|d|(
            d.get_temp::<[f32;2]>(egui::Id::new("dk.glass.light")).unwrap_or([0.866,0.5]),
            d.get_temp::<u8>(egui::Id::new(if m.0=="dk.wheel.glass" {"dk.wheel.effective"} else {"dk.panel.mode"}))==Some(2)));
        // Marker bit 3 distinguishes standard lenses (true) from menu lenses (false).
        let blur=if clear {0.94} else {1.15};
        let clip=rect.intersect(clip);
        let w=target.width(); let h=target.height();
        let x=(clip.min.x*scale).floor().clamp(0.,w as f32) as u32;
        let y=(clip.min.y*scale).floor().clamp(0.,h as f32) as u32;
        let x2=(clip.max.x*scale).ceil().clamp(0.,w as f32) as u32;
        let y2=(clip.max.y*scale).ceil().clamp(0.,h as f32) as u32;
        if x2<=x || y2<=y {return;}
        let sx=x.saturating_sub(72); let sy=y.saturating_sub(72);
        let ex=x2.saturating_add(72).min(w); let ey=y2.saturating_add(72).min(h);
        let mut src=target.as_image_copy(); src.origin=wgpu::Origin3d{x:sx,y:sy,z:0};
        let mut dst=self.snapshot.as_image_copy(); dst.origin=src.origin;
        encoder.copy_texture_to_texture(src,dst,wgpu::Extent3d{width:ex-sx,height:ey-sy,depth_or_array_layers:1});
        let data:[f32;24]=[rect.min.x*scale,rect.min.y*scale,rect.max.x*scale,rect.max.y*scale,
            sx as f32,sy as f32,ex as f32,ey as f32,m.1*scale,(7.5*scale*blur).clamp(1.,18.),
            if m.2{1.}else{0.},if !m.3 {1.}else{0.},0.,0.,0.,scale,a.point[0]*scale,a.point[1]*scale,a.press,if clear{1.}else{0.},
            light[0],light[1],reveal,if fresh{1.}else{0.}];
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
        // Blur Y has finished reading scratch. Reuse it without a third allocation.
        let old=self.flip[slot];
        let prev=self.history[slot][old].create_view(&Default::default());
        let current=self.history[slot][1-old].create_view(&Default::default());
        self.flip[slot]=1-old;
        {
            let bindings=device.create_bind_group(&wgpu::BindGroupDescriptor{
                label:Some("glass_meter"),layout:&self.meter.get_bind_group_layout(0),
                entries:&[wgpu::BindGroupEntry{binding:0,resource:wgpu::BindingResource::TextureView(&snapshot_view)},
                    wgpu::BindGroupEntry{binding:1,resource:params.as_entire_binding()},
                    wgpu::BindGroupEntry{binding:3,resource:wgpu::BindingResource::TextureView(&prev)}],
            });
            let mut pass=encoder.begin_render_pass(&wgpu::RenderPassDescriptor{
                label:Some("glass_meter"),color_attachments:&[Some(wgpu::RenderPassColorAttachment{
                    view:&current,resolve_target:None,ops:wgpu::Operations{load:wgpu::LoadOp::Clear(wgpu::Color::TRANSPARENT),store:wgpu::StoreOp::Store},depth_slice:None})],
                depth_stencil_attachment:None,timestamp_writes:None,occlusion_query_set:None,multiview_mask:None,
            });
            pass.set_pipeline(&self.meter);pass.set_bind_group(0,&bindings,&[]);pass.draw(0..3,0..1);
        }
        let mut sharp=target.as_image_copy();
        sharp.origin=wgpu::Origin3d{x:sx,y:sy,z:0};
        let mut dest=self.scratch.as_image_copy();
        dest.origin=sharp.origin;
        encoder.copy_texture_to_texture(sharp,dest,wgpu::Extent3d{width:ex-sx,height:ey-sy,depth_or_array_layers:1});
        let bind=device.create_bind_group(&wgpu::BindGroupDescriptor{
            label:Some("glass_bind"),layout:&self.pipeline.get_bind_group_layout(0),
            entries:&[wgpu::BindGroupEntry{binding:0,resource:wgpu::BindingResource::TextureView(&snapshot_view)},
            wgpu::BindGroupEntry{binding:3,resource:wgpu::BindingResource::TextureView(&current)},
            wgpu::BindGroupEntry{binding:2,resource:wgpu::BindingResource::TextureView(&scratch_view)},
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
        let recipe = if stroke.color == Color32::from_rgb(185,185,185) { Some((true,true)) }
            else if stroke.color.b()==210 && stroke.color.g()==209 && (210..=213).contains(&stroke.color.r()) {Some((true,stroke.color.r()%2==0))}
            else if stroke.color == Color32::from_rgb(210,210,210) { Some((false,true)) }
            else if stroke.color == Color32::from_rgb(211,210,210) { Some((false,false)) }
            else if stroke.color == Color32::from_rgb(212,210,210) { Some((false,true)) }
            else if stroke.color == Color32::from_rgb(213,210,210) { Some((false,false)) }
            else { None };
        if fill.a() < 255 {
            if let Some((dark,liquid)) = recipe {
                let tag=if stroke.color.r()>=212 {"dk.wheel.glass"} else {"dk.optical.glass.v3"};
                let marker=Shape::Callback(epaint::PaintCallback{
                    rect:widget_rect,callback:std::sync::Arc::new((tag,corner_radius.nw as f32,dark,liquid)),
                });
                let mut shapes=Vec::with_capacity(3);
                if shadow != Default::default() { shapes.push(Shape::from(shadow.as_shape(widget_rect,corner_radius))); }
                // The shader paints the directional edge. Keep the frame fill and
                // geometry but suppress its solid marker outline on panel surfaces.
                let mut frame_shape = frame_shape;
                if tag == "dk.optical.glass.v3" {
                    if let Shape::Rect(rect) = &mut frame_shape {
                        rect.stroke.color = Color32::TRANSPARENT;
                    }
                }
                shapes.push(marker); shapes.push(frame_shape);
                return Shape::Vec(shapes);
            }
        }
'''
SEGMENT = r'''
            if glass_active {
                if self.dk_glass_state.as_ref().is_none_or(|s| !s.matches(target_texture)) {
                    self.dk_glass_state=Some(crate::artcraft_glass::GlassState::new(&render_state.device,target_texture.size(),target_texture.format()));
                }
                let glass=self.dk_glass_state.as_mut().expect("glass state");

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
                        if count<6 {
                            let touch=self.context.input(|i| i.pointer.interact_pos().filter(|p| i.pointer.primary_down() && rect.contains(*p)).map_or([0.0;3],|p|[p.x,p.y,1.0]));
                            glass.draw(&render_state.device,&mut encoder,target_texture,&target_view,rect,clipped_primitives[end].clip_rect,m,screen_descriptor.pixels_per_point,touch,count,&self.context);count+=1;}
                    }
                    start=end+1;
                }
            } else {
'''
def stage(egui):
    popup=egui/"crates/egui/src/containers/popup.rs"
    anchor="            style.apply(ui.style_mut());"
    # Set local visuals before applying the menu-specific spacing and button rules.
    # The app theme and the Dark mode checkbox still read the workspace context.
    s=once(popup.read_text(),anchor,'''            crate::glass::ensure(ui.ctx());
            let wheel_menu=crate::glass::wheel_layer(layer_id.id);
            let ready = matches!(kind, PopupKind::Menu | PopupKind::Popup) && ui.ctx().data(|d|
                if wheel_menu {d.get_temp::<u8>(crate::Id::new("dk.wheel.effective")).unwrap_or(0)!=0}
                else {d.get_temp::<bool>(crate::Id::new("dk.glass.gpu.capable")).unwrap_or(false)});
            if ready {
                let v=ui.visuals_mut();
                let ink=if v.dark_mode {crate::Color32::WHITE} else {crate::Color32::from_gray(24)};
                let highlight=if v.dark_mode {crate::Color32::from_white_alpha(54)} else {crate::Color32::from_black_alpha(40)};
                v.override_text_color=Some(ink);
                v.widgets.inactive.weak_bg_fill=crate::Color32::TRANSPARENT;
                v.widgets.hovered.weak_bg_fill=highlight;
                v.widgets.hovered.bg_fill=highlight;
                v.widgets.open.weak_bg_fill=highlight;
                v.widgets.hovered.corner_radius=crate::CornerRadius::same(7);
                v.widgets.active.weak_bg_fill=highlight;
            }
'''+anchor)
    anchor="            let frame = frame.unwrap_or_else(|| Frame::popup(ui.style()));"
    popup.write_text(once(s,anchor,anchor+'''
            // DK_LIGHT_MENU_V6. Preserve the original margins and anchor geometry.
            let frame = if ready {
                let mut lens=frame.inner_margin(crate::Margin::same(8)).corner_radius(12u8)
                    .stroke((0.5,crate::Color32::from_rgb(if wheel_menu {213} else {211},if ui.visuals().dark_mode {209} else {210},210)))
                    .fill(crate::Color32::from_white_alpha(8));
                lens.shadow=epaint::Shadow {offset:[0,5],blur:18,spread:0,color:crate::Color32::from_black_alpha(23)};
                lens
            } else {frame};'''))
    frame=egui/"crates/egui/src/containers/frame.rs"
    frame.write_text(once(frame.read_text(),"        if shadow == Default::default() {\n            frame_shape",FRAME+"\n        if shadow == Default::default() {\n            frame_shape"))
    wgpu=egui/"crates/egui-wgpu/src"
    (wgpu/"glass-license.txt").write_text(Path(__file__).with_name("glass-license.txt").read_text())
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
    s=once(s,"    screen_capture_state: Option<CaptureState>,","    screen_capture_state: Option<CaptureState>,\n    glass_tilt: GlassTilt,\n    dk_glass_state: Option<crate::artcraft_glass::GlassState>,")
    s=once(s,"            screen_capture_state: None,","            screen_capture_state: None,\n            glass_tilt: GlassTilt::default(),\n            dk_glass_state: None,")
    s=once(s,"        let mut capture_buffer = None;",'''        // DK_ANDROID_GLASS_DIAGNOSTICS_V4
        let marks=clipped_primitives.iter().filter(|p|crate::artcraft_glass::marker(p).is_some()).count();
        let capable=self.options.msaa_samples<=1 && self.options.depth_stencil_format.is_none()
            && surface_state.width<=4096 && surface_state.height<=4096;
        let glass_active=capable && marks>0;
        self.glass_tilt.observe(&self.context,glass_active);
        let changed=self.context.data_mut(|d| {
            let visible=egui::Id::new("dk.glass.active");
            let switched=d.get_temp::<bool>(visible)!=Some(glass_active);
            if switched { d.insert_temp(visible,glass_active); }
            let hardware=egui::Id::new("dk.glass.hardware");
            let hardware_changed=d.get_temp::<bool>(hardware)!=Some(capable);
            if hardware_changed {d.insert_temp(hardware,capable);}
            let capable=capable && d.get_temp::<u8>(egui::Id::new("dk.panel.mode")).unwrap_or(0)!=0;
            let key=egui::Id::new("dk.glass.gpu.capable");
            if d.get_temp::<bool>(key)==Some(capable) {return switched || hardware_changed;}
            d.insert_temp(key,capable);
            true
        });
        if changed { self.context.request_repaint_of(viewport_id); }
        if !glass_active { self.dk_glass_state=None; }
        let mut capture_buffer = None;''')
    s=once(s,"let target_texture = if capture {","let target_texture = if capture || glass_active {")
    anchor='            let render_pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {\n                label: Some("egui_render"),'
    s=once(s,anchor,SEGMENT+anchor)
    anchor="            if capture && let Some(capture_state) = &mut self.screen_capture_state {"
    s=once(s,anchor,"            }\n            if glass_active && !capture && let Some(state)=&self.screen_capture_state { state.present(output_frame.as_ref(),&mut encoder); }\n"+anchor)
    s+=r'''
// Android gravity affects only the reflection direction, never document input.
// Lifetime belongs to the painter. Dropping the token stops the queue even on teardown.
#[derive(Default)]
struct GlassTilt {
    lease: Option<std::sync::Arc<()>>,
}
impl GlassTilt {
    fn observe(&mut self, context: &egui::Context, visible: bool) {
        if !visible || !context.input(|i| i.focused) {
            self.lease = None;
            return;
        }
        #[cfg(target_os="android")]
        if self.lease.is_none() {
            let token = std::sync::Arc::new(());
            let live = std::sync::Arc::downgrade(&token);
            let ctx = context.clone();
            self.lease = Some(token);
            // Failure to start leaves the shader's fixed light intact.
            let _ = std::thread::Builder::new().name("GlassGravity".into()).spawn(move || {
                glass_gravity::listen(live,ctx);
            });
        }
    }
}

#[cfg(target_os="android")]
mod glass_gravity {
    use std::ffi::c_void;
    type Handle = *mut c_void;

    // ASensorEvent header and payload union, with the NDK's four reserved words.
    #[repr(C)]
    #[derive(Default)]
    struct Event {
        version: i32, sensor: i32, kind: i32, reserved: i32,
        timestamp: i64, data: [f32;16], flags: u32, padding: [u32;3],
    }
    const _: () = assert!(std::mem::size_of::<Event>() == 104);
    #[link(name="android")]
    unsafe extern "C" {
        fn ALooper_prepare(options:i32) -> Handle;
        fn ALooper_pollOnce(timeout:i32,fd:*mut i32,events:*mut i32,data:*mut Handle) -> i32;
        fn ASensorManager_getInstance() -> Handle;
        fn ASensorManager_getDefaultSensor(manager:Handle,kind:i32) -> Handle;
        fn ASensorManager_createEventQueue(manager:Handle,looper:Handle,id:i32,
            callback:Option<unsafe extern "C" fn(i32,i32,Handle)->i32>,data:Handle) -> Handle;
        fn ASensorManager_destroyEventQueue(manager:Handle,queue:Handle) -> i32;
        fn ASensorEventQueue_registerSensor(queue:Handle,sensor:Handle,period:i32,latency:i64) -> i32;
        fn ASensorEventQueue_getEvents(queue:Handle,event:*mut Event,count:usize) -> isize;
        fn ASensorEventQueue_disableSensor(queue:Handle,sensor:Handle) -> i32;
    }
    struct Queue(Handle,Handle,Handle);
    impl Drop for Queue {
        fn drop(&mut self) {
            // SAFETY: all handles checked for null and owned on this thread.
            unsafe {
                ASensorEventQueue_disableSensor(self.1,self.2);
                ASensorManager_destroyEventQueue(self.0,self.1);
            }
        }
    }
    pub(super) fn listen(live:std::sync::Weak<()>,ctx:egui::Context) {
        use std::ptr::null_mut;
        // SAFETY: looper is local to this dedicated thread. No pointers escape it.
        // The queue has no native callback. Each read supplies one aligned NDK event.
        unsafe {
            let manager=ASensorManager_getInstance();
            if manager.is_null() {return;}
            let gravity=ASensorManager_getDefaultSensor(manager,9);
            if gravity.is_null() {return;}
            let looper=ALooper_prepare(1);
            if looper.is_null() {return;}
            let queue=ASensorManager_createEventQueue(manager,looper,1,None,null_mut());
            if queue.is_null() {return;}
            let _guard=Queue(manager,queue,gravity);
            if ASensorEventQueue_registerSensor(queue,gravity,80000,0)<0 {return;}
            let key=egui::Id::new("dk.glass.light");
            let mut last=ctx.data(|d|d.get_temp::<[f32;2]>(key)).unwrap_or([0.866,0.5]);
            let mut angle=last[1].atan2(last[0]);
            while live.strong_count()!=0 {
                let id=ALooper_pollOnce(350,null_mut(),null_mut(),null_mut());
                if id == -4 { break; }
                if id!=1 {continue;}
                let mut ev=Event::default();
                let mut target=None;
                while ASensorEventQueue_getEvents(queue,&mut ev,1)==1 {
                    if ev.kind==9 && ev.data[0].is_finite() && ev.data[1].is_finite() {
                        target=Some(0.524+0.070*ev.data[0]-0.045*ev.data[1]);
                    }
                }
                let Some(target)=target else {continue};
                angle+=(target-angle)*0.42;
                let next=[angle.cos(),angle.sin()];
                if (next[0]-last[0]).hypot(next[1]-last[1])<0.035 {continue;}
                if live.strong_count()==0 || !ctx.input(|i|i.focused) {continue;}
                last=next;
                ctx.data_mut(|d|d.insert_temp(key,next));
                ctx.request_repaint();
            }
        }
    }
}
'''
    p.write_text(s)
    print("PASS: staged GPU region blur and edge lens; actual device rendering pending")
