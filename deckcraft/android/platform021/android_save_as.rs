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
    let dark=egui::glass::wc_dark(ctx);
    let ink=if dark{egui::Color32::WHITE}else{egui::Color32::from_rgb(26,29,35)};
    let hint=if dark{egui::Color32::from_gray(226)}else{egui::Color32::from_rgb(58,62,72)};
    let field=if dark{egui::Color32::from_black_alpha(80)}else{egui::Color32::from_white_alpha(155)};
    let edge=egui::Stroke::new(1.,if dark{egui::Color32::from_white_alpha(130)}else{egui::Color32::from_black_alpha(84)});
    let accent=egui::Color32::from_rgb(181,62,10);
    let mut cancel=false;
    let mut submit=false;
    let width=(ctx.content_rect().width()-56.0).clamp(230.0,370.0);
    egui::Modal::new(Id::new("deckcraft.android.saveas"))
        .frame(egui::glass::frame(ctx,egui::Frame::popup(&ctx.global_style())
            .stroke(egui::Stroke::new(1.0,ctx.global_style().visuals.widgets.noninteractive.bg_stroke.color))
            .fill(visuals.window_fill).corner_radius(12).inner_margin(egui::Margin::same(19)),false,12))
        .show(ctx,|ui|{
            ui.set_width(width);
            egui::glass::wc_theme(ui);
            ui.visuals_mut().override_text_color=Some(ink);
            ui.visuals_mut().widgets.noninteractive.fg_stroke.color=ink;
            ui.visuals_mut().widgets.hovered.weak_bg_fill=if dark{egui::Color32::from_white_alpha(38)}else{egui::Color32::from_black_alpha(25)};
            ui.visuals_mut().selection.bg_fill=accent;
            ui.visuals_mut().selection.stroke=egui::Stroke::new(1.,egui::Color32::WHITE);
            ui.style_mut().spacing.interact_size.y=38.0;
            ui.style_mut().spacing.button_padding=vec2(12.0,8.0);
            ui.style_mut().visuals.widgets.inactive.bg_fill=field;
            ui.style_mut().visuals.widgets.inactive.weak_bg_fill=field;
            ui.style_mut().visuals.widgets.inactive.bg_stroke=edge;
            ui.style_mut().visuals.widgets.inactive.corner_radius=egui::CornerRadius::same(6);
            ui.style_mut().visuals.widgets.hovered.corner_radius=egui::CornerRadius::same(6);
            ui.style_mut().visuals.widgets.active.corner_radius=egui::CornerRadius::same(6);
            ui.style_mut().visuals.extreme_bg_color=field;
            ui.label(RichText::new("Save As").size(23.0).color(ink));
            ui.add_space(12.0);
            let label=ui.label("File name");
            let response=ui.add_sized([ui.available_width(),38.0],egui::TextEdit::singleline(name).id(Id::new("deckcraft.android.saveas.name"))
                .font(egui::FontId::proportional(14.0)).margin(egui::Margin::same(9))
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
            ui.add_space(4.0);
            let okay=valid(name);
            let all=matches!(bs.file_type,"pngAll"|"jpegAll");
            {
                ui.label(RichText::new(if !okay {"Enter a valid file name.".to_string()} else {
                    format!("{}.{}{}",stem(name),extension(bs.file_type), if all {" (all slides)"} else {""})
                }).size(12.0).color(if okay{hint}else if dark{egui::Color32::from_rgb(255,185,170)}else{egui::Color32::DARK_RED}));
            }
            ui.add_space(12.0);
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center),|ui|{
                submit=ui.add_enabled(okay && !pending,egui::Button::new(RichText::new("Choose location").color(egui::Color32::WHITE))
                    .fill(accent).stroke(egui::Stroke::new(1.,egui::Color32::from_white_alpha(72))).corner_radius(20).min_size(vec2(138.,36.))).clicked();
                cancel=ui.add(egui::Button::new(RichText::new("Cancel").color(ink)).fill(egui::Color32::TRANSPARENT).stroke(edge).corner_radius(20).min_size(vec2(84.,36.))).clicked();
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
