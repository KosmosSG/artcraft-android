
// PhotoCraft Android. UV bands reserved by the glass mesh generator.
// Sampling stays in screen coordinates so the canvas follows pan and zoom.
fn pc_glass_optics(v: VertexOutput, linear_target: bool, deriv: vec2<f32>) -> vec4<f32> {
    let dim = vec2<f32>(textureDimensions(r_tex_color, 0));
    let scale = dim.x / r_locals.screen_size.x;
    let uv = v.tex_coord;
    let wheel = uv.x < -35.0;
    let light = uv.x > -31.0 || uv.x < -37.0;
    let dialog = uv.x < -32.5 && uv.x > -34.5;
    let unit = uv + vec2<f32>(select(select(select(32.0,34.0,dialog),30.0,light),select(36.0,38.0,light),wheel),0.0);
    let extent = vec2<f32>(0.5) / max(deriv,vec2<f32>(0.000001));
    let p = (unit * 2.0 - 1.0) * extent;
    let radius = min(min(extent.x,extent.y),select(10.0*scale,extent.x,wheel));
    let q = abs(p) - extent + vec2<f32>(radius);
    let outer = max(q,vec2<f32>(0.0));
    let dist = length(outer) + min(max(q.x,q.y),0.0) - radius;
    let normal = sign(p) * outer / max(length(outer),0.001);
    let rim = 1.0-smoothstep(0.0,max(radius,1.0),-dist);
    let center = v.position.xy / dim;
    let lens = center - normal * rim * rim * min(7.0*scale,radius*0.45) / dim;
    let weights = vec3<f32>(0.2126,0.7152,0.0722);
    let base = textureSampleLevel(r_tex_color,r_tex_sampler,lens,0.0).rgb;
    let lum = dot(base,weights);
    let spread = select(mix(3.0,10.0,smoothstep(0.05,0.88,lum)),12.0,dialog)*scale;
    var rgb = base;
    // Low-discrepancy disk around the refracted sample.
    var dir = vec2<f32>(1.0,0.0);
    for(var i=1; i<=24; i++) {
        dir = mat2x2<f32>(vec2<f32>(-0.73737,0.67549),vec2<f32>(-0.67549,-0.73737))*dir;
        rgb += textureSampleLevel(r_tex_color,r_tex_sampler,lens+dir*sqrt(f32(i)/24.0)*spread/dim,0.0).rgb;
    }
    rgb /= 25.0;
    if linear_target { rgb = gamma_from_linear_rgb(rgb); }
    let y = dot(rgb,weights);
    let vivid = mix(vec3<f32>(y),rgb,1.42);
    let ink = mix(vivid,vec3<f32>(0.048,0.069,0.096),mix(0.18,0.64,smoothstep(0.17,0.9,y)));
    let paper = mix(vivid,vec3<f32>(0.96,0.98,1.0),mix(0.78,0.45,y));
    let shine = pow(abs(dot(normal,vec2<f32>(0.7071,0.7071))),3.0);
    let edge = 1.0-smoothstep(0.25,max(1.5,scale),abs(dist+0.55*scale));
    var result = mix(select(select(ink,mix(ink,vec3<f32>(0.10,0.13,0.17),0.28),dialog),paper,light),vec3<f32>(1.0),edge*(0.16+0.48*shine));
    result = clamp(result,vec3<f32>(0.0),vec3<f32>(1.0));
    if linear_target { result = linear_from_gamma_rgb(result); }
    let alpha = (1.0-smoothstep(-1.0,0.0,dist))*v.color.a;
    return vec4<f32>(result*alpha,alpha);
}
