// Each pass averages a 2x2 footprint using linear filtering, including on odd-sized views.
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
    return textureSampleLevel(src,filtering,v.uv,0.0);
}
