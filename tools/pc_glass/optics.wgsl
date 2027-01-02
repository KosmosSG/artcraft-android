// PhotoCraft WGSL port of the single-lens path in QWEA0/Liquid-Glass-Android
// 09006632f03cd07eb5341a27b16175eee0fcd1ab / GlassLensRenderer.kt. V2 fixed light and local press.
// https://github.com/QWEA0/Liquid-Glass-Android/blob/main/docs/LIQUID_GLASS_V2.md
// Backdrop prefilter replaces Android RenderEffect on the WGPU surface.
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

// Phase-correct Gaussian. Pair adjacent texels *after* evaluating their
// distances from the fractional lens position. The footprint slides without
// changing brightness as the lens crosses a mip texel. 10x10 via 25 reads.
fn pc_blurred(at:vec2<f32>, level:i32) -> vec3<f32> {
    let size = vec2<f32>(textureDimensions(r_tex_color,level));
    let pos = at*size-vec2<f32>(0.5);
    let base = floor(pos);
    let phase = pos-base;
    var coords:array<vec2<f32>,5>;
    var weight:array<vec2<f32>,5>;
    var total = vec2<f32>(0.0);
    for(var i=0; i<5; i++) {
        let k = vec2<f32>(f32(2*i-4));
        let a = k-phase;
        let b = a+vec2<f32>(1.0);
        // Smoothly truncate at five texels so a tap entering/leaving has zero weight.
        let wa = exp(-0.125*a*a)*(vec2<f32>(1.0)-smoothstep(vec2<f32>(4.0),vec2<f32>(5.0),abs(a)));
        let wb = exp(-0.125*b*b)*(vec2<f32>(1.0)-smoothstep(vec2<f32>(4.0),vec2<f32>(5.0),abs(b)));
        weight[i] = wa+wb;
        coords[i] = (base+k+vec2<f32>(0.5)+wb/weight[i])/size;
        total += weight[i];
    }
    var value = vec3<f32>(0.0);
    for(var y=0; y<5; y++) {
        for(var x=0; x<5; x++) {
            let tap = vec2<f32>(coords[x].x,coords[y].y);
            value += textureSampleLevel(r_tex_color,r_tex_sampler,tap,f32(level)).rgb*weight[x].x*weight[y].y;
        }
    }
    return value/(total.x*total.y);
}

// PhotoCraft Android. UV bands reserved by the glass mesh generator.
// Sampling stays in screen coordinates so the canvas follows pan and zoom.
fn pc_glass_optics(v: VertexOutput, linear_target: bool, deriv: vec2<f32>) -> vec4<f32> {
    let dim = vec2<f32>(textureDimensions(r_tex_color, 0));
    let scale = dim.x / r_locals.screen_size.x;
    let uv = v.tex_coord;
    let compass = uv.x < -40.5 && uv.x > -42.5;
    let pen = uv.x < -38.5 && !compass;
    let show_pinpoint = uv.x < -44.5;
    let clear_lens = uv.x < -42.5;
    let wheel = uv.x < -35.0;
    let light = uv.x > -31.0 || uv.x < -37.0;
    let dialog = uv.x < -32.5 && uv.x > -34.5;
    var unit = uv + vec2<f32>(select(select(select(32.0,34.0,dialog),30.0,light),select(select(36.0,38.0,light),40.0,pen),wheel),0.0);
    let document_sheet = uv.y > 3.5;
    if document_sheet { unit.y -= 4.0; }
    let clear_material = uv.y > 1.5 && !document_sheet;
    if clear_material { unit.y -= 2.0; }
    if compass { unit.x = uv.x+42.0; }
    if clear_lens { unit.x = uv.x+select(44.0,46.0,show_pinpoint); }
    let extent = vec2<f32>(0.5) / max(deriv,vec2<f32>(0.000001));
    let p = (unit * 2.0 - 1.0) * extent;
    let radius = min(min(extent.x,extent.y),select(14.0*scale,extent.x,wheel));
    let q = abs(p) - extent + vec2<f32>(radius);
    let outer = max(q,vec2<f32>(0.0));
    let dist = length(outer) + min(max(q.x,q.y),0.0) - radius;
    let normal = sign(p) * outer / max(length(outer),0.001);
    let center = v.position.xy / dim;
    let weights = vec3<f32>(0.2126,0.7152,0.0722);
    // Compact optics use the sharp source, without requesting a full blur pyramid.
    if pen || compass {
        let radial = length(p)/max(extent.x,1.0);
        // The full hover lens samples the live canvas. Use a curved surface
        // and Snell refraction, retaining the centre and original tool scale.
        let incident = vec3<f32>(0.0,0.0,-1.0);
        let xy = p/max(extent.x,1.0)*0.91;
        let surface_n = normalize(vec3<f32>(xy,sqrt(max(0.001,1.0-dot(xy,xy)))));
        let ray = refract(incident,surface_n,1.0/1.48);
        let optical_path = extent.x*(0.46+0.22*surface_n.z);
        let shift_uv = ray.xy*optical_path/(max(0.01,-ray.z)*dim);
        let bend = radial*(0.04 + 0.13*smoothstep(0.62,1.0,radial));
        let at = center+select(-normal*bend*extent.x/dim,shift_uv*smoothstep(0.14,0.88,radial),pen);
        var tone = textureSampleLevel(r_tex_color,r_tex_sampler,at,0.0).rgb;
        if pen {
            let fringe=shift_uv*0.035*radial*radial;
            tone.r=textureSampleLevel(r_tex_color,r_tex_sampler,at-fringe,0.0).r;
            tone.b=textureSampleLevel(r_tex_color,r_tex_sampler,at+fringe,0.0).b;
        }
        // Compact glass uses level zero to avoid a full-screen pass on pen motion.
        let diffusion = select(0.96*smoothstep(0.15,0.76,radial),1.0,compass);
        if diffusion > 0.001 { tone = mix(tone,pc_blurred(at,0),diffusion); }
        if linear_target { tone = gamma_from_linear_rgb(tone); }
        let bright = smoothstep(0.30,0.74,dot(tone,weights));
        let edge_dist = -dist;
        let edge_width = max(1.0,scale*0.70);
        let hair = 1.0-smoothstep(0.0,edge_width*1.18,abs(edge_dist-edge_width));
        let face = dot(normal,vec2<f32>(-0.60,-0.80));
        let gleam = pow(max(face,0.0),5.0);
        let glint = pow(max(-face,0.0),6.0);
        let white = vec3<f32>(1.0);
        let ink = vec3<f32>(0.055,0.075,0.095);
        let contrast = mix(white,ink,bright);
        let ice = vec3<f32>(0.42,0.82,1.0);
        if compass {
            tone = mix(tone,vec3<f32>(0.052,0.100,0.162),0.50+0.28*bright);
            tone += vec3<f32>(0.12)*smoothstep(0.0,1.0,-p.y/extent.y);
        } else if !clear_lens {
            tone = mix(tone,ice,0.21);
        } else {
            tone = mix(tone,contrast,0.055);
        }
        let sheen = gleam*smoothstep(0.44,0.96,radial);
        tone = mix(tone,white,0.27*sheen);
        tone = mix(tone,select(ice,white,clear_lens),glint*0.20*smoothstep(0.60,0.97,radial));
        let rim = mix(select(contrast,ice,compass),white,gleam);
        tone = mix(tone,rim,hair*(0.54+0.39*max(gleam,glint)));
        if pen {
            // A graduated frosted annulus leaves the exact brush hotspot visible.
            let annulus = smoothstep(0.20,0.86,radial);
            let inner = 1.0-smoothstep(0.0,max(1.0,scale),abs(edge_dist-2.4*edge_width));
            tone = mix(tone,contrast,annulus*0.14);
            tone = mix(tone,white,inner*(0.08+0.30*max(gleam,glint)));
            let reflected=reflect(incident,surface_n);
            let highlight=pow(max(0.0,dot(reflected,normalize(vec3<f32>(-0.52,-0.73,0.44)))),24.0);
            let fresnel=0.04+0.96*pow(1.0-surface_n.z,5.0);
            tone=mix(tone,white,clamp(highlight*0.68+fresnel*0.55,0.0,1.0));
        }
        if show_pinpoint {
            let dot_radius = max(1.15,scale*0.92);
            let dot_coverage = 1.0-smoothstep(dot_radius-0.52,dot_radius+0.52,length(p));
            tone = mix(tone,select(white,ink,bright>0.48),dot_coverage);
        }
        if linear_target { tone = linear_from_gamma_rgb(tone); }
        let coverage = (1.0-smoothstep(-1.25,0.0,dist))*v.color.a;
        return vec4<f32>(tone*coverage,coverage);
    }
    // Rounded-box SDF and inward inverse-power profile. Use an analytic
    // straight-edge normal where the rounded corner gradient is zero.
    let straight = select(vec2<f32>(0.0,sign(p.y)),vec2<f32>(sign(p.x),0.0),q.x>q.y);
    let n = select(straight,normal,length(outer)>0.001);
    // V2 adaptive scaling. Distances are framebuffer pixels, not dp.
    let short_side = 2.0*min(extent.x,extent.y);
    let bevel = clamp(short_side*0.30,2.0,48.0);
    let reach = min(160.0,0.70*short_side*min(1.0,short_side/max(110.0*scale,1.0)));
    let t = clamp(-dist/bevel,0.0,1.0);
    let slope = (1.0/pow(1.0+4.0*t,2.0)-0.04)/0.96;
    let params = clamp(v.color.rgb/max(v.color.a,0.001),vec3<f32>(0.0),vec3<f32>(1.0));
    let press = select(params.b,0.0,wheel);
    let refr = reach*(1.0+0.60*press);
    var offset = -n*slope*refr;
    if press>0.0 {
        // Smooth the central singularity and confine the bump to the touched row.
        let delta = (unit-params.xy)*2.0*extent;
        let sigma = clamp(short_side*0.5,1.0,110.0*scale);
        let bump = press*exp(-dot(delta,delta)/(0.30*sigma*sigma));
        offset -= delta*(bump*min(0.18,refr/(sigma*5.0)));
    }
    let lens = center+offset/dim;
    let level = min(i32(textureNumLevels(r_tex_color))-1,select(select(2,3,!clear_material && (scale>1.15 || dialog)),4,document_sheet));
    var rgb = pc_blurred(lens,level);
    if slope > 0.002 {
        // Inward mirror band. Filter along the outward normal to avoid hard fringes.
        let shift = offset*(0.10*slope)/dim;
        let soften = n*(2.0*slope)/dim;
        let lod = f32(level);
        let red = lens-shift;
        let blue = lens+shift;
        let a = textureSampleLevel(r_tex_color,r_tex_sampler,red-soften,lod).r
            + textureSampleLevel(r_tex_color,r_tex_sampler,red+soften,lod).r;
        let b = textureSampleLevel(r_tex_color,r_tex_sampler,lens-soften,lod).g
            + textureSampleLevel(r_tex_color,r_tex_sampler,lens+soften,lod).g;
        let c = textureSampleLevel(r_tex_color,r_tex_sampler,blue-soften,lod).b
            + textureSampleLevel(r_tex_color,r_tex_sampler,blue+soften,lod).b;
        rgb = mix(rgb,vec3<f32>(a,b,c)*0.5,0.30*slope);
    }
    if linear_target { rgb = gamma_from_linear_rgb(rgb); }
    let lum = dot(rgb,weights);
    let sat = max(rgb.r,max(rgb.g,rgb.b))-min(rgb.r,min(rgb.g,rgb.b));
    let room = 1.0-smoothstep(0.2,0.85,sat);
    let hl = 1.0-smoothstep(0.75,0.98,lum);
    let vivid = mix(vec3<f32>(lum),rgb,1.0+0.26*mix(0.3,1.0,room*hl));
    // Compress highlights smoothly to preserve foreground contrast on mixed artwork.
    let e = smoothstep(0.35,0.75,lum);
    let tint = mix(vec3<f32>(0.12,0.155,0.19),vec3<f32>(0.075,0.09,0.12),e);
    let regular = mix(vivid/(1.0+1.20*lum),tint,0.29);
    let transparent_ink = min(vivid*(0.76-0.35*e),vec3<f32>(0.42));
    let ink = select(regular,transparent_ink,clear_material);
    let paper = max(mix(vivid,vec3<f32>(0.96,0.98,1.0),select(0.74,0.57,clear_material)-0.24*lum),vec3<f32>(0.68));
    let facing = dot(n,vec2<f32>(-0.8660254,-0.5));
    let front = pow(max(facing,0.0),4.5);
    let back = pow(max(-facing,0.0),4.5);
    let band_w = clamp(bevel*0.30,2.0,clamp(short_side*0.05,2.0,6.0));
    let d = dist;
    let cov = clamp(0.5-d/1.5,0.0,1.0);
    let glow_in = clamp((-d-1.0)/2.0,0.0,1.0);
    let glow = glow_in*pow(clamp(1.0-(-d-3.0)/band_w,0.0,1.0),1.5)*cov;
    let hair = clamp(1.0-abs(d+1.0)/2.0,0.0,1.0)*cov;
    let spec = (hair*0.70*(front+back)+glow*0.10*front)*(1.0-0.35*press);
    var result = clamp(select(ink,paper,light)+vec3<f32>(spec),vec3<f32>(0.0),vec3<f32>(1.0));
    if document_sheet {
        // Diffuse the Home page lettering. Keep highlights strongest at the rim.
        let falloff = 1.0-smoothstep(0.0,1.1,length(unit-vec2<f32>(0.04,-0.08)));
        let sheen = vec3<f32>(0.045,0.061,0.083)*falloff;
        let slate = vec3<f32>(0.106,0.116,0.137)+sheen;
        let pearl = vec3<f32>(0.896,0.913,0.936)+sheen*0.75;
        let edge_gain = 1.0-smoothstep(0.0,14.0*scale,-d);
        let transmission = 0.22+0.26*edge_gain;
        let material = mix(select(slate,pearl,light),select(regular,paper,light),transmission);
        result = clamp(material + vec3<f32>(spec*0.74+hair*0.12+glow*0.045),vec3<f32>(0.0),vec3<f32>(1.0));
    }
    if linear_target { result = linear_from_gamma_rgb(result); }
    let alpha = cov*v.color.a;
    return vec4<f32>(result*alpha,alpha);
}
