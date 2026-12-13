//! PXC-inspired native AI Studio. Independent ComfyUI client, no Python or bundled weights.
//! Candidate only. Images and prompts leave the device only after explicit per-job consent.
use crate::{ai_tools::ComfyEndpoint, pxc_graph::{self, Mode, Request}, pxc_transport::Client};
use photocraft_doc::{ColorMode, Document, Layer, LayerContent, LayerMask, PixelFormat, Rect, SampleType, Size, Surface};
use photocraft_engine::Session;
use std::{sync::{Arc, Mutex, atomic::{AtomicBool, Ordering}, mpsc::{self, Receiver, TryRecvError}},
    time::{Duration, Instant, SystemTime, UNIX_EPOCH}};

const MAX_PIXELS: u64 = pxc_graph::MAX_PIXELS;
const MAX_BYTES: usize = 24 * 1024 * 1024;

#[derive(Clone, Copy, PartialEq, Eq)]
enum Tool { Text, Fill, Remove, Expand, Upscale }
impl Tool {
    const ALL: [Self;5] = [Self::Text,Self::Fill,Self::Remove,Self::Expand,Self::Upscale];
    fn label(self) -> &'static str {
        match self { Self::Text=>"Text to Image", Self::Fill=>"Generative Fill",
            Self::Remove=>"Remove Object", Self::Expand=>"Generative Expand", Self::Upscale=>"AI Upscale" }
    }
}

#[derive(Clone,Copy,PartialEq,Eq)]
enum Backend { Comfy, Vulkan, Auto }
impl Backend {
    fn label(self)->&'static str { match self {Self::Comfy=>"ComfyUI",Self::Vulkan=>"Vulkan (sd-server)",Self::Auto=>"Auto (prefer local sd-server)"} }
}
struct Job {
    backend: Backend, gpu_address:String, steps:u32, progress:Arc<Mutex<String>>,
    tool: Tool, address: String, lan: bool, checkpoint: String, upscale: String,
    prompt: String, negative: String, width: u32, height: u32, margin: [u32;4],
    factor: u32, seed: u64, source: Option<Arc<Document>>,
}
enum ResultImage { Layer(Layer), New(Document) }
struct Origin {
    generation: u64, doc: Option<(u64,u64,Option<Surface>)>,
}
impl Origin {
    fn capture(session: &Session) -> Self {
        Self { generation: session.active_generation(),
            doc: session.active().map(|s|(s.doc.id.0,s.revision,s.doc.selection.clone())) }
    }
    fn matches(&self, session: &Session) -> bool {
        self.generation == session.active_generation() && match (&self.doc,session.active()) {
            (None,None)=>true,
            (Some((id,rev,mask)),Some(s))=>*id==s.doc.id.0 && *rev==s.revision && mask.as_ref()==s.doc.selection.as_ref(),
            _=>false,
        }
    }
}

pub(crate) struct Studio {
    open: bool, tool: Tool, address: String, lan: bool, consent: bool, checkpoint: String,
    upscale: String, prompt: String, negative: String, width: u32, height: u32,
    margin: [u32;4], factor: u32, seed: u64, status: String,
    pending: Option<Receiver<Result<ResultImage,String>>>, origin: Option<Origin>,
    cancel: Option<Arc<AtomicBool>>,
    probe: Option<Receiver<Result<(String,Vec<String>,Vec<String>),String>>>,
    backend:Backend, gpu_address:String, steps:u32, connection:String,
    checkpoints:Vec<String>, upscalers:Vec<String>, loaded:bool,
    progress:Arc<Mutex<String>>, started:Option<Instant>,
}
impl Default for Studio {
    fn default()->Self {
        Self { open:false, tool:Tool::Text, address:"http://127.0.0.1:8188".into(), lan:false, consent:false,
            checkpoint:String::new(), upscale:String::new(), prompt:String::new(), negative:String::new(),
            width:256,height:256,margin:[0,0,128,128],factor:2,seed:42,
            status:"Connect to a trusted ComfyUI server.".into(),pending:None,origin:None,cancel:None,probe:None,
            backend:Backend::Comfy,gpu_address:"http://127.0.0.1:7860".into(),steps:30,
            connection:"Not tested".into(),checkpoints:Vec::new(),upscalers:Vec::new(),loaded:false,
            progress:Arc::new(Mutex::new(String::new())),started:None }
    }
}

impl Studio {
    fn cancel(&mut self) {
        if let Some(c)=self.cancel.take() { c.store(true,Ordering::Release); }
        self.pending=None; self.origin=None; self.started=None;
        self.status="Cancelled locally. The server may still finish its queued job.".into();
    }
    pub(crate) fn show(&mut self, ui: &mut egui::Ui, session: &mut Session)->bool {
        // Separate candidate-only panel; do not replace the existing Pc/AI menu.
        let ctx=ui.ctx().clone();
        if !self.loaded {
            ctx.data_mut(|d| {
                if let Some(v)=d.get_persisted::<String>(egui::Id::new("pxc_cpu_address")){self.address=v;}
                if let Some(v)=d.get_persisted::<String>(egui::Id::new("pxc_gpu_address")){self.gpu_address=v;}
                if let Some(v)=d.get_persisted::<String>(egui::Id::new("pxc_checkpoint")){self.checkpoint=v;}
                if let Some(v)=d.get_persisted::<u32>(egui::Id::new("pxc_steps")){self.steps=v.clamp(1,50);}
            });
            self.loaded=true;
        }
        egui::Panel::top("pc_pxc_studio_entry").show(ui, |ui| {
            if ui.button("AI Studio ✦").clicked() { self.open=true; ctx.request_repaint(); }
        });
        let mut changed=false;
        if self.pending.is_some() && !self.origin.as_ref().is_some_and(|o|o.matches(session)) {
            self.cancel();
            self.status="Document or selection changed. AI result discarded.".into();
        }
        if let Some(r)=self.pending.as_ref().map(|rx|rx.try_recv()) {
            match r {
                Ok(result)=>{
                    self.pending=None; self.cancel=None; self.started=None;
                    let valid=self.origin.take().is_some_and(|o|o.matches(session));
                    self.status=if !valid || !self.open { "AI result discarded.".into() }
                    else { match result {
                        Ok(ResultImage::Layer(layer))=>{
                            match session.edit("AI Studio · Generative edit", |doc,active| {
                                // Root top layer, not an arbitrary nested/clipped group.
                                *active=Some(doc.insert_above(None,layer)); Ok(())
                            }) {
                                Ok(())=>{changed=true;"Created a masked AI layer. Undo/Redo available.".into()},
                                Err(_)=>"Could not insert AI layer.".into(),
                            }
                        }
                        Ok(ResultImage::New(doc))=>{
                            session.add_document(doc,None);
                            changed=true;
                            "Created new result document. Original document unchanged.".into()
                        }
                        Err(e)=>e,
                    }};
                }
                Err(TryRecvError::Disconnected)=>{self.cancel();self.status="AI worker stopped.".into();}
                Err(TryRecvError::Empty)=>ctx.request_repaint_after(Duration::from_millis(200)),
            }
        }
        if let Some(result)=self.probe.as_ref().map(|r|r.try_recv()) {
            match result {
                Ok(r)=>{self.probe=None;match r {Ok((message,models,upscalers))=>{self.connection=message;self.checkpoints=models;self.upscalers=upscalers;},Err(e)=>{self.connection=e;}}}
                Err(TryRecvError::Disconnected)=>{self.probe=None;self.connection="Connection test stopped.".into();}
                Err(TryRecvError::Empty)=>ctx.request_repaint_after(Duration::from_millis(200)),
            }
        }
        if !self.open {return changed;}
        let mut open=self.open;
        let pending=self.pending.is_some();
        egui::Window::new("PhotoCraft · PXC AI Studio")
            .id(egui::Id::new("pc_pxc_studio"))
            .open(&mut open).resizable(true).collapsible(false)
            .default_width(420.0).show(&ctx,|ui|{
                egui::ScrollArea::vertical().max_height(520.0).show(ui,|ui|{
                    ui.add_enabled_ui(!pending,|ui|{
                        let old_backend=self.backend;
                        ui.add_enabled_ui(self.probe.is_none(),|ui|{
                            egui::ComboBox::from_id_salt("pxc-backend").selected_text(self.backend.label()).show_ui(ui,|ui|{
                                for backend in [Backend::Comfy,Backend::Vulkan,Backend::Auto]{ui.selectable_value(&mut self.backend,backend,backend.label());}
                            });
                            if self.backend!=Backend::Vulkan {
                                ui.label("ComfyUI address (trusted private network)");
                                if ui.text_edit_singleline(&mut self.address).changed(){self.connection="Not tested".into();self.checkpoints.clear();self.upscalers.clear();}
                                if ui.checkbox(&mut self.lan,"Allow unencrypted private-LAN HTTP").changed(){self.connection="Not tested".into();}
                            }
                            if self.backend!=Backend::Comfy{
                                ui.label("Local sd-server address (Vulkan configured in Linux Lab)");
                                if ui.text_edit_singleline(&mut self.gpu_address).changed(){self.connection="Not tested".into();}
                                ui.label("GPU path: Text to Image only. Other tools use ComfyUI; no automatic retry after job submission.");
                            }
                            if self.backend!=old_backend{self.connection="Not tested".into();self.checkpoints.clear();self.upscalers.clear();}
                            if ui.button("Test connection / refresh models").clicked() {
                                let (tx,rx)=mpsc::channel();self.probe=Some(rx);
                                self.connection="Testing connection…".into();
                                let address=self.address.clone();let gpu=self.gpu_address.clone();let lan=self.lan;let backend=self.backend;
                                let repaint=ctx.clone();
                                std::thread::spawn(move||{
                                    let flag=AtomicBool::new(false);
                                    let comfy=||->Result<(String,Vec<String>,Vec<String>),String>{
                                        let ep=ComfyEndpoint::parse(&address,lan).map_err(str::to_owned)?;
                                        ep.probe_system_stats()?;
                                        let c=Client::new(&address,lan,true,&flag)?;
                                        Ok(("Connected · ComfyUI".into(),c.checkpoints(false)?,c.checkpoints(true).unwrap_or_default()))
                                    };
                                    let vulkan=||Client::gpu(&gpu,&flag)?.gpu_model();
                                    let result=match backend{
                                        Backend::Comfy=>comfy(),
                                        Backend::Vulkan=>vulkan().map(|m|(format!("Connected · sd-server · {m} (device set at server)"),vec![],vec![])),
                                        Backend::Auto=>match (vulkan(),comfy()){
                                            (Ok(m),Ok((_,c,u)))=>Ok((format!("Connected · sd-server {m} and ComfyUI"),c,u)),
                                            (Ok(m),Err(_))=>Ok((format!("Connected · sd-server {m}; ComfyUI unavailable"),vec![],vec![])),
                                            (Err(_),Ok((_,c,u)))=>Ok(("Connected · ComfyUI; sd-server unavailable".into(),c,u)),
                                            (Err(e),Err(_))=>Err(format!("Neither server reachable: {e}")),
                                        }
                                    };
                                    let _=tx.send(result);repaint.request_repaint();
                                });
                                ctx.request_repaint();
                            }
                        });
                        ui.label(&self.connection);
                        egui::ComboBox::from_id_salt("pxc-tool").selected_text(self.tool.label()).show_ui(ui,|ui|{
                            for tool in Tool::ALL {ui.selectable_value(&mut self.tool,tool,tool.label());}
                        });
                        if self.tool==Tool::Upscale {
                            ui.label("Installed upscale model (exact filename)");
                            ui.text_edit_singleline(&mut self.upscale);
                            egui::ComboBox::from_id_salt("pxc-upscalers").selected_text("Installed upscalers").show_ui(ui,|ui|{
                                for m in &self.upscalers{ui.selectable_value(&mut self.upscale,m.clone(),m);}
                            });
                            ui.horizontal(|ui|{ui.label("Expected model scale");ui.selectable_value(&mut self.factor,2,"2×");ui.selectable_value(&mut self.factor,4,"4×");});
                        } else {
                            if self.backend!=Backend::Vulkan || self.tool!=Tool::Text {
                                ui.label("ComfyUI checkpoint (exact filename / fallback)");
                                ui.text_edit_singleline(&mut self.checkpoint);
                                egui::ComboBox::from_id_salt("pxc-checkpoints").selected_text("Installed checkpoints").show_ui(ui,|ui|{
                                    for m in &self.checkpoints{ui.selectable_value(&mut self.checkpoint,m.clone(),m);}
                                });
                            } else {ui.label("Uses the checkpoint configured in sd-server.");}
                            ui.add(egui::Slider::new(&mut self.steps,1..=50).text("Sampling steps"));
                            ui.label("Prompt");ui.text_edit_multiline(&mut self.prompt);
                            ui.label("Negative prompt (optional)");ui.text_edit_singleline(&mut self.negative);
                            ui.horizontal(|ui|{ui.label("Seed");ui.add(egui::DragValue::new(&mut self.seed));});
                        }
                        if self.tool==Tool::Text {
                            ui.horizontal(|ui|{ui.label("Width");ui.add(egui::DragValue::new(&mut self.width).range(64..=2048).speed(64));ui.label("Height");ui.add(egui::DragValue::new(&mut self.height).range(64..=2048).speed(64));});
                            ui.label("Use multiples of 64. Result opens in a new document.");
                        } else if self.tool==Tool::Expand {
                            for (label,margin) in ["Left","Top","Right","Bottom"].into_iter().zip(self.margin.iter_mut()) {
                                ui.horizontal(|ui|{ui.label(label);ui.add(egui::DragValue::new(margin).range(0..=1024).speed(8));});
                            }
                            ui.label("Expansion creates a new document with the original composite and masked AI extension.");
                        } else if matches!(self.tool,Tool::Fill|Tool::Remove) {
                            ui.label("Select an area in the editor first. Generated pixels are masked to that selection.");
                        } else {ui.label("Upscale opens a new document. The original is unchanged.");}
                        ui.separator();
                        ui.label("Only RGB 8-bit images; up to 4 MP result. The server can retain prompts and uploaded images. Use only a trusted server. Model terms apply.");
                        ui.checkbox(&mut self.consent,"I consent to send this job's prompt and required image/mask to the selected server.");
                        if ui.add_enabled(self.consent,egui::Button::new("Generate")).clicked() {
                            self.start(session,ctx.clone());
                        }
                    });
                    if pending && ui.button("Cancel / discard result").clicked(){self.cancel();}
                    ui.separator();ui.label(&self.status);
                    if let Some(start)=self.started{
                        if let Ok(p)=self.progress.lock(){ui.label(p.as_str());}
                        ui.label(format!("Elapsed: {}s",start.elapsed().as_secs()));
                        ctx.request_repaint_after(Duration::from_millis(250));
                    }
                });
            });
        if !open && self.pending.is_some(){self.cancel();}
        if !open {self.consent=false;}
        self.open=open;
        ctx.data_mut(|d|{
            d.insert_persisted(egui::Id::new("pxc_cpu_address"),self.address.clone());
            d.insert_persisted(egui::Id::new("pxc_gpu_address"),self.gpu_address.clone());
            d.insert_persisted(egui::Id::new("pxc_checkpoint"),self.checkpoint.clone());
            d.insert_persisted(egui::Id::new("pxc_steps"),self.steps);
        });
        changed
    }
    fn start(&mut self,session:&Session,ctx:egui::Context) {
        if !std::mem::take(&mut self.consent) || self.pending.is_some(){return;}
        let source=if self.tool==Tool::Text {None} else {session.active().map(|s|Arc::clone(&s.doc))};
        if self.tool!=Tool::Text && source.is_none(){self.status="Open a document first.".into();return;}
        self.progress=Arc::new(Mutex::new(String::new()));self.started=Some(Instant::now());
        let job=Job {backend:self.backend,gpu_address:self.gpu_address.clone(),steps:self.steps,progress:Arc::clone(&self.progress),tool:self.tool,address:self.address.clone(),lan:self.lan,checkpoint:self.checkpoint.clone(),
            upscale:self.upscale.clone(),prompt:self.prompt.clone(),negative:self.negative.clone(),width:self.width,
            height:self.height,margin:self.margin,factor:self.factor,seed:self.seed,source};
        let cancel=Arc::new(AtomicBool::new(false));let worker=Arc::clone(&cancel);
        let(tx,rx)=mpsc::channel();self.pending=Some(rx);self.cancel=Some(cancel);
        self.origin=Some(Origin::capture(session));self.status="Validating and waiting for AI server…".into();
        std::thread::spawn(move||{let _=tx.send(run(job,&worker));ctx.request_repaint();});
    }
}

fn size(w:u32,h:u32)->Result<(),String>{
    if w==0||h==0||u64::from(w)*u64::from(h)>MAX_PIXELS {Err("Image exceeds 4 MP limit.".into())} else {Ok(())}
}
fn render(doc:&Document)->Result<Vec<u8>,String>{
    let options=photocraft_io::ExportOptions{xmp:photocraft_io::XmpEmbed::None,..Default::default()};
    let out=photocraft_io::export(doc,"ai-studio-input.png",&options).map_err(|_|"Could not render document")?;
    if out.bytes.len()>MAX_BYTES||!out.bytes.starts_with(b"\x89PNG\r\n\x1a\n"){return Err("Invalid or oversized rendered PNG.".into());}
    Ok(out.bytes)
}
fn selection(doc:&Document)->Result<(Surface,Vec<u8>),String>{
    use image::{ImageEncoder, ExtendedColorType};
    let mask=doc.selection.as_ref().ok_or("Select an area first.")?;
    if mask.format()!=PixelFormat::GRAY8{return Err("Unsupported selection format.".into());}
    let bytes=mask.to_interleaved(doc.bounds());
    if !bytes.iter().any(|v|*v>0){return Err("Selection is empty.".into());}
    let mut png=Vec::new();
    image::codecs::png::PngEncoder::new(&mut png).write_image(&bytes,doc.size.width,doc.size.height,ExtendedColorType::L8)
        .map_err(|_|"Could not encode selection mask")?;
    Ok((Surface::from_interleaved(PixelFormat::GRAY8,doc.bounds(),&bytes),png))
}
fn import_png(bytes:&[u8],w:u32,h:u32)->Result<Document,String>{
    size(w,h)?;
    if bytes.len()<33||bytes.len()>32*1024*1024||&bytes[..16]!=b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"||
        u32::from_be_bytes(bytes[16..20].try_into().unwrap())!=w||
        u32::from_be_bytes(bytes[20..24].try_into().unwrap())!=h {return Err("Unexpected result PNG dimensions.".into());}
    let imported=photocraft_io::import("ai-studio-result.png",bytes).map_err(|_|"AI PNG failed full decoding")?.document;
    if imported.size.width!=w||imported.size.height!=h||imported.mode!=ColorMode::Rgb||imported.depth!=SampleType::U8||imported.layers.len()!=1 {
        return Err("Unsupported decoded image.".into());
    }
    Ok(imported)
}
fn raster(doc:Document,name:&str)->Result<Layer,String>{
    let layer=doc.layers.into_iter().next().ok_or("No raster layer")?;
    match layer.content {LayerContent::Raster(s)=>Ok(Layer::new(name,LayerContent::Raster(s))),_=>Err("Expected raster image.".into())}
}
fn masked(mut layer:Layer,mask:Surface)->Layer{
    layer.mask=Some(LayerMask{surface:mask,..LayerMask::reveal_all()});layer
}
fn run(j:Job,cancel:&AtomicBool)->Result<ResultImage,String>{
    let note=|message:String|{if let Ok(mut p)=j.progress.lock(){*p=message;}};
    if j.tool==Tool::Text && j.backend!=Backend::Comfy {
        note("Checking local sd-server…".into());
        let gpu=Client::gpu(&j.gpu_address,cancel).and_then(|c|{c.gpu_model()?;Ok(c)});
        match gpu {
            Ok(c)=>{
                note("Using local sd-server; device configured at startup.".into());
                let bytes=c.gpu_text(&j.prompt,&j.negative,j.width,j.height,j.seed,j.steps,|m|note(m))?;
                let layer=raster(import_png(&bytes,j.width,j.height)?,j.tool.label())?;
                let mut result=Document::new("AI · Text to Image (sd-server)".to_owned(),Size{width:j.width,height:j.height},ColorMode::Rgb,SampleType::U8);
                result.layers.push(layer);return Ok(ResultImage::New(result));
            }
            Err(e) if j.backend==Backend::Vulkan=>return Err(e),
            Err(_)=>note("sd-server unavailable before submission; using ComfyUI.".into()),
        }
    } else if j.backend!=Backend::Comfy {
        if j.backend==Backend::Vulkan{return Err("Vulkan currently supports Text to Image only. Select ComfyUI or Auto for this tool.".into());}
        note("This tool uses ComfyUI.".into());
    } else {note("Using ComfyUI.".into());}
    let client=Client::new(&j.address,j.lan,true,cancel)?;
    let nonce=format!("{}-{}",SystemTime::now().duration_since(UNIX_EPOCH).map_err(|_|"Invalid clock")?.as_nanos(),j.seed);
    let (w,h)=if let Some(doc)=&j.source{
        if doc.mode!=ColorMode::Rgb||doc.depth!=SampleType::U8{return Err("RGB 8-bit documents only.".into());}
        (doc.size.width,doc.size.height)
    }else{(j.width,j.height)};
    size(w,h)?;
    let (mode,ow,oh)=match j.tool{
        Tool::Text=>{if j.prompt.trim().is_empty(){return Err("Enter a prompt.".into());}if w%64!=0||h%64!=0{return Err("Use dimensions divisible by 64.".into());}(Mode::TextToImage,w,h)},
        Tool::Fill|Tool::Remove=>{if w%8!=0||h%8!=0{return Err("Canvas dimensions must be divisible by 8.".into());}
            (if j.tool==Tool::Fill{Mode::Fill}else{Mode::Remove},w,h)},
        Tool::Expand=>{let [left,top,right,bottom]=j.margin;
            if j.margin.iter().all(|v|*v==0)||j.margin.iter().any(|v|*v%8!=0)||w%8!=0||h%8!=0{return Err("Use nonzero expansion and dimensions divisible by 8.".into());}
            let nw=w.checked_add(left).and_then(|v|v.checked_add(right)).ok_or("Width overflow")?;
            let nh=h.checked_add(top).and_then(|v|v.checked_add(bottom)).ok_or("Height overflow")?;
            (Mode::Expand{left,top,right,bottom},nw,nh)},
        Tool::Upscale=>{if !matches!(j.factor,2|4){return Err("Unsupported scale.".into());}
            // Bound even a mistakenly selected 4× model when the requested scale is 2×.
            size(w.checked_mul(4).ok_or("Width overflow")?,h.checked_mul(4).ok_or("Height overflow")?)?;
            (Mode::Upscale,w.checked_mul(j.factor).ok_or("Width overflow")?,h.checked_mul(j.factor).ok_or("Height overflow")?)},
    };
    size(ow,oh)?;
    let selected=if matches!(j.tool,Tool::Fill|Tool::Remove){Some(selection(j.source.as_ref().unwrap())?)}else{None};
    let input=if let Some(doc)=&j.source{Some(render(doc)?)}else{None};
    // Validate required node classes and chosen installed model before uploading anything.
    let request=|image:&str,mask:&str|pxc_graph::graph(&Request{mode,checkpoint:&j.checkpoint,upscale_model:&j.upscale,
        prompt:&j.prompt,negative:&j.negative,image,mask,width:w,height:h,seed:j.seed,steps:j.steps}).map_err(str::to_owned);
    client.validate_graph(&request("input.png","mask.png")?)?;
    let image=if let Some(bytes)=&input{client.upload_png(bytes,&format!("{nonce}-image"))?}else{String::new()};
    let mask=if let Some((_,png))=&selected{client.upload_png(png,&format!("{nonce}-mask"))?}else{String::new()};
    let id=client.submit(&request(&image,&mask)?,&nonce)?;
    let bytes=client.wait_png(&id,pxc_graph::OUTPUT_NODE)?;
    let layer=raster(import_png(&bytes,ow,oh)?,j.tool.label())?;
    if let Some((mask,_))=selected{return Ok(ResultImage::Layer(masked(layer,mask)));}
    let mut result=Document::new(format!("AI · {}",j.tool.label()),Size{width:ow,height:oh},ColorMode::Rgb,SampleType::U8);
    if let Mode::Expand{left,top,..}=mode {
        let mut original=raster(import_png(input.as_ref().unwrap(),w,h)?,"Original composite (copy)")?;
        if let LayerContent::Raster(surface)=&mut original.content{
            *surface=surface.translated(left as i32,top as i32,Rect::from_xywh(0,0,w,h));
        }
        let mut outside=Surface::new(PixelFormat::GRAY8);
        outside.fill_rect(result.bounds(),&[1.0]);
        outside.fill_rect(Rect::from_xywh(left as i32,top as i32,w,h),&[0.0]);
        result.layers.push(original);
        result.layers.push(masked(layer,outside));
    } else {result.layers.push(layer);}
    Ok(ResultImage::New(result))
}
