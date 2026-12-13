//! Experimental native ComfyUI API graph construction for PhotoCraft AI Studio.
//! Independent implementation of standard ComfyUI nodes; PXC (MIT OR Apache-2.0)
//! is a technical reference, not a bundled runtime. No weights are included.
//! This module is intentionally not exposed in the UI until transport, model
//! capability checks, document geometry, consent and undo tests are complete.
use serde_json::{json, Value};

pub const MAX_PIXELS: u64 = 4_000_000;
pub const OUTPUT_NODE: &str = "90";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    TextToImage,
    Fill,
    Remove,
    Expand { left: u32, top: u32, right: u32, bottom: u32 },
    Upscale,
}

pub struct Request<'a> {
    pub mode: Mode,
    pub checkpoint: &'a str,
    pub upscale_model: &'a str,
    pub prompt: &'a str,
    pub negative: &'a str,
    // Names returned by this job's own upload; never local file paths.
    pub image: &'a str,
    pub mask: &'a str,
    pub width: u32,
    pub height: u32,
    pub seed: u64,
    pub steps: u32,
}

fn size(w: u32, h: u32) -> Result<(), &'static str> {
    if w == 0 || h == 0 || u64::from(w) * u64::from(h) > MAX_PIXELS {
        return Err("Image dimensions exceed AI Studio limits");
    }
    Ok(())
}

fn name(s: &str) -> Result<(), &'static str> {
    if s.trim().is_empty() || s.len() > 512 || s.contains('\0') ||
        s.starts_with('/') || s.starts_with('\\') ||
        s.contains(':') || s.split(['/', '\\']).any(|p| p == "..") {
        return Err("Invalid ComfyUI inventory or upload name");
    }
    Ok(())
}

pub fn graph(r: &Request<'_>) -> Result<Value, &'static str> {
    size(r.width, r.height)?;
    if r.prompt.len() > 8192 || r.negative.len() > 8192 {
        return Err("Prompt exceeds AI Studio limits");
    }
    if r.mode == Mode::Upscale {
        name(r.image)?;
        name(r.upscale_model)?;
        // The actual model scale must be checked against the output pixel
        // budget before submitting the graph. Do not infer it from the name.
        return Ok(json!({
            "1":{"class_type":"LoadImage","inputs":{"image":r.image}},
            "2":{"class_type":"UpscaleModelLoader","inputs":{"model_name":r.upscale_model}},
            "3":{"class_type":"ImageUpscaleWithModel","inputs":{"upscale_model":["2",0],"image":["1",0]}},
            "90":{"class_type":"SaveImage","inputs":{"images":["3",0],"filename_prefix":"PhotoCraft_AI"}}
        }));
    }
    name(r.checkpoint)?;
    if !(1..=50).contains(&r.steps){return Err("Sampling steps must be 1–50");}
    let prompt = if r.mode == Mode::Remove && r.prompt.trim().is_empty() {
        "Reconstruct the surrounding background naturally, without the selected object"
    } else { r.prompt };
    let mut g = json!({
        "1":{"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":r.checkpoint}},
        "2":{"class_type":"CLIPTextEncode","inputs":{"text":prompt,"clip":["1",1]}},
        "3":{"class_type":"CLIPTextEncode","inputs":{"text":r.negative,"clip":["1",1]}},
        "7":{"class_type":"KSampler","inputs":{"seed":r.seed,"steps":r.steps,"cfg":5.0,
            "sampler_name":"dpmpp_2m","scheduler":"karras","denoise":1.0,
            "model":["1",0],"positive":["2",0],"negative":["3",0],"latent_image":["6",0]}},
        "8":{"class_type":"VAEDecode","inputs":{"samples":["7",0],"vae":["1",2]}},
        "90":{"class_type":"SaveImage","inputs":{"images":["8",0],"filename_prefix":"PhotoCraft_AI"}}
    });
    match r.mode {
        Mode::TextToImage => {
            if r.width % 64 != 0 || r.height % 64 != 0 {
                return Err("Text-to-image dimensions must be multiples of 64");
            }
            g["6"] = json!({"class_type":"EmptyLatentImage","inputs":{
                "width":r.width,"height":r.height,"batch_size":1}});
        }
        Mode::Fill | Mode::Remove => {
            name(r.image)?;
            name(r.mask)?;
            if r.image == r.mask { return Err("A distinct selection mask is required"); }
            g["4"] = json!({"class_type":"LoadImage","inputs":{"image":r.image}});
            // Explicit red-channel grayscale mask: white = replace, black = retain.
            g["5"] = json!({"class_type":"LoadImageMask","inputs":{"image":r.mask,"channel":"red"}});
            g["6"] = json!({"class_type":"VAEEncodeForInpaint","inputs":{
                "pixels":["4",0],"vae":["1",2],"mask":["5",0],"grow_mask_by":0}});
        }
        Mode::Expand { left, top, right, bottom } => {
            name(r.image)?;
            if left == 0 && top == 0 && right == 0 && bottom == 0 {
                return Err("Expansion requires a nonzero margin");
            }
            let w = r.width.checked_add(left).and_then(|v| v.checked_add(right))
                .ok_or("Expansion width overflow")?;
            let h = r.height.checked_add(top).and_then(|v| v.checked_add(bottom))
                .ok_or("Expansion height overflow")?;
            size(w,h)?;
            g["4"] = json!({"class_type":"LoadImage","inputs":{"image":r.image}});
            g["5"] = json!({"class_type":"ImagePadForOutpaint","inputs":{
                "image":["4",0],"left":left,"top":top,"right":right,"bottom":bottom,"feathering":32}});
            g["6"] = json!({"class_type":"VAEEncodeForInpaint","inputs":{
                "pixels":["5",0],"vae":["1",2],"mask":["5",1],"grow_mask_by":0}});
        }
        Mode::Upscale => unreachable!(),
    }
    Ok(g)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn request(mode: Mode) -> Request<'static> {
        Request { mode, checkpoint:"sdxl.safetensors", upscale_model:"upscale.pth",
            prompt:"a tree", negative:"", image:"job-input.png", mask:"job-mask.png",
            width:1024, height:1024, seed:42, steps:30 }
    }
    #[test]
    fn generation_has_no_upload_node() {
        let g = graph(&request(Mode::TextToImage)).unwrap();
        assert_eq!(g["6"]["class_type"], "EmptyLatentImage");
        assert!(g.get("4").is_none());
        assert_eq!(g[OUTPUT_NODE]["class_type"], "SaveImage");
    }
    #[test]
    fn selection_modes_require_mask_and_distinct_uploads() {
        for mode in [Mode::Fill,Mode::Remove] {
            let mut r = request(mode);
            let g = graph(&r).unwrap();
            assert_eq!(g["5"]["inputs"]["channel"], "red");
            assert_eq!(g["6"]["inputs"]["mask"], json!(["5",0]));
            r.mask = r.image;
            assert!(graph(&r).is_err());
        }
    }
    #[test]
    fn expansion_is_bounded_and_uses_generated_mask() {
        let g = graph(&request(Mode::Expand {left:64,top:0,right:64,bottom:0})).unwrap();
        assert_eq!(g["6"]["inputs"]["mask"], json!(["5",1]));
        assert!(graph(&request(Mode::Expand {left:u32::MAX,top:0,right:1,bottom:0})).is_err());
    }
    #[test]
    fn upscale_uses_selected_model_without_checkpoint() {
        let mut r = request(Mode::Upscale);
        r.checkpoint = "";
        let g = graph(&r).unwrap();
        assert_eq!(g["3"]["class_type"], "ImageUpscaleWithModel");
    }
    #[test]
    fn rejects_unsafe_names_and_dimensions() {
        let mut r = request(Mode::Fill);
        r.mask = "../other.png";
        assert!(graph(&r).is_err());
        let mut r = request(Mode::TextToImage);
        r.width = 8192;
        assert!(graph(&r).is_err());
    }
}
