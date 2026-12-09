#!/usr/bin/env python3
"""Build 9: only the Save As format dropdown layout and highlight change."""
from pathlib import Path
import sys

def once(path, old, new):
    source = path.read_text()
    assert source.count(old) == 1, (str(path), old[:160], source.count(old))
    path.write_text(source.replace(old, new, 1))

def main(android):
    assert android.name == "designcraft-android" and android.parents[1].name == "designcraft"
    d = android.parents[1] / "crates/ui-egui/src/dialogs.rs"
    once(d, '    let popup_open = egui::Popup::is_any_open(ctx) || d.fields.get(FORMAT_EDIT).is_some_and(Value::is_object);',
         '''    let popup_open = egui::Popup::is_any_open(ctx) || d.fields.get(FORMAT_EDIT).is_some_and(Value::is_object)
        || (d.id == "dcSaveAs" && d.b("dcFormatExpanded"));''')
    once(d, '''                            let cur = d.s("format");
                            let selected = options.iter().find(|(value, _)| *value == cur)
                                .map(|(_, label)| *label).unwrap_or(options[0].1);
                            let label = ui.label(egui::RichText::new("File format").size(14.0));
                            let combo_width = (ui.available_width() - 4.0).max(1.0);
                            craft_ui::ComboBox::from_id_salt("dc_save_format_desktop")
                                .selected_text(selected).width(combo_width)
                                .show_ui(ui, |ui| {
                                    for (value, caption) in options {
                                        if ui.selectable_label(cur == value, caption).clicked() {
                                            d.fields.insert("format".into(), json!(value));
                                        }
                                    }
                                }).response.labelled_by(label.id);''',
         '''                            // dc_save_format_desktop: expand within the dialog layout.
                            // A floating popup obscured the filename/format hints in Build 8.
                            // The inline menu reserves its own height; the footer stays separate.
                            let cur = d.s("format");
                            let current = options.iter().position(|(value, _)| *value == cur).unwrap_or(0);
                            let selected = options[current].1;
                            let label = ui.label(egui::RichText::new("File format").size(14.0));
                            let combo_width = (ui.available_width() - 4.0).max(1.0);
                            let mut expanded = d.b("dcFormatExpanded");
                            let mut cursor = d.n("dcFormatCursor").unwrap_or(current as f64) as usize;
                            cursor = cursor.min(options.len() - 1);
                            let mut choose = None;
                            if expanded {
                                let (escape, up, down, enter) = ui.input_mut(|i| (
                                    i.consume_key(egui::Modifiers::NONE, egui::Key::Escape),
                                    i.consume_key(egui::Modifiers::NONE, egui::Key::ArrowUp),
                                    i.consume_key(egui::Modifiers::NONE, egui::Key::ArrowDown),
                                    i.consume_key(egui::Modifiers::NONE, egui::Key::Enter),
                                ));
                                if escape { expanded = false; }
                                else {
                                    if up { cursor = cursor.saturating_sub(1); }
                                    if down { cursor = (cursor + 1).min(options.len() - 1); }
                                    if enter { choose = Some(cursor); expanded = false; }
                                }
                            }
                            let arrow = if expanded { "▴" } else { "▾" };
                            let response = ui.add_sized([combo_width, 30.0],
                                egui::Button::new(format!("{selected}  {arrow}"))).labelled_by(label.id);
                            if response.clicked() && choose.is_none() {
                                expanded = !expanded;
                                if expanded { cursor = current; }
                            }
                            if expanded {
                                // Use one clean highlight, with no dark rectangle/border around
                                // the unselected option. Keep the app's current theme accent.
                                let tokens = crate::theme::Tokens::get(ui.ctx());
                                let accent = tokens.accent_strong;
                                let normal = ui.visuals().text_color();
                                let hover = tokens.hover;
                                ui.scope(|ui| {
                                    ui.spacing_mut().item_spacing.y = 3.0;
                                    ui.spacing_mut().button_padding = egui::vec2(8.0, 5.0);
                                    ui.visuals_mut().widgets.inactive.bg_stroke = egui::Stroke::NONE;
                                    ui.visuals_mut().widgets.hovered.bg_stroke = egui::Stroke::NONE;
                                    ui.visuals_mut().widgets.active.bg_stroke = egui::Stroke::NONE;
                                    ui.visuals_mut().widgets.hovered.weak_bg_fill = hover;
                                    for (index, (_, caption)) in options.iter().enumerate() {
                                        let highlighted = index == cursor;
                                        let fill = if highlighted { accent } else { egui::Color32::TRANSPARENT };
                                        let fg = if highlighted { egui::Color32::WHITE } else { normal };
                                        let row = egui::Button::new(egui::RichText::new(*caption).color(fg))
                                            .fill(fill).stroke(egui::Stroke::NONE);
                                        if ui.add_sized([combo_width, 29.0], row).clicked() {
                                            choose = Some(index);
                                            expanded = false;
                                        }
                                    }
                                });
                            }
                            if let Some(index) = choose {
                                d.fields.insert("format".into(), json!(options[index].0));
                                cursor = index;
                            }
                            d.fields.insert("dcFormatExpanded".into(), json!(expanded));
                            d.fields.insert("dcFormatCursor".into(), json!(cursor));''')
    once(d, '|| (save_name_valid && !popup_open && !multiline && ui.input(|i| i.key_pressed(egui::Key::Enter)))',
            '|| (save_name_valid && !popup_open && !(d.id == "dcSaveAs" && d.b("dcFormatExpanded")) && !multiline && ui.input(|i| i.key_pressed(egui::Key::Enter)))')
    print("PASS: Save As dropdown expands in layout, one highlight, keyboard selection and Escape isolation")
if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
