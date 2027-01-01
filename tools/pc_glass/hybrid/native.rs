// Included in app/frame.rs by the Android builder, after the other UI overlays.
// Only the workspace is gated during blocking dialogs. The normal dialog host,
// job pump, file replies, preview workers and frame accounting continue to run.
impl PhotocraftApp {
    // Flame and other schema-based filters own their controls, including
    // continuous thumb drags and the scroll bar, while the form is open.
    pub fn pc_parameter_dialog_open(&self) -> bool {
        use craft::ui::patterns::form_dialogs::HostedParamDialog;
        self.framework.dialogs.get::<HostedParamDialog>().is_some()
    }

    pub fn pc_hybrid_dialog(&self) -> bool {
        (self.export_open.is_some() || prefs_ui::window_open(self))
            && self.framework.dialogs.shows_modal()
    }

    fn pc_cover_workspace(&self, ui: &egui::Ui) -> bool {
        // Keep the live canvas visible behind Export As; only gate heavy workspace
        // layout behind Preferences when no canvas picker/guide preview is active.
        if !self.pc_hybrid_dialog()
            || self.export_open.is_some()
            || screen_picker::busy(self)
            || self.live_stroke.is_some()
            || prefs_ui::pc_needs_canvas(self)
        {
            return false;
        }
        let rect = ui.max_rect();
        let shade = if ui.visuals().dark_mode {
            egui::Color32::from_rgb(27, 29, 34)
        } else {
            egui::Color32::from_rgb(171, 176, 185)
        };
        ui.painter().rect_filled(rect, 0.0, shade);
        true
    }
}
