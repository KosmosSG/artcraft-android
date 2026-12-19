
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
    let rim = 1.0-smoothstep(0.0,clamp(radius,1.0,14.0*scale),-dist);
    let center = v.position.xy / dim;
    let lens = center - normal * rim * rim * min(8.0*scale,radius*0.62) / dim;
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
    let base = textureSampleLevel(r_tex_color,r_tex_sampler,lens,0.0).rgb;
    // A fixed footprint prevents sharp text edges from leaking through the blur.
    let spread = select(select(10.0,12.5,dialog),8.5,wheel)*scale;
    var rgb = base;
    // Low-discrepancy disk around the refracted sample.
    var dir = vec2<f32>(1.0,0.0);
    for(var i=1; i<=36; i++) {
        dir = mat2x2<f32>(vec2<f32>(-0.73737,0.67549),vec2<f32>(-0.67549,-0.73737))*dir;
        rgb += textureSampleLevel(r_tex_color,r_tex_sampler,lens+dir*pow(f32(i)/36.0,0.69)*spread/dim,0.0).rgb;
    }
    rgb /= 37.0;
    if linear_target { rgb = gamma_from_linear_rgb(rgb); }
    let y = dot(rgb,weights);
    let vivid = mix(vec3<f32>(y),rgb,1.29);
    let ink = mix(vivid,vec3<f32>(0.048,0.069,0.096),mix(0.10,0.60,smoothstep(0.19,0.94,y)));
    let paper = mix(vivid,vec3<f32>(0.96,0.98,1.0),mix(0.72,0.37,y));
    let shine = pow(abs(dot(normal,vec2<f32>(0.7071,0.7071))),3.0);
    let edge = 1.0-smoothstep(0.25,max(1.5,scale),abs(dist+0.55*scale));
    var result = mix(select(select(ink,mix(ink,vec3<f32>(0.10,0.13,0.17),0.14),dialog),paper,light),vec3<f32>(1.0),edge*(0.24+0.53*shine));
    result = clamp(result,vec3<f32>(0.0),vec3<f32>(1.0));
    if linear_target { result = linear_from_gamma_rgb(result); }
    let alpha = (1.0-smoothstep(-1.0,0.0,dist))*v.color.a;
    return vec4<f32>(result*alpha,alpha);
}
