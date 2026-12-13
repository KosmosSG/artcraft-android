//! Native ComfyUI transport, candidate foundation. No external runtime.
//! PXC (MIT OR Apache-2.0) is a technical reference. No copied code or weights.
use crate::ai_tools::ComfyEndpoint;
use serde_json::{json, Value};
use std::{io::{Read, Write}, net::TcpStream, sync::atomic::{AtomicBool, Ordering},
    thread, time::{Duration, Instant}};

const MAX_JSON: usize = 2 * 1024 * 1024;
const MAX_IMAGE: usize = 32 * 1024 * 1024;
const MAX_UPLOAD: usize = 24 * 1024 * 1024;
const MAX_HEADER: usize = 16 * 1024;
const MAX_PIXELS: u64 = 4_000_000;

fn active(cancel: &AtomicBool, deadline: Instant) -> Result<(), String> {
    if cancel.load(Ordering::Acquire) { Err("AI job cancelled locally".into()) }
    else if Instant::now() >= deadline { Err("ComfyUI request deadline exceeded".into()) }
    else { Ok(()) }
}

fn encode(value: &str) -> String {
    let mut result = String::new();
    for b in value.bytes() {
        if b.is_ascii_alphanumeric() || b"-._~".contains(&b) { result.push(b as char); }
        else { result.push_str(&format!("%{b:02X}")); }
    }
    result
}

fn safe_id(id: &str) -> bool {
    !id.is_empty() && id.len() <= 128 && id.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
}

fn png_size(bytes: &[u8]) -> Result<(u32,u32), String> {
    if bytes.len() < 33 || &bytes[..8] != b"\x89PNG\r\n\x1a\n" ||
        &bytes[8..16] != b"\0\0\0\rIHDR" { return Err("Expected PNG image".into()); }
    let w = u32::from_be_bytes(bytes[16..20].try_into().unwrap());
    let h = u32::from_be_bytes(bytes[20..24].try_into().unwrap());
    if w == 0 || h == 0 || u64::from(w) * u64::from(h) > MAX_PIXELS {
        return Err("PNG exceeds pixel budget".into());
    }
    Ok((w,h))
}

fn parse_http(raw: &[u8], limit: usize, expected_type: &str) -> Result<Vec<u8>, String> {
    let end = raw.windows(4).position(|v| v == b"\r\n\r\n").ok_or("Incomplete HTTP header")?;
    if end > MAX_HEADER { return Err("HTTP header exceeds limit".into()); }
    let hdr = std::str::from_utf8(&raw[..end]).map_err(|_| "Invalid HTTP header")?;
    let mut lines = hdr.split("\r\n");
    let status = lines.next().ok_or("Missing HTTP status")?;
    let mut words = status.split_ascii_whitespace();
    if !matches!(words.next(), Some("HTTP/1.1" | "HTTP/1.0")) ||
        !matches!(words.next(), Some("200" | "201" | "202")) {
        return Err("AI server rejected the request; no redirect or automatic retry".into());
    }
    let (mut len, mut chunked, mut mime) = (None, false, false);
    for line in lines {
        let (key, val) = line.split_once(':').ok_or("Malformed HTTP header")?;
        let val = val.trim();
        if key.eq_ignore_ascii_case("Content-Length") {
            if len.is_some() { return Err("Duplicate length".into()); }
            len = Some(val.parse::<usize>().map_err(|_| "Invalid length")?);
        } else if key.eq_ignore_ascii_case("Transfer-Encoding") {
            if chunked || !val.eq_ignore_ascii_case("chunked") { return Err("Unsupported transfer encoding".into()); }
            chunked = true;
        } else if key.eq_ignore_ascii_case("Content-Encoding") && !val.eq_ignore_ascii_case("identity") {
            return Err("Unsupported content encoding".into());
        } else if key.eq_ignore_ascii_case("Content-Type") {
            mime = val.split(';').next().unwrap_or("").trim().eq_ignore_ascii_case(expected_type);
        }
    }
    if !mime || (chunked && len.is_some()) { return Err("Unexpected MIME type or conflicting framing".into()); }
    let body = &raw[end+4..];
    if chunked {
        let mut pos = 0usize;
        let mut out = Vec::new();
        loop {
            let offset = body.get(pos..).ok_or("Invalid chunk offset")?.windows(2)
                .position(|v| v == b"\r\n").ok_or("Truncated chunk header")?;
            if offset > 128 { return Err("Oversized chunk header".into()); }
            let size_line = std::str::from_utf8(&body[pos..pos+offset]).map_err(|_| "Invalid chunk header")?;
            let n = usize::from_str_radix(size_line.split(';').next().unwrap_or(""),16)
                .map_err(|_| "Invalid chunk length")?;
            pos += offset + 2;
            if n == 0 {
                let tail = &body[pos..];
                if tail == b"\r\n" || tail.ends_with(b"\r\n\r\n") { return Ok(out); }
                return Err("Incomplete final chunk".into());
            }
            if n > limit.saturating_sub(out.len()) { return Err("Response exceeds size budget".into()); }
            let next = pos.checked_add(n).ok_or("Chunk overflow")?;
            if body.get(next..next.saturating_add(2)) != Some(&b"\r\n"[..]) { return Err("Truncated chunk".into()); }
            out.extend_from_slice(&body[pos..next]);
            pos = next + 2;
        }
    }
    if body.len() > limit || len.is_some_and(|n| n != body.len()) {
        return Err("Incomplete or oversized response".into());
    }
    Ok(body.to_vec())
}

pub struct Client<'a> {
    endpoint: ComfyEndpoint,
    cancel: &'a AtomicBool,
    deadline: Instant,
}

impl<'a> Client<'a> {
    // Explicit consent is per generation job, not inherited from connectivity diagnostics.
    pub fn new(address: &str, private_lan: bool, consent: bool, cancel: &'a AtomicBool) -> Result<Self,String> {
        if !consent { return Err("Explicit consent required for prompt and image transfer".into()); }
        let endpoint = ComfyEndpoint::parse(address, private_lan).map_err(str::to_owned)?;
        Ok(Self { endpoint, cancel, deadline: Instant::now() + Duration::from_secs(600) })
    }

    fn request(&self, method: &str, path: &str, data: &[u8], content_type: &str,
               response_type: &str, limit: usize) -> Result<Vec<u8>,String> {
        let deadline = self.deadline.min(Instant::now() + Duration::from_secs(45));
        active(self.cancel, deadline)?;
        if !path.starts_with('/') || path.bytes().any(|b| b <= 32 || b == 127) {
            return Err("Invalid HTTP path".into());
        }
        let addr = self.endpoint.socket_addr().ok_or("Invalid address")?;
        let mut sock = TcpStream::connect_timeout(&addr,Duration::from_secs(4)).map_err(|_| "Could not reach ComfyUI")?;
        sock.set_read_timeout(Some(Duration::from_secs(2))).map_err(|_| "Read timeout setup failed")?;
        sock.set_write_timeout(Some(Duration::from_secs(2))).map_err(|_| "Write timeout setup failed")?;
        let head = format!("{method} {path} HTTP/1.1\r\nHost: {addr}\r\nConnection: close\r\nAccept-Encoding: identity\r\nAccept: {response_type}\r\nContent-Type: {content_type}\r\nContent-Length: {}\r\n\r\n",data.len());
        for part in [head.as_bytes(), data] {
            let mut rest = part;
            while !rest.is_empty() {
                active(self.cancel,deadline)?;
                match sock.write(rest) {
                    Ok(0) => return Err("ComfyUI disconnected during request".into()),
                    Ok(n) => rest = &rest[n..],
                    Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
                    Err(_) => return Err("ComfyUI write failed; submission state may be unknown".into()),
                }
            }
        }
        let mut result = Vec::new();
        let mut buffer = [0u8;8192];
        let wire_limit = limit + MAX_HEADER + 1024 * 1024;
        loop {
            active(self.cancel,deadline)?;
            match sock.read(&mut buffer) {
                Ok(0) => break,
                Ok(n) => {
                    if result.len().saturating_add(n) > wire_limit { return Err("ComfyUI response too large".into()); }
                    result.extend_from_slice(&buffer[..n]);
                }
                Err(e) if matches!(e.kind(),std::io::ErrorKind::Interrupted | std::io::ErrorKind::TimedOut | std::io::ErrorKind::WouldBlock) => continue,
                Err(_) => return Err("ComfyUI read failed; submission state may be unknown".into()),
            }
        }
        parse_http(&result,limit,response_type)
    }

    pub(crate) fn get_json(&self, path: &str) -> Result<Value,String> {
        let bytes = self.request("GET",path,&[],"application/json","application/json",MAX_JSON)?;
        serde_json::from_slice(&bytes).map_err(|_| "Invalid ComfyUI JSON".into())
    }

    fn post_json(&self,path: &str,value: &Value) -> Result<Value,String> {
        let bytes = serde_json::to_vec(value).map_err(|_| "Invalid JSON request")?;
        if bytes.len() > MAX_JSON { return Err("JSON request too large".into()); }
        let raw = self.request("POST",path,&bytes,"application/json","application/json",MAX_JSON)?;
        serde_json::from_slice(&raw).map_err(|_| "Invalid ComfyUI JSON".into())
    }


    // sd-server's native async API, bound to loopback only. The server startup
    // configuration controls the actual device and model, not a client claim.
    pub fn gpu(address: &str, cancel: &'a AtomicBool) -> Result<Self,String> {
        let endpoint=ComfyEndpoint::parse(address,false).map_err(str::to_owned)?;
        if !endpoint.is_loopback(){return Err("Vulkan server must use localhost.".into());}
        Ok(Self{endpoint,cancel,deadline:Instant::now()+Duration::from_secs(1800)})
    }

    pub fn gpu_model(&self) -> Result<String,String> {
        let r=self.get_json("/sdcpp/v1/capabilities")?;
        if !r["supported_modes"].as_array().is_some_and(|a|a.iter().any(|x|x.as_str()==Some("img_gen"))) {
            return Err("sd-server does not advertise image generation.".into());
        }
        let name=r["model"]["name"].as_str().filter(|s|!s.is_empty())
            .or_else(||r["model"]["stem"].as_str().filter(|s|!s.is_empty()))
            .ok_or("Start sd-server with a compatible checkpoint.")?;
        Ok(name.chars().take(160).collect())
    }

    pub fn checkpoints(&self, upscale: bool)->Result<Vec<String>,String>{
        let (node,field)=if upscale{("UpscaleModelLoader","model_name")}else{("CheckpointLoaderSimple","ckpt_name")};
        let r=self.inventory(node)?;
        let a=r[node]["input"]["required"][field][0].as_array().ok_or("Model inventory unavailable")?;
        Ok(a.iter().filter_map(|v|v.as_str()).filter(|s|!s.is_empty()&&s.len()<=512).take(1024).map(str::to_owned).collect())
    }

    pub fn gpu_text(&self,prompt:&str,negative:&str,w:u32,h:u32,seed:u64,steps:u32,progress:impl Fn(String))->Result<Vec<u8>,String>{
        if prompt.trim().is_empty()||prompt.len()>8192||negative.len()>8192||w%64!=0||h%64!=0||w==0||h==0||u64::from(w)*u64::from(h)>MAX_PIXELS||!(1..=50).contains(&steps)||seed>i64::MAX as u64 {
            return Err("Invalid GPU text generation parameters.".into());
        }
        let body=json!({"prompt":prompt,"negative_prompt":negative,"width":w,"height":h,"seed":seed,"batch_count":1,
            "sample_params":{"scheduler":"discrete","sample_method":"euler_a","sample_steps":steps,"guidance":{"txt_cfg":5.0}},
            "preview":"none","output_format":"png","embed_image_metadata":false});
        let submitted=self.post_json("/sdcpp/v1/img_gen",&body)?;
        let id=submitted["id"].as_str().filter(|id|safe_id(id)).ok_or("Missing safe sd-server job ID")?;
        let path=format!("/sdcpp/v1/jobs/{id}");
        loop {
            if self.cancel.load(Ordering::Acquire) {
                // Cancel our exact job only; a fresh short-lived client permits
                // cancellation after the local cancellation flag was set.
                let flag=AtomicBool::new(false);
                let short=Client{endpoint: self.endpoint.clone(),cancel:&flag,deadline:Instant::now()+Duration::from_secs(5)};
                let _=short.post_json(&format!("{path}/cancel"),&json!({}));
                return Err("GPU job cancelled locally.".into());
            }
            active(self.cancel,self.deadline)?;
            let bytes=match self.request("GET",&path,&[],"application/json","application/json",48*1024*1024){
                Ok(b)=>b,
                Err(_) if self.cancel.load(Ordering::Acquire)=>continue,
                Err(e)=>return Err(e),
            };
            let r:Value=serde_json::from_slice(&bytes).map_err(|_|"Invalid sd-server job JSON")?;
            if r["id"].as_str()!=Some(id){return Err("Unexpected GPU job identity.".into());}
            match r["status"].as_str(){
                Some("completed")=>{
                    if r["result"]["output_format"].as_str()!=Some("png"){return Err("Expected PNG GPU result.".into());}
                    let a=r["result"]["images"].as_array().ok_or("No GPU output image")?;
                    if a.len()!=1{return Err("Expected one GPU output.".into());}
                    let data=decode_b64(a[0]["b64_json"].as_str().ok_or("Missing image bytes")?)?;
                    if png_size(&data)?!=(w,h){return Err("Unexpected GPU result size.".into());}
                    return Ok(data)
                }
                Some("failed")=>return Err(format!("sd-server generation failed: {}",r["error"]["message"].as_str().unwrap_or("Unknown failure").chars().take(240).collect::<String>())),
                Some("cancelled")=>return Err("GPU job cancelled on server.".into()),
                Some("queued"|"generating")=>{
                    let stage=r["progress"]["stage"].as_str().unwrap_or("queued").chars().take(40).collect::<String>();
                    let counts=match (r["progress"]["completed"].as_u64(),r["progress"]["total"].as_u64()){
                        (Some(a),Some(b)) if b>0&&a<=b=>format!(" · {a}/{b}"),_=>String::new()};
                    progress(format!("sd-server · {stage}{counts}"));
                },
                _=>return Err("Unknown sd-server job state.".into())
            }
            thread::sleep(Duration::from_millis(600));
        }
    }

    pub fn inventory(&self, node: &str) -> Result<Value,String> {
        if !safe_id(node) { return Err("Invalid node class".into()); }
        self.get_json(&format!("/object_info/{}",encode(node)))
    }

    pub fn validate_graph(&self, graph: &Value) -> Result<(),String> {
        let nodes = graph.as_object().ok_or("Invalid graph")?;
        if nodes.is_empty() || nodes.len() > 32 { return Err("Graph exceeds node budget".into()); }
        let mut checked: std::collections::HashMap<&str, Value> = std::collections::HashMap::new();
        for node in nodes.values() {
            let class = node["class_type"].as_str().ok_or("Node missing class")?;
            if !checked.contains_key(class) {
                let info = self.inventory(class)?;
                if !info[class].is_object() { return Err(format!("Missing ComfyUI node: {class}")); }
                checked.insert(class, info);
            }
            let field = match class { "CheckpointLoaderSimple" => Some("ckpt_name"), "UpscaleModelLoader" => Some("model_name"), _ => None };
            if let Some(field) = field {
                let chosen = node["inputs"][field].as_str().ok_or("Model is not selected")?;
                let choices = checked[class][class]["input"]["required"][field][0].as_array()
                    .ok_or("Server did not provide model inventory")?;
                if !choices.iter().any(|v| v.as_str() == Some(chosen)) {
                    return Err("Selected model is not installed on server".into());
                }
            }
        }
        Ok(())
    }

    pub fn upload_png(&self, png: &[u8], nonce: &str) -> Result<String,String> {
        if png.len() > MAX_UPLOAD || !safe_id(nonce) { return Err("Invalid upload".into()); }
        png_size(png)?;
        let boundary = format!("PhotoCraftAI-{nonce}-boundary");
        if png.windows(boundary.len()).any(|w| w == boundary.as_bytes()) { return Err("Multipart boundary collision".into()); }
        let filename = format!("PhotoCraft-{nonce}.png");
        let mut data = format!("--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{filename}\"\r\nContent-Type: image/png\r\n\r\n").into_bytes();
        data.extend_from_slice(png);
        data.extend_from_slice(format!("\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\nfalse\r\n--{boundary}--\r\n").as_bytes());
        let raw = self.request("POST","/upload/image",&data,&format!("multipart/form-data; boundary={boundary}"),"application/json",MAX_JSON)?;
        let result: Value = serde_json::from_slice(&raw).map_err(|_| "Invalid upload response")?;
        let name = result["name"].as_str().ok_or("Missing upload name")?;
        if result["type"].as_str() != Some("input") ||
            result["subfolder"].as_str() != Some("") ||
            !name.ends_with(".png") || !safe_id(name.trim_end_matches(".png")) ||
            !name.starts_with(&format!("PhotoCraft-{nonce}")) {
            return Err("Unexpected upload identity".into());
        }
        Ok(name.into())
    }

    pub fn submit(&self, graph: &Value, client_id: &str) -> Result<String,String> {
        if !safe_id(client_id) { return Err("Invalid client ID".into()); }
        self.validate_graph(graph)?;
        let r = self.post_json("/prompt",&json!({"prompt":graph,"client_id":client_id}))?;
        let id = r["prompt_id"].as_str().ok_or("Missing prompt ID")?;
        if !safe_id(id) { return Err("Invalid prompt ID".into()); }
        Ok(id.into())
    }

    // Poll only our own ID; never call /interrupt, which could affect another user.
    // Local cancellation discards the response; the server may continue processing.
    pub fn wait_png(&self, id: &str, output_node: &str) -> Result<Vec<u8>,String> {
        if !safe_id(id) || !safe_id(output_node) { return Err("Invalid job identity".into()); }
        loop {
            active(self.cancel,self.deadline)?;
            let history = self.get_json(&format!("/history/{}",encode(id)))?;
            if let Some(entry) = history.get(id) {
                if entry["status"]["status_str"].as_str() == Some("error") {
                    return Err("ComfyUI execution failed".into());
                }
                if entry["status"]["completed"].as_bool() == Some(true) {
                    let images = entry["outputs"][output_node]["images"].as_array().ok_or("No generated image")?;
                    if images.len() != 1 { return Err("Expected exactly one generated image".into()); }
                    let image = &images[0];
                    let name = image["filename"].as_str().ok_or("Missing output filename")?;
                    let folder = image["subfolder"].as_str().ok_or("Missing output folder")?;
                    if !name.ends_with(".png") || name.len() > 512 || name.contains(['/', '\\', '\0']) ||
                        folder.len() > 512 || folder.split(['/', '\\']).any(|p| p == "..") ||
                        folder.starts_with(['/', '\\']) || image["type"].as_str() != Some("output") {
                        return Err("Unexpected output identity".into());
                    }
                    let path = format!("/view?filename={}&subfolder={}&type=output",encode(name),encode(folder));
                    let bytes = self.request("GET",&path,&[],"application/json","image/png",MAX_IMAGE)?;
                    png_size(&bytes)?; // Full decoder still mandatory before use.
                    return Ok(bytes);
                }
            }
            thread::sleep(Duration::from_millis(500));
        }
    }
}


fn decode_b64(s:&str)->Result<Vec<u8>,String>{
    if s.is_empty()||s.len()%4!=0||s.len()>((MAX_IMAGE+2)/3)*4{return Err("Invalid or oversized base64 PNG.".into());}
    fn digit(c:u8)->Option<u8>{match c{b'A'..=b'Z'=>Some(c-b'A'),b'a'..=b'z'=>Some(c-b'a'+26),b'0'..=b'9'=>Some(c-b'0'+52),b'+'=>Some(62),b'/'=>Some(63),_=>None}}
    let mut out=Vec::with_capacity(s.len()/4*3);
    let chunks=s.as_bytes().chunks_exact(4);
    let n=chunks.len();
    for (i,c) in chunks.enumerate(){
        let a=digit(c[0]).ok_or("Invalid base64 digit")?;
        let b=digit(c[1]).ok_or("Invalid base64 digit")?;
        out.push((a<<2)|(b>>4));
        if c[2]==b'='{
            if i+1!=n||c[3]!=b'='||b&15!=0{return Err("Invalid base64 padding.".into());}
            continue;
        }
        let d=digit(c[2]).ok_or("Invalid base64 digit")?;
        out.push((b<<4)|(d>>2));
        if c[3]==b'='{
            if i+1!=n||d&3!=0{return Err("Invalid base64 padding.".into());}
            continue;
        }
        out.push((d<<6)|digit(c[3]).ok_or("Invalid base64 digit")?);
    }
    if out.len()>MAX_IMAGE{return Err("GPU image exceeds byte budget.".into());}
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn gpu_base64_and_async_response(){
        assert_eq!(decode_b64("aGVsbG8=").unwrap(),b"hello");
        assert!(decode_b64("aG=Z").is_err());
        assert!(decode_b64("aGV=").is_err());
        assert_eq!(parse_http(b"HTTP/1.1 202 Accepted\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}",16,"application/json").unwrap(),b"{}");
        let flag=AtomicBool::new(false);
        assert!(Client::gpu("http://192.168.1.20:7860",&flag).is_err());
        assert!(Client::gpu("http://127.0.0.1:7860",&flag).is_ok());
    }
    #[test] fn explicit_consent_and_private_host() {
        let c = AtomicBool::new(false);
        assert!(Client::new("http://127.0.0.1:8188",false,false,&c).is_err());
        assert!(Client::new("http://8.8.8.8:8188",true,true,&c).is_err());
        assert!(Client::new("http://192.168.0.10:8188",false,true,&c).is_err());
        assert!(Client::new("http://192.168.0.10:8188",true,true,&c).is_ok());
    }
    #[test] fn bounded_framing() {
        let fixed = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}";
        assert_eq!(parse_http(fixed,2,"application/json").unwrap(),b"{}");
        assert!(parse_http(fixed,1,"application/json").is_err());
        assert!(parse_http(&fixed[..fixed.len()-1],2,"application/json").is_err());
        let chunked = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n2\r\n{}\r\n0\r\n\r\n";
        assert_eq!(parse_http(chunked,2,"application/json").unwrap(),b"{}");
        assert!(parse_http(chunked,1,"application/json").is_err());
        assert!(parse_http(b"HTTP/1.1 302 Found\r\nContent-Type: application/json\r\n\r\n{}",2,"application/json").is_err());
    }
    #[test] fn encoding_and_cancellation() {
        assert_eq!(encode("a b&c?"),"a%20b%26c%3F");
        assert!(!safe_id("../other"));
        assert!(active(&AtomicBool::new(true),Instant::now()+Duration::from_secs(1)).is_err());
    }
    #[test] fn rejects_oversize_png_before_decoding() {
        let mut p = vec![0;33];
        p[..16].copy_from_slice(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR");
        p[16..20].copy_from_slice(&8192u32.to_be_bytes());
        p[20..24].copy_from_slice(&8192u32.to_be_bytes());
        assert!(png_size(&p).is_err());
    }

    #[test] fn mock_comfyui_generation_roundtrip() {
        use std::net::TcpListener;
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let address = format!("http://{}", listener.local_addr().unwrap());
        let server = thread::spawn(move || {
            let mut png = vec![0;33];
            png[..16].copy_from_slice(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR");
            png[16..20].copy_from_slice(&64u32.to_be_bytes());
            png[20..24].copy_from_slice(&64u32.to_be_bytes());
            // Transport only: intentionally no actual PNG pixel payload.
            for i in 0..4 {
                let (mut s,_) = listener.accept().unwrap();
                s.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
                let mut bytes = Vec::new();
                let mut one = [0u8;1];
                while !bytes.ends_with(b"\r\n\r\n") {
                    s.read_exact(&mut one).unwrap();
                    bytes.push(one[0]);
                    assert!(bytes.len() < 16384);
                }
                let header = String::from_utf8(bytes).unwrap();
                let size = header.lines().find_map(|l| l.strip_prefix("Content-Length: "))
                    .unwrap().parse::<usize>().unwrap();
                let mut body = vec![0;size];
                s.read_exact(&mut body).unwrap();
                let (mime, answer) = match i {
                    0 => {
                        assert!(header.starts_with("GET /object_info/SaveImage "));
                        ("application/json", br#"{"SaveImage":{}}"#.to_vec())
                    }
                    1 => {
                        assert!(header.starts_with("POST /prompt "));
                        let v: Value = serde_json::from_slice(&body).unwrap();
                        assert_eq!(v["client_id"], "test-client");
                        ("application/json", br#"{"prompt_id":"test-job"}"#.to_vec())
                    }
                    2 => {
                        assert!(header.starts_with("GET /history/test-job "));
                        ("application/json", br#"{"test-job":{"status":{"completed":true,"status_str":"success"},"outputs":{"90":{"images":[{"filename":"test image.png","subfolder":"","type":"output"}]}}}}"#.to_vec())
                    }
                    _ => {
                        assert!(header.starts_with("GET /view?filename=test%20image.png&subfolder=&type=output "));
                        ("image/png",png.clone())
                    }
                };
                write!(s,"HTTP/1.1 200 OK\r\nContent-Type: {mime}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",answer.len()).unwrap();
                s.write_all(&answer).unwrap();
            }
        });
        let cancel = AtomicBool::new(false);
        let client = Client::new(&address,false,true,&cancel).unwrap();
        let id = client.submit(&json!({"90":{"class_type":"SaveImage","inputs":{}}}),"test-client").unwrap();
        assert_eq!(id,"test-job");
        assert_eq!(png_size(&client.wait_png(&id,"90").unwrap()).unwrap(),(64,64));
        server.join().unwrap();
    }
}
