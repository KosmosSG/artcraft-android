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
    pub fn apply(&self,w:u32,h:u32,mut run:impl FnMut(&str,Value)->Result<(),String>)->Result<(),String>{
        self.check(w,h)?;
        run("file.new",json!({"width":w,"height":h,"background":"white","resolution":72}))?;
        let mut add=|id:&str,p:Value|run(id,p).map_err(|e|format!("Partial new document. {id} failed: {e}"));
        add("layer.newFillLayer.solidColor",json!({"color":self.background}))?;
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
        p.apply(1080,1350,|id,_|{ids.push(id.to_string());Ok(())}).unwrap();
        assert_eq!(ids,["file.new","layer.newFillLayer.solidColor","type.create","type.create"]);
        p.lines[1].y=99999;
        assert!(p.apply(1080,1350,|_,_|panic!()).is_err());
        assert!(Poster::local("").check(1080,1350).is_err());
        assert!(Poster::local("Test").apply(1080,1350,|id,_|{assert_eq!(id,"file.new");Err("stop".into())}).is_err());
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
