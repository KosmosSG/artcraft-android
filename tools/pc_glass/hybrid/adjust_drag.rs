// Keep the editor's latest proposal separate from the sampled canvas value.
// The engine still receives the original Commit / Set / Cancel immediately.
#[derive(Default)]
struct PcDrag {
    next: f64,
    pending: Option<(u64, u64, Value)>,
}

impl PcDrag {
    fn update(&mut self, ctx: &egui::Context, doc: u64, revision: u64, params: Value) -> Option<Value> {
        let now = ctx.input(|i| i.time);
        if now >= self.next {
            self.pending = None;
            self.next = now + 0.090;
            return Some(params);
        }
        // One deadline per burst, even when the finger stops without lifting.
        if self.pending.is_none() {
            ctx.request_repaint_after(std::time::Duration::from_secs_f64(self.next - now));
        }
        self.pending = Some((doc, revision, params));
        None
    }
}

impl PhotocraftApp {
    // The dock can replay a cached panel. Flush at the frame boundary instead
    // of relying on the editor running again after a stationary hold.
    pub(crate) fn pc_flush_adjustment(&mut self, ctx: &egui::Context) {
        let Some(record) = self.adjust_session.as_mut() else { return };
        let drag = &mut record.pc_drag;
        let Some((doc, revision, _)) = drag.pending.as_ref() else { return };
        if !self.session.active().is_some_and(|s|
            s.doc.id.0 == *doc && s.revision == *revision && s.active_layer == Some(record.layer))
            || !self.live_adjust.as_ref().is_some_and(|(id, _)| *id == record.layer)
            || !ctx.input(|i| i.focused)
        {
            *drag = PcDrag::default();
            return;
        }
        let now = ctx.input(|i| i.time);
        if now < drag.next {
            // An earlier input frame may have consumed the scheduled wake.
            ctx.request_repaint_after(std::time::Duration::from_secs_f64(drag.next - now));
        } else {
            if let Some((_, _, params)) = drag.pending.take() {
                self.live_adjust = Some((record.layer, params));
                drag.next = now + 0.090;
            }
        }
    }
}
