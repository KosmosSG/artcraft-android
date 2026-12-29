
// Keep the owner-approved icon as the first quick-access control.
fn android_menu(app: &mut SlideApp, ui: &mut egui::Ui) {
    let key=egui::Id::new("deckcraft.android.logo");
    let tex=ui.ctx().data_mut(|data|data.get_temp::<egui::TextureHandle>(key)).unwrap_or_else(||{
        let image=egui::ColorImage::from_rgba_unmultiplied([64,64],include_bytes!("dk.rgba"));
        let texture=ui.ctx().load_texture("Dk",image,egui::TextureOptions::LINEAR);
        ui.ctx().data_mut(|data|data.insert_temp(key,texture.clone()));
        texture
    });
    let mut command=None;
    let ready=app.session.active().is_some();
    // Preserve the toolbar hit area even when the icon has no button decoration.
    let trigger=egui::Button::new(egui::Image::new((tex.id(),egui::vec2(20.,20.))))
        .min_size(egui::vec2(30.,36.)).frame(false);
    egui::menu::MenuButton::from_button(trigger).ui(ui,|ui|{
        ui.set_min_width(226.);
        ui.spacing_mut().button_padding=egui::vec2(8.,3.);
        ui.spacing_mut().interact_size.y=32.;
        for (label,cmd) in [
            ("Open…","app.openDialog"),
            ("Save As…","app.saveAsDialog"),
            ("App Updates","app.checkUpdates"),
            ("Appearance","view.dark"),
            ("Stylus Wheel","android.wheel"),
            ("Preferences…","app.preferences"),
            ("Commands & Shortcuts…","app.palette"),
            ("About DeckCraft","app.about")
        ] {
            if matches!(cmd,"app.checkUpdates"|"app.about"){ui.separator();}
            if cmd=="view.dark"{
                ui.menu_button(label,|ui|{
                    ui.spacing_mut().interact_size.y=32.;
                    let dark=app.ui.brightness==crate::state::Brightness::Dark;
                    for (choice,on) in [("Light Theme",!dark),("Dark Theme",dark)]{
                        if ui.selectable_label(on,choice).clicked(){
                            if !on {command=Some(cmd);}
                            ui.close();
                        }
                    }
                    ui.separator();
                    egui::glass::panel_menu(ui);
                });
            } else if cmd=="android.wheel" {
                ui.menu_button(label,|ui|{
                    ui.spacing_mut().interact_size.y=32.;
                    if ui.add_enabled(ready,egui::Button::new("Show Wheel")).clicked(){
                        crate::android_wheel::request(0.5,0.5);
                        ui.close();
                    }
                    if ui.button("Customize Wheel…").clicked(){
                        crate::android_wheel::customize(ui.ctx());
                        ui.close();
                    }
                });
            } else if ui.add_enabled(ready || cmd!="app.saveAsDialog",{let row=egui::Button::new(label); match cmd {"app.saveAsDialog"=>row.shortcut_text("Ctrl+Shift+S"),"app.openDialog"=>row.shortcut_text("Ctrl+O"),_=>row}}).clicked(){
                command=Some(cmd);
                ui.close();
            }
        }
    }).0.on_hover_text("DeckCraft");
    if let Some(id)=command {
        if id=="app.saveAsDialog" {app.open_backstage(crate::backstage::Page::SaveAs);}
        else if id=="app.about" {app.open_backstage(crate::backstage::Page::About);}
        else {let _=app.run(id,json!({}));}
    }
}
