"""Android starts in the library. Leave Help, file dispatch and library errors intact."""
from pathlib import Path
import sys
def patch(s):
    old='self.ui.dialog = Some(dialog);\n            // a drop queued'
    assert s.count(old)==1
    return s.replace(old,'''if cfg!(target_os="android") && matches!(&dialog, crate::state::Dialog::Welcome { .. }) {
                self.ui.record_startup_dialog_seen();
            } else {
                self.ui.dialog = Some(dialog);
                self.defer_dropped_files();
            }
            // a drop queued''').replace('            self.defer_dropped_files();\n        }\n    }','        }\n    }',1)
p=Path(sys.argv[1])
s=p.read_text()
out=patch(s)
assert out.count('self.defer_dropped_files();')==s.count('self.defer_dropped_files();')
p.write_text(out)

def change(file, old, new):
    src=file.read_text()
    assert src.count(old)==1, (file,old)
    file.write_text(src.replace(old,new))

# Keep established catalogues in place. Fresh libraries need a filesystem
# that supports an exclusive catalogue lock even on emulated external storage.
builder=Path(sys.argv[2])
change(builder,'    app_data_dir(app).map(|base| base.join("config"))','''    let private = app.internal_data_path().map(|base| base.join("config"));
    let previous = app_data_dir(app).map(|base| base.join("config"));
    if let Some(dir) = &private {
        if dir.join("library").exists() { return private; }
    }
    if let Some(dir) = &previous {
        if dir.join("library").exists() { return previous; }
    }
    private.or(previous)''')
change(builder,'    let lib_dir = dir.join("library");','''    let lib_dir = dir.join("library");
    if let Err(error) = std::fs::create_dir_all(&lib_dir) {
        log::warn!("creating private library: {error}");
    }''')
n=p.parent.parent/'panels/notices.rs'
change(n,'    activate: Option<usize>,','''    activate: Option<usize>,
    ok_rect: Option<egui::Rect>,
    ok_down: bool,
    ok_touch: Option<egui::TouchId>,''')
change(n,'        self.activate = None;', '''        self.activate = None;
        self.ok_rect = None;
        self.ok_down = false;
        self.ok_touch = None;''')
change(n,'            let responses = responses.borrow();','''            let responses = responses.borrow();
            if cfg!(target_os="android") && buttons.len()==1 && buttons[0].0=="noticeOk" {
                input.ok_rect = responses.first().map(|r| r.rect);
            }''')
change(n,'    filter_prompt_events(app, raw);\n    started','''    // Capture a settled, single-button notice before the background barrier
    // filters touch starts. Reuse the normal deferred activation path.
    let input=&mut app.notice_input;
    if input.laid_out && !input.transition && let Some(rect)=input.ok_rect {
        for event in &raw.events {
            use egui::{Event,PointerButton,TouchPhase};
            match event {
                Event::Touch{id,phase:TouchPhase::Start,pos,..} => {
                    input.ok_touch=rect.contains(*pos).then_some(*id);
                }
                Event::Touch{id,phase:TouchPhase::End,pos,..} => {
                    if input.ok_touch.take()==Some(*id) && rect.contains(*pos) {
                        input.activate=Some(0);
                    }
                }
                Event::PointerButton{button:PointerButton::Primary,pressed,pos,..} => {
                    if *pressed {input.ok_down=rect.contains(*pos);}
                    else if std::mem::take(&mut input.ok_down) && rect.contains(*pos) {
                        input.activate=Some(0);
                    }
                }
                Event::Touch{phase:TouchPhase::Cancel,..} | Event::WindowFocused(false) => {
                    input.ok_down=false;
                    input.ok_touch=None;
                }
                Event::PointerGone => input.ok_down=false,
                _=>{}
            }
        }
    }
    filter_prompt_events(app, raw);
    started''')
change(n,'RichText::new(text).color(t.text_label)','RichText::new(text).color(if cfg!(target_os="android") {ui.visuals().text_color()} else {t.text_label})')

# The Android builder wraps the state directly. Install Craft's pass hooks,
# menu service, theme tokens and completion callbacks before the first pass.
change(builder,'    create_hook = {','''    create_hook = {
        "lightcraft": "            shell.inner.install_framework(&cc.egui_ctx);\\n",''')
menu=p.parent.parent/'menus/menubar.rs'
change(menu,'''            .fit_to_exact_size(egui::vec2(22.0, 22.0));
        let icon = ui.add(egui::Button::image(artwork).frame(false));''','''            .fit_to_exact_size(egui::vec2(18.0, 18.0));
        // Keep the hit area as large as the navigation buttons and centre
        // the original artwork inside the visible part of the title bar.
        let (slot, icon) = ui.allocate_exact_size(egui::vec2(30.0, 30.0), egui::Sense::click());
        let visible = ui.max_rect().intersect(ui.clip_rect());
        let center = egui::pos2(slot.center().x, visible.center().y);
        artwork.paint_at(ui, egui::Rect::from_center_size(center, egui::vec2(18.0,18.0)));''')
change(menu,'    let bar = menu_bar(app);\n    let mac = ui.ctx().os() == egui::os::OperatingSystem::Mac;', '''    let max_width = (max_width - 42.0).max(0.0);
    let bar = menu_bar(app);
    let mac = ui.ctx().os() == egui::os::OperatingSystem::Mac;''')
