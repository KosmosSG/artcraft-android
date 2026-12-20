// Separable six-tap binomial prefilter before each 2:1 reduction.
@group(0) @binding(0) var src: texture_2d<f32>;
@group(0) @binding(1) var filtering: sampler;
struct Blit {
    @builtin(position) pos: vec4<f32>,
    @location(0) uv: vec2<f32>,
};
@vertex fn vs(@builtin(vertex_index) index:u32) -> Blit {
    let uv = vec2<f32>(f32((index << 1u) & 2u), f32(index & 2u));
    return Blit(vec4<f32>(uv * vec2<f32>(2.0,-2.0) + vec2<f32>(-1.0,1.0),0.0,1.0),uv);
}
@fragment fn fs(v:Blit) -> @location(0) vec4<f32> {
    let delta = vec2<f32>(1.66666667)/vec2<f32>(textureDimensions(src,0));
    let dx = vec2<f32>(delta.x,0.0);
    let dy = vec2<f32>(0.0,delta.y);
    var c = textureSampleLevel(src,filtering,v.uv,0.0)*100.0;
    c += 30.0*(textureSampleLevel(src,filtering,v.uv-dx,0.0)+textureSampleLevel(src,filtering,v.uv+dx,0.0)
              +textureSampleLevel(src,filtering,v.uv-dy,0.0)+textureSampleLevel(src,filtering,v.uv+dy,0.0));
    c += 9.0*(textureSampleLevel(src,filtering,v.uv-dx-dy,0.0)+textureSampleLevel(src,filtering,v.uv+dx+dy,0.0)
             +textureSampleLevel(src,filtering,v.uv+dx-dy,0.0)+textureSampleLevel(src,filtering,v.uv-dx+dy,0.0));
    return c/256.0;
}
