mod poster;
use poster::{Poster,PROVIDERS,MODELS};
use std::{cell::RefCell,sync::mpsc::{self,Receiver},time::Duration};
use crate::PhotocraftApp;

#[derive(Default)]
struct Panel {
    exchange:Option<String>,reply:String,open:bool, provider:usize, model:String, key:String, brief:String,
    height:u32, status:String, draft:Option<Poster>, pending:Option<Receiver<Result<Poster,String>>>,
}
thread_local! { static PANEL:RefCell<Panel>=RefCell::new(Panel{provider:4,height:1350,..Default::default()}); }

pub fn exchange(mut send:impl FnMut(&str)->Result<String,String>,ctx:&egui::Context){
    PANEL.with(|cell|{
        let mut p=cell.borrow_mut();
        if let Some(cmd)=p.exchange.take(){
            p.status.clear();
            match send(&cmd){
                Ok(s) if s=="OK"=>p.status="Prompt copied. Paste it into Gemini Chat.".into(),
                Ok(s) if s.starts_with("DATA:")=>{
                    p.reply=s[5..].to_owned();
                    p.review();
                }
                Ok(s) if s=="COPIED"=>p.status="Copied. Open Gemini Chat and paste the prompt.".into(),
                Ok(_)=>p.status="No usable reply. Copy the JSON from Gemini, then tap Paste reply.".into(),
                Err(_)=>p.status="Android clipboard unavailable. Paste into the reply field.".into(),
            }
            ctx.request_repaint();
        }
    })
}
pub fn draw(app:&mut PhotocraftApp,ctx:&egui::Context){
    PANEL.with(|state|{
        let mut p=state.borrow_mut();
        if !p.open {
            egui::Window::new("Poster shortcut").title_bar(false).resizable(false)
                .anchor(egui::Align2::RIGHT_BOTTOM,[-68.0,-42.0]).show(ctx,|ui|{
                    if ui.button("AI Poster").clicked(){p.open=true;}
                });
            return;
        }
        let mut open=true;
        egui::Window::new("ArtCraft  /  Poster Assistant").open(&mut open).collapsible(false)
            .default_width(354.0).vscroll(true).show(ctx,|ui|p.body(app,ui));
        if !open || ctx.input_mut(|i|i.consume_key(egui::Modifiers::NONE,egui::Key::Escape)){
            p.open=false;
            p.key=String::new();
            p.pending=None;
            p.status.clear();
        }
    });
}
impl Panel {
    fn review(&mut self){
        self.draft=None;
        match poster::import_reply(&self.reply,self.height){
            Ok(p)=>{self.draft=Some(p);self.status="Review the layers below.".into();}
            Err(e)=>self.status=e,
        }
    }
    fn body(&mut self,app:&mut PhotocraftApp,ui:&mut egui::Ui){
        if let Some(rx)=&self.pending {
            match rx.try_recv(){
                Ok(result)=>{
                    self.pending=None;
                    match result{Ok(plan)=>{self.draft=Some(plan);self.status.clear()},Err(e)=>self.status=e}
                }
                Err(mpsc::TryRecvError::Empty)=>{
                    ui.label("Preparing a layout…");
                    ui.ctx().request_repaint_after(Duration::from_millis(150));
                    if ui.button("Discard reply").clicked(){self.pending=None;}
                    return;
                }
                Err(_)=>{self.pending=None;self.status="Request interrupted.".into();}
            }
        }
        ui.horizontal_wrapped(|ui|{
            if ui.selectable_label(self.provider==4,"Gemini Chat").clicked() && self.provider!=4 {
                self.key=String::new();self.status.clear();self.draft=None;self.provider=4;
            }
            for (i,label) in PROVIDERS.iter().enumerate(){
                if ui.selectable_label(self.provider==i,*label).clicked() && self.provider!=i{
                    self.key=String::new();self.provider=i;self.model=MODELS[i].into();
                    self.status.clear();self.draft=None;
                }
            }
        });
        if self.provider==4 {ui.small("No API key · Copy a prompt to Gemini, then bring its JSON reply back here.");}else if self.provider!=0 {
            ui.small("Model ID");
            ui.text_edit_singleline(&mut self.model);
            ui.add(egui::TextEdit::singleline(&mut self.key).password(true).hint_text("API key for this request"));
            ui.small("Sends brief and dimensions to this provider. API charges may apply. No canvas upload.");
        }else{ui.small("Offline template · Enter one text layer per line, up to 8.");}
        ui.horizontal_wrapped(|ui|{
            for (label,h) in [("4:5 Feed",1350),("1:1 Square",1080),("9:16 Story",1920)]{
                if ui.selectable_label(self.height==h,label).clicked() && h!=self.height{
                    self.height=h;self.draft=None;
                }
            }
        });
        if ui.add(egui::TextEdit::multiline(&mut self.brief).desired_rows(3).hint_text("Your poster brief")).changed(){
            self.draft=None;self.status.clear();
        }
        let h=self.height;
        if self.provider==4 {
            if ui.button("1   Copy prompt & open Gemini").clicked(){
                match poster::chat_prompt(&self.brief,h){
                    Ok(s)=>{self.exchange=Some(format!("COPY:{s}"));self.draft=None;}
                    Err(e)=>self.status=e,
                }
            }
            ui.small("Paste into Gemini and send. Copy the JSON code block or share its text to PhotoCraft.");
            ui.horizontal_wrapped(|ui|{
                if ui.button("2   Paste reply").clicked(){self.exchange=Some("PASTE".into());self.draft=None;}
                if ui.button("Load shared text").clicked(){self.exchange=Some("SHARE".into());self.draft=None;}
            });
            if ui.add(egui::TextEdit::multiline(&mut self.reply).desired_rows(2).hint_text("Gemini JSON reply")).changed(){
                self.draft=None;self.status.clear();
            }
            ui.horizontal(|ui|{
                if ui.button("Review JSON").clicked(){self.review();}
                if ui.button("Clear reply").clicked(){self.reply.clear();self.status.clear();self.draft=None;}
            });
        }else if ui.button(if self.provider==0{"Prepare layout"}else{"Send brief & prepare layout"}).clicked(){
            self.draft=None;
            self.status.clear();
            if self.brief.trim().is_empty() || self.brief.len()>4096{
                self.status="Enter a brief up to 4096 bytes.".into();
            }else if self.provider==0{
                let mut plan=Poster::local(&self.brief);
                for l in &mut plan.lines{l.y=l.y*h/1350;}
                match plan.check(1080,h){Ok(())=>self.draft=Some(plan),Err(e)=>self.status=e}
            }else{
                let (tx,rx)=mpsc::channel();
                let (id,model,key,brief)=(self.provider,self.model.clone(),std::mem::take(&mut self.key),self.brief.clone());
                self.pending=Some(rx);
                std::thread::spawn(move||{let _=tx.send(poster::request(id,model,key,brief,1080,h));});
                ui.ctx().request_repaint();
            }
        }
        if self.exchange.is_some(){ui.ctx().request_repaint();}
        if let Some(plan)=&mut self.draft {
            ui.separator();
            ui.label(format!("1080 × {h}    /    Fill {}",plan.background));
            ui.small("Review layers · Edit copy before creating");
            for l in &mut plan.lines{
                ui.text_edit_singleline(&mut l.text);
                ui.small(format!("{} pt    {}    x {}   y {}",l.size,l.color,l.x,l.y));
            }
            if ui.button("Create new editable document").clicked(){
                match plan.apply(1080,h,|id,args|app.run(id,args).map(|_|())){
                    Ok(())=>{self.status="Created. Use Layers to refine, then Save As.".into();self.draft=None;}
                    Err(e)=>self.status=e,
                }
            }
        }
        if !self.status.is_empty(){ui.label(self.status.as_str());}
    }
}
