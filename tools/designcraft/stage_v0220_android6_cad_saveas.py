#!/usr/bin/env python3
"""Build 13: CADCraft-inspired Save As styling, no save or input backend changes."""
from pathlib import Path
import sys

def once(path, old, new):
    source = path.read_text()
    assert source.count(old) == 1, (str(path), old[:160], source.count(old))
    path.write_text(source.replace(old, new, 1))

def main(android):
    assert android.name == "designcraft-android" and android.parents[1].name == "designcraft"
    d = android.parents[1] / "crates/ui-egui/src/dialogs.rs"
    # Local modal frame: keep the user's light/dark preference, but match the
    # reference's deep neutral surface, generous insets, and rounded outline.
    once(d, '''    crate::modal_drag::modal(ctx, host, instance).backdrop_color(backdrop).show(ctx, |ui| {
        let frame_margin = egui::Frame::popup(ui.style()).total_margin().sum();''', '''    // dc-cad-save-as-style: local palette and frame only.
    let dc_tokens = crate::theme::Tokens::get(ctx);
    let dc_dark = dc_tokens.panel.r() < 140;
    let dc_panel = if dc_dark { egui::Color32::from_gray(32) } else { egui::Color32::from_gray(250) };
    let dc_field = if dc_dark { egui::Color32::from_gray(43) } else { egui::Color32::from_gray(240) };
    let dc_border = if dc_dark { egui::Color32::from_gray(77) } else { egui::Color32::from_gray(190) };
    let dc_text = if dc_dark { egui::Color32::from_gray(240) } else { egui::Color32::from_gray(30) };
    let dc_accent = egui::Color32::from_rgb(171, 40, 73);
    let dc_frame = (d.id == "dcSaveAs").then(|| egui::Frame::new()
        .fill(dc_panel).stroke(egui::Stroke::new(1.0, dc_border))
        .corner_radius(10).inner_margin(20));
    let modal = crate::modal_drag::modal(ctx, host, instance).backdrop_color(backdrop);
    let modal = if let Some(frame) = dc_frame { modal.frame(frame) } else { modal };
    modal.show(ctx, |ui| {
        let frame_margin = dc_frame.unwrap_or_else(|| egui::Frame::popup(ui.style())).total_margin().sum();
        if d.id == "dcSaveAs" {
            ui.spacing_mut().item_spacing = egui::vec2(9.0, 8.0);
            ui.spacing_mut().interact_size.y = 36.0;
            ui.spacing_mut().button_padding = egui::vec2(12.0, 8.0);
            let v = ui.visuals_mut();
            v.override_text_color = None;
            v.extreme_bg_color = dc_field;
            for widget in [&mut v.widgets.inactive, &mut v.widgets.hovered, &mut v.widgets.active] {
                widget.bg_fill = dc_field;
                widget.weak_bg_fill = dc_field;
                widget.bg_stroke = egui::Stroke::new(1.0, dc_border);
                widget.fg_stroke.color = dc_text;
                widget.corner_radius = egui::CornerRadius::same(5);
            }
            v.selection.bg_fill = dc_accent;
        }''')
    once(d, '            "dcSaveAs" => 400.0,', '            "dcSaveAs" => 350.0,')
    once(d, '        let title_size = if d.id == "dcSaveAs" { 22.0 } else { 16.0 };', '''        let title_size = if d.id == "dcSaveAs" { 23.0 } else { 16.0 };
        let title_font = if d.id == "dcSaveAs" { egui::FontId::proportional(title_size) } else { semibold(title_size) };''')
    for line in ['                    crate::rtl::label(ui, egui::RichText::new(title).font(semibold(title_size)));',
                 '            crate::rtl::label(ui, egui::RichText::new(title).font(semibold(title_size)));']:
        once(d, '\n'+line+'\n', '\n'+line.replace('semibold(title_size)', 'title_font.clone()')+'\n')
    once(d, '            crate::rtl::label(ui, egui::RichText::new(title).font(title_font.clone()));\n        }\n        let margin = egui::Frame::popup(ui.style()).inner_margin;\n        let title_row',
            '            crate::rtl::label(ui, egui::RichText::new(title).font(title_font.clone()));\n        }\n        let margin = dc_frame.unwrap_or_else(|| egui::Frame::popup(ui.style())).inner_margin;\n        let title_row')
    once(d, '''                            ui.spacing_mut().interact_size.y = 30.0;
                            ui.spacing_mut().item_spacing.y = 6.0;
                            ui.add(egui::Label::new(egui::RichText::new(
                                "Save your document, then choose where to store it.")
                                .color(crate::theme::Tokens::get(ui.ctx()).text_dim)).wrap());
                            ui.add_space(8.0);''', '''                            ui.spacing_mut().interact_size.y = 38.0;
                            ui.spacing_mut().item_spacing.y = 7.0;''')
    once(d, '''                            let response = ui.add(egui::TextEdit::singleline(&mut filename)
                                .id_salt("dc_save_filename")
                                .desired_width((ui.available_width() - 4.0).max(1.0))
                                .hint_text("Enter file name")).labelled_by(name_label.id);''', '''                            let field_width = (ui.available_width() - 4.0).max(1.0);
                            let response = ui.add_sized([field_width, 38.0],
                                egui::TextEdit::singleline(&mut filename)
                                    .id_salt("dc_save_filename")
                                    .font(egui::FontId::proportional(14.0))
                                    .margin(egui::Margin::symmetric(10, 9))
                                    .desired_width(field_width)
                                    .hint_text("Enter file name")).labelled_by(name_label.id);''')
    once(d, '''                            let response = ui.add_sized([combo_width, 30.0],
                                egui::Button::new(format!("{selected}  {arrow}"))).labelled_by(label.id);''', '''                            let response = ui.add_sized([combo_width, 38.0],
                                egui::Button::new(egui::RichText::new(selected).size(14.0).color(dc_text))
                                    .right_text(arrow).fill(dc_field)
                                    .stroke(egui::Stroke::new(1.0, dc_border))
                                    .corner_radius(5)).labelled_by(label.id);''')
    once(d, '                                let accent = tokens.accent_strong;', '                                let accent = dc_accent;')
    once(d, '''                                Ok(name) => {
                                    ui.add(egui::Label::new(egui::RichText::new(format!("Save as: {name}"))
                                        .color(crate::theme::Tokens::get(ui.ctx()).text_dim)).wrap());
                                }''', '''                                Ok(_) => {} // Filename and extension are still validated in the backend.''')
    once(d, '''                            let idml = d.s("format") == "idml";
                            let hint = if idml { "IDML may not retain all DesignCraft features." }
                                else { "Preserves editable document content." };
                            ui.add(egui::Label::new(egui::RichText::new(hint)
                                .color(crate::theme::Tokens::get(ui.ctx()).text_dim)).wrap());''', '''                            if d.s("format") == "idml" {
                                ui.add(egui::Label::new(egui::RichText::new(
                                    "IDML may not retain all DesignCraft features.")
                                    .color(ui.visuals().warn_fg_color)).wrap());
                            }''')
    # Change only the Save As action buttons, preserving confirmation/cancel logic.
    once(d, '''                        egui::Button::new(crate::rtl::widget(ui, egui::RichText::new(ok_label).color(egui::Color32::WHITE)))
                            .fill(crate::theme::Tokens::get(ui.ctx()).accent_strong),''', '''                        if d.id == "dcSaveAs" {
                            egui::Button::new(egui::RichText::new("Choose location").size(14.0).color(egui::Color32::WHITE))
                                .fill(dc_accent).stroke(egui::Stroke::NONE)
                                .corner_radius(6).min_size(egui::vec2(132.0, 38.0))
                        } else {
                            egui::Button::new(crate::rtl::widget(ui, egui::RichText::new(ok_label).color(egui::Color32::WHITE)))
                                .fill(crate::theme::Tokens::get(ui.ctx()).accent_strong)
                        },''')
    once(d, '''                let cancel = d.id != "alert" && ui.button(crate::rtl::widget(ui, crate::i18n::tr(&app.ui.language, cancel_label))).clicked();''', '''                let cancel = if d.id == "dcSaveAs" {
                    ui.add(egui::Button::new(egui::RichText::new("Cancel").size(14.0).color(dc_text))
                        .fill(dc_field).stroke(egui::Stroke::new(1.0, dc_border))
                        .corner_radius(6).min_size(egui::vec2(84.0, 38.0))).clicked()
                } else {
                    d.id != "alert" && ui.button(crate::rtl::widget(ui, crate::i18n::tr(&app.ui.language, cancel_label))).clicked()
                };''')
    print("PASS: CADCraft-style rounded local Save As frame, filename, inline dropdown and touch-sized actions; validation retained")

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
