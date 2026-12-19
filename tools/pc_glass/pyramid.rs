// A single attachment per pass, never sample the subresource being rendered.
struct PcPyramid {
    pipeline: wgpu::RenderPipeline,
    views: Vec<wgpu::TextureView>,
    sources: Vec<wgpu::BindGroup>,
}
impl PcPyramid {
    fn new(device: &wgpu::Device, tex: &wgpu::Texture) -> Self {
        let module = device.create_shader_module(wgpu::ShaderModuleDescriptor {
            label: Some("PhotoCraft backdrop prefilter"),
            source: wgpu::ShaderSource::Wgsl(include_str!("pc_down.wgsl").into()),
        });
        let pipeline = device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
            label: Some("PhotoCraft blur pyramid"), layout: None,
            vertex: wgpu::VertexState { module:&module, entry_point:Some("vs"),
                buffers:&[], compilation_options: Default::default() },
            fragment: Some(wgpu::FragmentState {
                module:&module,entry_point:Some("fs"),compilation_options:Default::default(),
                targets:&[Some(wgpu::ColorTargetState {
                    format:tex.format(),blend:None,write_mask:wgpu::ColorWrites::ALL,
                })],
            }),
            primitive:Default::default(),depth_stencil:None,multisample:Default::default(),
            multiview_mask:None,cache:None,
        });
        let sampler = device.create_sampler(&wgpu::SamplerDescriptor {
            mag_filter:wgpu::FilterMode::Linear,min_filter:wgpu::FilterMode::Linear,
            ..Default::default()
        });
        let views: Vec<_> = (0..tex.mip_level_count()).map(|i|
            tex.create_view(&wgpu::TextureViewDescriptor {
                base_mip_level:i,mip_level_count:Some(1),..Default::default()
            })).collect();
        let layout = pipeline.get_bind_group_layout(0);
        let sources = views.iter().take(views.len()-1).map(|view|
            device.create_bind_group(&wgpu::BindGroupDescriptor {
                label:Some("PhotoCraft mip input"),layout:&layout,
                entries:&[
                    wgpu::BindGroupEntry{binding:0,resource:wgpu::BindingResource::TextureView(view)},
                    wgpu::BindGroupEntry{binding:1,resource:wgpu::BindingResource::Sampler(&sampler)},
                ],
            })).collect();
        Self {pipeline,views,sources}
    }
    fn encode(&self, enc:&mut wgpu::CommandEncoder) {
        for (source,view) in self.sources.iter().zip(self.views.iter().skip(1)) {
            let mut pass = enc.begin_render_pass(&wgpu::RenderPassDescriptor {
                label:Some("PhotoCraft prefilter"),
                color_attachments:&[Some(wgpu::RenderPassColorAttachment{
                    view,resolve_target:None,depth_slice:None,
                    ops:wgpu::Operations{load:wgpu::LoadOp::Clear(wgpu::Color::TRANSPARENT),
                        store:wgpu::StoreOp::Store},
                })],
                depth_stencil_attachment:None,timestamp_writes:None,occlusion_query_set:None,multiview_mask:None,
            });
            pass.set_pipeline(&self.pipeline);
            pass.set_bind_group(0,source,&[]);
            pass.draw(0..3,0..1);
        }
    }
}
