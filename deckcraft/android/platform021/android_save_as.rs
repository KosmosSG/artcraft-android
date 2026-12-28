use crate::{SlideApp, backstage::{Page,SAVE_TYPES}};
use egui::{Context,Id,RichText,vec2};
use serde_json::json;

fn extension(fmt:&str)->&'static str {
    match fmt {"pptx"=>"pptx","deckcraft"=>"deckcraft","pdf"=>"pdf","outline"=>"txt",
        "rtf"=>"rtf","png"|"pngAll"=>"png","jpeg"|"jpegAll"=>"jpg",_=>"deckcraft"}
}
fn stem(name:&str)->&str {
    let mut name=name.trim();
    while let Some((base,ext))=name.rsplit_once('.') {
        if base.is_empty() || !["pptx","deckcraft","pdf","txt","rtf","png","jpg","jpeg"].iter().any(|e|e.eq_ignore_ascii_case(ext)){break;}
        name=base.trim_end();
    }
    name
}
fn valid(name:&str)->bool {
    let n=stem(name);
    !n.is_empty() && n!="." && n!=".." && !n.ends_with('.') &&
        !n.chars().any(|c| c.is_control() || matches!(c,'/'|'\\'|':'|'*'|'?'|'"'|'<'|'>'|'|'))
}

pub fn show(app:&mut SlideApp,ctx:&Context) {
    let Some(uid)=app.session.active().map(|d| d.uid) else{return;};
    let pending=app.document_save_pending(uid);
    let Some(bs)=app.backstage.as_mut() else{return};
    if bs.page!=Page::SaveAs{return;}
    let title=app.session.active().map(|d|d.title()).unwrap_or_else(||"Presentation".into());
    let name=bs.android_save_name.get_or_insert_with(||stem(&title).to_owned());
    let visuals=ctx.global_style().visuals.clone();
    let field=visuals.extreme_bg_color;
    let accent=egui::Color32::from_rgb(196,67,15);
    let mut cancel=false;
    let mut submit=false;
    let width=(ctx.content_rect().width()-76.0).clamp(220.0,440.0);
    egui::Modal::new(Id::new("deckcraft.android.saveas"))
        .frame(egui::glass::frame(ctx,egui::Frame::popup(&ctx.global_style())
            .stroke(egui::Stroke::new(1.0,ctx.global_style().visuals.widgets.noninteractive.bg_stroke.color))
            .fill(visuals.window_fill).corner_radius(12).inner_margin(egui::Margin::same(24)),false,12))
        .show(ctx,|ui|{
            ui.set_width(width);
            ui.style_mut().spacing.interact_size.y=44.0;
            ui.style_mut().spacing.button_padding=vec2(12.0,8.0);
            ui.style_mut().visuals.widgets.inactive.bg_fill=field;
            ui.style_mut().visuals.widgets.inactive.weak_bg_fill=field;
            ui.style_mut().visuals.widgets.inactive.bg_stroke=egui::Stroke::new(1.0,visuals.widgets.noninteractive.bg_stroke.color);
            ui.style_mut().visuals.widgets.inactive.corner_radius=egui::CornerRadius::same(6);
            ui.style_mut().visuals.widgets.hovered.corner_radius=egui::CornerRadius::same(6);
            ui.style_mut().visuals.widgets.active.corner_radius=egui::CornerRadius::same(6);
            ui.style_mut().visuals.extreme_bg_color=field;
            ui.label(RichText::new("Save As").size(26.0).color(visuals.text_color()));
            ui.add_space(16.0);
            let label=ui.label("File name");
            let response=ui.add_sized([ui.available_width(),44.0],egui::TextEdit::singleline(name).id(Id::new("deckcraft.android.saveas.name"))
                .font(egui::FontId::proportional(16.0)).margin(egui::Margin::same(10))
                .desired_width(f32::INFINITY).hint_text("Presentation")).labelled_by(label.id);
            ui.add_space(12.0);
            ui.label("File format");
            let current=SAVE_TYPES.iter().find(|s|s.0==bs.file_type).map_or(SAVE_TYPES[0].1,|s|s.1);
            egui::ComboBox::from_id_salt("deckcraft.android.saveas.format").width(ui.available_width())
                .height(260.0).selected_text(current).show_ui(ui,|ui|{
                    for (id,label,_) in SAVE_TYPES {
                        if ui.selectable_label(bs.file_type==id,label).clicked(){bs.file_type=id;}
                    }
                }).response.widget_info(||egui::WidgetInfo::labeled(egui::Role::ComboBox,true,"Save as type"));
            let okay=valid(name);
            let all=matches!(bs.file_type,"pngAll"|"jpegAll");
            {
                ui.label(RichText::new(if !okay {"Enter a valid file name.".to_string()} else {
                    format!("File: {}.{}{}",stem(name),extension(bs.file_type), if all {" (all slides)"} else {""})
                }).size(12.0).color(visuals.text_color()));
            }
            ui.add_space(16.0);
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center),|ui|{
                submit=ui.add_enabled(okay && !pending,egui::Button::new(RichText::new("Choose location").color(egui::Color32::WHITE))
                    .fill(accent).corner_radius(6).min_size(vec2(156.0,44.0))).clicked();
                cancel=ui.add(egui::Button::new("Cancel").fill(field).stroke(egui::Stroke::new(1.0,visuals.widgets.noninteractive.bg_stroke.color)).corner_radius(6).min_size(vec2(100.0,44.0))).clicked();
            });
            if response.has_focus() && ui.input(|i|i.key_pressed(egui::Key::Enter)) && okay{submit=true;}
            if ui.input(|i|i.key_pressed(egui::Key::Escape)) && !ctx.any_popup_open(){cancel=true;}
        });
    if cancel {app.close_backstage();return;}
    if submit && !pending {
        let fmt=bs.file_type;
        let file=stem(name).to_string();
        let suggested=format!("{file}.{}",extension(fmt));
        let instance=Some(bs.instance.clone());
        use crate::app::files::SaveOutcome;
        let outcome=match fmt {
            "pptx"|"deckcraft"=>app.save_as_outcome_for(uid,fmt,&suggested,instance),
            _=>app.export_named(fmt,json!({}),instance,Some(file)),
        };
        match outcome {
            SaveOutcome::Saved|SaveOutcome::Downloaded=>app.close_backstage(),
            SaveOutcome::Failed(reason)=>app.set_status(reason),
            _=>{}
        }
    }
}
