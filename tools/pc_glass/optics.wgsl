// PhotoCraft WGSL port of the single-lens path in QWEA0/Liquid-Glass-Android
// 09006632f03cd07eb5341a27b16175eee0fcd1ab / GlassLensRenderer.kt. Fixed light, no press.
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

// Bilinear pairs of a separable Gaussian, evaluated on the prefiltered backdrop.
// 25 fetches cover a contiguous 9x9 grid, with no stochastic sample pattern.
fn pc_blurred(at:vec2<f32>, level:i32) -> vec3<f32> {
    let step_uv = 1.0 / vec2<f32>(textureDimensions(r_tex_color,level));
    let offsets = array<f32,5>(-3.230769,-1.384615,0.0,1.384615,3.230769);
    let weights = array<f32,5>(0.07027027,0.31621622,0.22702702,0.31621622,0.07027027);
    var value = vec3<f32>(0.0);
    for(var y=0; y<5; y++) {
        for(var x=0; x<5; x++) {
            let tap = at+step_uv*vec2<f32>(offsets[x],offsets[y]);
            value += textureSampleLevel(r_tex_color,r_tex_sampler,tap,f32(level)).rgb*weights[x]*weights[y];
        }
    }
    return value;
}


// PhotoCraft Android. UV bands reserved by the glass mesh generator.
// Sampling stays in screen coordinates so the canvas follows pan and zoom.
fn pc_glass_optics(v: VertexOutput, linear_target: bool, deriv: vec2<f32>) -> vec4<f32> {
    let dim = vec2<f32>(textureDimensions(r_tex_color, 0));
    let scale = dim.x / r_locals.screen_size.x;
    let uv = v.tex_coord;
    let pen = uv.x < -38.5;
    let wheel = uv.x < -35.0;
    let light = uv.x > -31.0 || uv.x < -37.0;
    let dialog = uv.x < -32.5 && uv.x > -34.5;
    let unit = uv + vec2<f32>(select(select(select(32.0,34.0,dialog),30.0,light),select(select(36.0,38.0,light),40.0,pen),wheel),0.0);
    let extent = vec2<f32>(0.5) / max(deriv,vec2<f32>(0.000001));
    let p = (unit * 2.0 - 1.0) * extent;
    let radius = min(min(extent.x,extent.y),select(10.0*scale,extent.x,wheel));
    let q = abs(p) - extent + vec2<f32>(radius);
    let outer = max(q,vec2<f32>(0.0));
    let dist = length(outer) + min(max(q.x,q.y),0.0) - radius;
    let normal = sign(p) * outer / max(length(outer),0.001);
    let center = v.position.xy / dim;
    let weights = vec3<f32>(0.2126,0.7152,0.0722);
    // Leave the hotspot and original cursor art unobscured.
    if pen {
        let radial = length(p)/max(extent.x,1.0);
        let band = smoothstep(0.54,0.65,radial)*(1.0-smoothstep(0.91,1.0,radial));
        let refracted = center - normal*(radial-0.75)*9.0*scale/dim;
        var tone = textureSampleLevel(r_tex_color,r_tex_sampler,refracted,0.0).rgb;
        if linear_target { tone = gamma_from_linear_rgb(tone); }
        let gleam = pow(max(dot(normal,vec2<f32>(-0.60,-0.80)),0.0),4.0);
        let lip = smoothstep(0.80,0.94,radial);
        let tint = mix(vec3<f32>(0.07,0.25,0.40),vec3<f32>(0.72,0.94,1.0),lip);
        tone = mix(mix(tone,tint,0.52),vec3<f32>(1.0),gleam*0.84);
        if linear_target { tone = linear_from_gamma_rgb(tone); }
        return vec4<f32>(tone,1.0)*band*v.color.a;
    }
    // Rounded-box SDF and inward inverse-power profile. Use an analytic
    // straight-edge normal where the rounded corner gradient is zero.
    let straight = select(vec2<f32>(0.0,sign(p.y)),vec2<f32>(sign(p.x),0.0),q.x>q.y);
    let n = select(straight,normal,length(outer)>0.001);
    let bevel = min(min(extent.x,extent.y),select(13.0,19.0,wheel)*scale);
    let t = clamp(-dist/max(bevel,1.0),0.0,1.0);
    let falloff = 1.10;
    let g_b = pow(5.0,-falloff);
    let slope = (pow(1.0+4.0*t,-falloff)-g_b)/(1.0-g_b);
    let offset = -n * slope * min(12.0*scale,bevel*0.88)/dim;
    let lens = center+offset;
    let level = min(i32(textureNumLevels(r_tex_color))-1,select(2,3,scale>1.15 || dialog));
    var rgb = pc_blurred(lens,level);
    if slope > 0.001 {
        // Separate the colour channels only in the bevel, softening across its normal.
        let shift = offset * (0.16*slope);
        let soften = n*(1.6*scale*slope)/dim;
        let lod = f32(max(0,level-1));
        let red = lens-shift;
        let blue = lens+shift;
        let a = textureSampleLevel(r_tex_color,r_tex_sampler,red-soften,lod).r
            + textureSampleLevel(r_tex_color,r_tex_sampler,red+soften,lod).r;
        let b = textureSampleLevel(r_tex_color,r_tex_sampler,lens-soften,lod).g
            + textureSampleLevel(r_tex_color,r_tex_sampler,lens+soften,lod).g;
        let c = textureSampleLevel(r_tex_color,r_tex_sampler,blue-soften,lod).b
            + textureSampleLevel(r_tex_color,r_tex_sampler,blue+soften,lod).b;
        rgb = mix(rgb,vec3<f32>(a,b,c)*0.5,0.65*slope);
    }
    if linear_target { rgb = gamma_from_linear_rgb(rgb); }
    let lum = dot(rgb,weights);
    let sat = max(rgb.r,max(rgb.g,rgb.b))-min(rgb.r,min(rgb.g,rgb.b));
    let room = 1.0-smoothstep(0.2,0.85,sat);
    let hl = 1.0-smoothstep(0.75,0.98,lum);
    let vivid = mix(vec3<f32>(lum),rgb,1.0+0.26*mix(0.3,1.0,room*hl));
    let ink = mix(vivid,vec3<f32>(0.055,0.079,0.11),mix(0.20,0.64,smoothstep(0.15,0.91,lum)));
    let paper = mix(vivid,vec3<f32>(0.96,0.98,1.0),mix(0.77,0.41,lum));
    let facing = dot(n,vec2<f32>(-0.6,-0.8));
    let front = pow(max(facing,0.0),4.5);
    let back = pow(max(-facing,0.0),4.5);
    let band_w = clamp(bevel*0.30,2.0,8.0);
    let d = dist/max(scale*0.68,1.0);
    let cov = clamp(0.5-dist/1.5,0.0,1.0);
    let glow_in = clamp((-d-1.0)/2.0,0.0,1.0);
    let glow = glow_in*pow(clamp(1.0-(-d-3.0)/band_w,0.0,1.0),1.5)*cov;
    let hair = clamp(1.0-abs(d+1.0)/2.0,0.0,1.0)*cov;
    let spec = hair*(0.13+0.70*(front+back))+glow*0.10*front;
    var result = clamp(select(ink,paper,light)+vec3<f32>(spec),vec3<f32>(0.0),vec3<f32>(1.0));
    if linear_target { result = linear_from_gamma_rgb(result); }
    let alpha = cov*v.color.a;
    return vec4<f32>(result*alpha,alpha);
}
