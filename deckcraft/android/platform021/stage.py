from pathlib import Path
from PIL import Image
import shutil
src=Path("builder/source/deckcraft/crates/ui-egui/src")
here=Path(__file__).parent
def edit(name,old,new):
    p=src/(name+".rs")
    s=p.read_text()
    assert s.count(old)==1,(p,old,s.count(old))
    p.write_text(s.replace(old,new))
def append(name,extra):
    with (src/(name+".rs")).open("a") as out: out.write("\n"+extra+"\n")
Image.open("baseline/tools/approved-branding/assets/DeckCraft.png").convert("RGBA").resize((64,64),Image.Resampling.LANCZOS).save("/tmp/dk.png")
(src/"ribbon/dk.rgba").write_bytes(Image.open("/tmp/dk.png").tobytes())
edit("ribbon/title_bar","|ui, _| super::qat::bar(app, ui),","|ui, _| {android_menu(app,ui);super::qat::bar(app,ui);},")
append("ribbon/title_bar",(here/"android_menu.rs").read_text())
edit("app/commands",'"app.saveAsDialog" => self.save_as_dialog("deckcraft"),','"app.saveAsDialog" => self.open_backstage(backstage::Page::SaveAs),')
edit("backstage","pub file_type: &'static str,","pub file_type: &'static str,\n    pub android_save_name: Option<String>,")
edit("backstage",'file_type: "pptx",','file_type: "pptx",\n            android_save_name: None,')
edit("backstage","self.page = page;","if self.page!=page {self.android_save_name=None;} self.page=page;")
edit("app","self.keyboard(&ctx);",'''if !self.backstage.as_ref().is_some_and(|bs|bs.page==backstage::Page::SaveAs) {
            self.keyboard(&ctx);
        }''')
edit("app","let editor = !show_page && self.backstage.is_none() && self.session.active().is_some();",'''let saving = self.session.active().is_some() && self.backstage.as_ref().is_some_and(|bs|bs.page==backstage::Page::SaveAs);
        let editor = !show_page && (saving || self.backstage.is_none()) && self.session.active().is_some();''')
edit("app","show_page || self.backstage.is_some(),","show_page || (!saving && self.backstage.is_some()),")
edit("app","self.issue_captures(ui);","if !show_page {crate::android_save_as::show(self,&ctx);}\n        self.issue_captures(ui);")
edit("app/files","fn export_copies(&mut self, fmt: &str, extra: Value, instance: Option<Arc<()>>) -> SaveOutcome {",'''fn export_copies(&mut self, fmt: &str, extra: Value, instance: Option<Arc<()>>) -> SaveOutcome {
        self.export_named(fmt,extra,instance,None)
    }
    pub(crate) fn export_named(&mut self, fmt:&str, extra:Value, instance:Option<Arc<()>>, stem:Option<String>) -> SaveOutcome {''')
edit("app/files","let suggested = self.suggested_name(ext);\n        let files = match format {",'''let suggested = stem.as_ref().map(|n|format!("{n}.{ext}")).unwrap_or_else(||self.suggested_name(ext));
        let title=stem.unwrap_or(title);
        let files = match format {''')
append("lib","mod android_save_as;")
shutil.copyfile(here/"android_save_as.rs",src/"android_save_as.rs")
