use serde::{Deserialize,Serialize};
use serde_json::{Value,json};
use std::{io::Read,time::Duration};

pub const PROVIDERS:[&str;4]=["Local","Gemini API","OpenAI","Claude"];
pub const MODELS:[&str;4]=["","gemini-3.8-flash","gpt-5-mini","claude-haiku-4-5"];
#[derive(Serialize,Deserialize,Clone,Debug)]
#[serde(deny_unknown_fields)]
pub struct Poster {
    pub background:String,
    pub lines:Vec<Line>,
}
#[derive(Serialize,Deserialize,Clone,Debug)]
#[serde(deny_unknown_fields)]
pub struct Line {
    pub text:String, pub x:u32, pub y:u32, pub size:u32, pub color:String,
}
fn hex(s:&str)->bool {
    s.len()==7 && s.starts_with('#') && s[1..].bytes().all(|b|b.is_ascii_hexdigit())
}
// Only the native picker/Android share bridge constructs these, never chat JSON.
#[derive(Clone)]
pub struct Artwork {pub w:u32,pub h:u32,path:String}
impl Artwork {
    pub fn parse(raw:&str)->Option<Self>{
        let mut fields=raw.strip_prefix("ART:")?.splitn(3,':');
        let w:u32=fields.next()?.parse().ok()?;
        let h:u32=fields.next()?.parse().ok()?;
        let path=fields.next()?;
        if w==0 || h==0 || u64::from(w)*u64::from(h)>48_000_000 ||
            !std::path::Path::new(path).is_absolute() || path.contains("/../") {return None}
        Some(Self{w,h,path:path.into()})
    }
    pub fn params(&self,poster:Option<(u32,u32,bool)>)->Value {
        let mut args=json!({"path":self.path,"smartObject":true,"fit":true,"frame":false});
        if let Some((w,h,cover))=poster {
            let x=f64::from(w)/f64::from(self.w);
            let y=f64::from(h)/f64::from(self.h);
            args["scale"]=json!(100.0*if cover{x.max(y)}else{x.min(y)});
            args["center"]=json!([w/2,h/2]);
        }
        args
    }
}
impl Poster {
    pub fn local(brief:&str)->Self {
        let rows:Vec<_>=brief.lines().map(str::trim).filter(|s|!s.is_empty()).collect();
        let count=rows.len().max(1) as u32;
        Self{background:"#102833".into(),lines:rows.iter().enumerate().map(|(i,s)|{
            let cap=if i==0 {112} else {54};
            Line{text:s.to_string(),x:72,y:220+i as u32*(930/count),
                size:cap.min(920/(s.chars().count().max(1) as u32)),
                color:if i==0 {"#F3CD89"}else{"#F7F6EF"}.into()}
        }).collect()}
    }
    pub fn check(&self,w:u32,h:u32)->Result<(),String>{
        if !matches!((w,h),(1080,1350)|(1080,1080)|(1080,1920)) || !hex(&self.background) || !(1..=8).contains(&self.lines.len()){
            return Err("Choose a valid format, hex background and 1–8 lines.".into())
        }
        for l in &self.lines {
            if l.text.trim().is_empty() || l.text.chars().count()>80 || l.text.chars().any(char::is_control)
                || !hex(&l.color) || !(10..=200).contains(&l.size) || l.x>=w-16 || l.y<l.size || l.y>h-12 {
                return Err("Invalid text, colour, size or position. Shorten the lines or retry.".into())
            }
        }
        Ok(())
    }
    pub fn compose(&self,w:u32,h:u32,art:Option<&Artwork>,cover:bool,mut run:impl FnMut(&str,Value)->Result<(),String>)->Result<(),String>{
        self.check(w,h)?;
        if let Some(a)=art {
            if !std::path::Path::new(&a.path).is_file(){return Err("Choose the image again before creating.".into())}
        }
        run("file.new",json!({"width":w,"height":h,"background":"white","resolution":72}))?;
        let mut add=|id:&str,p:Value|run(id,p).map_err(|e|format!("Partial new document. {id} failed: {e}"));
        add("layer.newFillLayer.solidColor",json!({"color":self.background}))?;
        if let Some(a)=art {add("file.placeEmbedded",a.params(Some((w,h,cover))))?;}
        for (i,l) in self.lines.iter().enumerate(){
            add("type.create",json!({"name":format!("Poster {}",i+1),"text":l.text,"x":l.x,"y":l.y,
                "size":l.size,"color":l.color,"align":"left"}))?;
        }
        Ok(())
    }
}
pub fn chat_prompt(brief:&str,h:u32)->Result<String,String>{
    if brief.trim().is_empty() || brief.len()>4096 {return Err("Enter your design brief first (up to 4096 bytes).".into())}
    Ok(format!(r##"Create a typographic poster for PhotoCraft. Return exactly one JSON object, no explanation. Schema example: {{"background":"#102833","lines":[{{"text":"Headline","x":72,"y":200,"size":88,"color":"#F3CD89"}}]}}. Canvas 1080 x {h} px at 72 dpi. Use 1 to 8 editable short single-line text layers (max 80 characters each), exactly the keys shown. Use six-digit #RRGGBB colours. Integer x,y are left baseline positions in pixels. Integer size is 10 to 200. Keep generous margins, fit all copy and avoid overlap. Use strong typographic hierarchy. Do not invent claims. No images, URLs, actions or extra fields. Brief:
{brief}"##))
}
pub fn import_reply(raw:&str,h:u32)->Result<Poster,String>{
    if raw.len()>16384 {return Err("Reply too long. Copy only the JSON.".into())}
    let raw=raw.trim();
    let raw=if let Some(rest)=raw.strip_prefix("\x60\x60\x60") {
        let body=rest.strip_suffix("\x60\x60\x60").ok_or("Copy the complete JSON block.")?.trim();
        body.strip_prefix("json").or_else(||body.strip_prefix("JSON")).unwrap_or(body)
    }else{raw};
    let plan:Poster=serde_json::from_str(raw.trim()).map_err(|_|"Copy just the JSON object from Gemini, including both braces.")?;
    plan.check(1080,h)?;
    Ok(plan)
}
fn decode(provider:usize,v:&Value)->Result<Poster,String>{
    let raw=match provider {
        1=>v.pointer("/candidates/0/content/parts/0/text"),
        2=>v["output"].as_array().and_then(|a|a.iter().find(|x|x["type"]=="message")).and_then(|x|x.pointer("/content/0/text")),
        3=>v.pointer("/content/0/text"),
        _=>None
    }.and_then(Value::as_str).ok_or("No poster returned. Try another brief.")?.trim();
    let raw=raw.strip_prefix("\x60\x60\x60json").or_else(||raw.strip_prefix("\x60\x60\x60")).unwrap_or(raw);
    serde_json::from_str(raw.trim_end_matches("\x60\x60\x60").trim()).map_err(|_|"Invalid poster JSON. Retry or change model.".into())
}
pub fn request(provider:usize,model:String,key:String,brief:String,w:u32,h:u32)->Result<Poster,String>{
    if key.is_empty() || key.len()>512 || !key.bytes().all(|b|b.is_ascii_graphic()) ||
        model.is_empty() || model.len()>96 || !model.bytes().all(|b|b.is_ascii_alphanumeric() || b"-_.".contains(&b)){
        return Err("Check API key and model ID.".into())
    }
    let prompt=format!("Design a typographic poster, {w}x{h} pixels at 72 dpi. Return ONLY JSON like {{\"background\":\"#102833\",\"lines\":[{{\"text\":\"Hello\",\"x\":70,\"y\":200,\"size\":100,\"color\":\"#FFCC88\"}}]}}. Use 1-8 separate short single-line editable layers. Left-aligned integer baseline x/y, integer size 10-200, #RRGGBB colors. Keep margins, fit all lines, avoid overlap. Preserve supplied names and facts. No invented offers. Brief: {brief}");
    let client=ureq::AgentBuilder::new().timeout(Duration::from_secs(60)).redirects(0).build();
    let (req,body)=match provider {
        1=>(client.post(&format!("https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent")).set("x-goog-api-key",&key),
            json!({"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"responseMimeType":"application/json"}})),
        2=>(client.post("https://api.openai.com/v1/responses").set("Authorization",&format!("Bearer {key}")),
            json!({"model":model,"input":prompt,"store":false,"text":{"format":{"type":"json_object"}}})),
        3=>(client.post("https://api.anthropic.com/v1/messages").set("x-api-key",&key).set("anthropic-version","2023-06-01"),
            json!({"model":model,"max_tokens":1400,"messages":[{"role":"user","content":prompt}]})),
        _=>return Err("Invalid provider".into())
    };
    let res=req.set("Content-Type","application/json").send_string(&body.to_string()).map_err(|e|match e{
        ureq::Error::Status(503,_)=>"Provider temporarily busy (503). Retry in a moment.".into(),
        ureq::Error::Status(code,_)=>format!("Provider HTTP {code}. Check key, model and quota."),
        _=>"Connection failed. Check network and retry.".to_owned()
    })?;
    let v:Value=serde_json::from_reader(res.into_reader().take(256*1024)).map_err(|_|"Invalid provider response.")?;
    let plan=decode(provider,&v)?;
    plan.check(w,h)?;
    Ok(plan)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn editable_and_bounded(){
        let mut p=Poster::local("Lakeview\nDiscover more");
        let mut ids=vec![];
        p.compose(1080,1350,None,false,|id,_|{ids.push(id.to_string());Ok(())}).unwrap();
        assert_eq!(ids,["file.new","layer.newFillLayer.solidColor","type.create","type.create"]);
        p.lines[1].y=99999;
        assert!(p.compose(1080,1350,None,false,|_,_|panic!()).is_err());
        assert!(Poster::local("").check(1080,1350).is_err());
        assert!(Poster::local("Test").compose(1080,1350,None,false,|id,_|{assert_eq!(id,"file.new");Err("stop".into())}).is_err());
    }
    #[test] fn image_placement(){
        let a=Artwork::parse("ART:2160:1350:/tmp/image.png").unwrap();
        let p=a.params(Some((1080,1350,true)));
        assert_eq!(p["scale"],100.0);
        assert_eq!(p["smartObject"],true);
        assert_eq!(p["center"],json!([540,675]));
        assert_eq!(a.params(Some((1080,1350,false)))["scale"],50.0);
        assert!(Artwork::parse("ART:0:1350:/tmp/im").is_none());
        assert!(Artwork::parse("ART:10000:10000:/tmp/im").is_none());
        assert!(Artwork::parse("ART:1024:1024:https://example.org").is_none());
        let image=Artwork::parse(&format!("ART:1080:1350:{}/Cargo.toml",env!("CARGO_MANIFEST_DIR"))).unwrap();
        let mut ids=Vec::new();
        Poster::local("Gold").compose(1080,1350,Some(&image),true,|id,_|{ids.push(id.to_string());Ok(())}).unwrap();
        assert_eq!(ids,["file.new","layer.newFillLayer.solidColor","file.placeEmbedded","type.create"]);
    }
    #[test] fn chat_roundtrip(){
        let prompt=chat_prompt("Serge",1350).unwrap();
        assert!(prompt.contains("1080 x 1350") && prompt.ends_with("Serge"));
        let sample=prompt.split("Schema example: ").nth(1).unwrap().split(". Canvas").next().unwrap();
        let block=format!("\x60\x60\x60json\n{sample}\n\x60\x60\x60");
        assert_eq!(import_reply(&block,1350).unwrap().lines[0].text,"Headline");
        assert!(import_reply(sample,1080).is_ok());
        for bad in [sample.replace("200","2300"),sample.replace("Headline","A\\nB"),sample.replace("88","201"),sample.replace("background", "command"),format!("prefix {sample}"),"a".repeat(16385)]{
            assert!(import_reply(&bad,1350).is_err());
        }
    }
    #[test] fn providers(){
        let raw=serde_json::to_string(&Poster::local("Hello")).unwrap();
        for (i,v) in [json!({"candidates":[{"content":{"parts":[{"text":raw}]}}]}),
          json!({"output":[{"type":"reasoning"},{"type":"message","content":[{"text":raw}]}]}),
          json!({"content":[{"text":raw}]})].iter().enumerate(){
            decode(i+1,v).unwrap().check(1080,1350).unwrap();
        }
        assert!(decode(3,&json!({"content":[{"text":"{\"command\":\"file.close\"}"}]})).is_err());
    }
}

pub fn image_prompt(brief:&str,h:u32)->String {
    let ratio=match h {1080=>"1:1",1920=>"9:16",_=>"4:5"};
    format!("Generate a {ratio} poster background image only. No lettering, logos, numbers, labels or watermarks. Keep the left side dark, calm and uncluttered for light text, place the focal point to the right. Visual brief: {brief}")
}
pub fn image_bytes(v:&Value)->Result<(&'static str,Vec<u8>),String>{
    use pc64::Engine;
    let part=v.pointer("/candidates/0/content/parts").and_then(Value::as_array)
        .and_then(|a|a.iter().filter(|p|p["thought"]!=true).find_map(|p|p.get("inlineData")))
        .ok_or("No image returned.")?;
    let ext=match part["mimeType"].as_str(){
        Some("image/png")=>"png",Some("image/jpeg")=>"jpg",Some("image/webp")=>"webp",
        _=>return Err("Unsupported image format.".into())
    };
    let data=part["data"].as_str().ok_or("Missing image data.")?;
    if data.is_empty() || data.len()>32*1024*1024 {return Err("Image too large or empty.".into())}
    Ok((ext,pc64::engine::general_purpose::STANDARD.decode(data).map_err(|_|"Invalid image data.")?))
}
pub fn generate(key:&str,brief:&str,h:u32,dir:&std::path::Path)->Result<String,String>{
    use std::io::Write;
    let ratio=match h {1080=>"1:1",1920=>"9:16",_=>"4:5"};
    let body=json!({"contents":[{"parts":[{"text":image_prompt(brief,h)}]}],
        "generationConfig":{"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":ratio}}});
    let client=ureq::AgentBuilder::new().timeout(Duration::from_secs(150)).redirects(0).build();
    let res=client.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-image:generateContent")
        .set("x-goog-api-key",key).set("Content-Type","application/json").send_string(&body.to_string())
        .map_err(|e|match e {ureq::Error::Status(c,_)=>format!("Image request HTTP {c}."),_=>"Image connection failed.".into()})?;
    let v:Value=serde_json::from_reader(res.into_reader().take(34*1024*1024)).map_err(|_|"Invalid image response.")?;
    let (ext,bytes)=image_bytes(&v)?;
    let stamp=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_nanos();
    let name=format!("pc_gen_{stamp}.{ext}");
    let path=dir.join(&name);
    let mut out=std::fs::OpenOptions::new().write(true).create_new(true).open(&path).map_err(|_|"Image cache unavailable.")?;
    if out.write_all(&bytes).is_err(){let _=std::fs::remove_file(path);return Err("Image cache full.".into())}
    Ok(name)
}
#[test]
fn generated_image_reply(){
    let v=json!({"candidates":[{"content":{"parts":[{"thought":true,"inlineData":{}},{"inlineData":{"mimeType":"image/png","data":"YWJj"}}]}}]});
    let (ext,b)=image_bytes(&v).unwrap();
    assert_eq!(ext,"png");assert_eq!(b.as_slice(),b"abc");
    assert!(image_bytes(&json!({"candidates":[]})).is_err());
    assert!(image_prompt("lake",1920).contains("9:16"));
}
