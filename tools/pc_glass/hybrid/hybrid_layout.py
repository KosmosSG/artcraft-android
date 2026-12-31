#!/usr/bin/env python3
"""Splice only the builder-owned launcher. No reverse dependency on a cdylib."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARK = "// ARTCRAFT_HYBRID_V1"
# Native dialogs own the format when formats is empty.
EXPORT = {
    "photocraft": (
        "",
        'photocraft_ui_egui::menus::invoke(&mut self.inner,ctx,"file.export.exportAs",json!({}))?;',
    ),
    "vectorcraft": (
        "Png,Svg,Pdf,Webp",
        """
        if c.format == Pdf {
            vectorcraft_ui_egui::io::export_pdf(&mut self.inner,json!({}))?;
        } else {
            let options=if c.format==Svg {json!({})} else {
                json!({"scale":f64::from(c.scale_percent)/100.0,
                    "background":if c.transparent {"transparent"} else {"white"}})
            };
            vectorcraft_ui_egui::io::export(&mut self.inner,Some(c.format.extension()),None,&options)?;
        }""",
    ),
    "deckcraft": (
        "Png,Pdf",
        'if !self.inner.export_as(c.format.extension(),json!({})){return Err("Export cancelled or unavailable".into());}',
    ),
    "gridcraft": ("Pdf", 'self.inner.run("file.exportPdf",json!({}))?;'),
    "wordcraft": (
        "Png,Pdf",
        'self.inner.run(if c.format==Pdf {"file.exportPdf"} else {"file.exportPng"},json!({}))?;',
    ),
    "designcraft": (
        "Png,Pdf",
        'designcraft_ui_egui::menus::activate_native(&mut self.inner,ctx,if c.format==Pdf {"file.exportPdf"} else {"file.exportPng"},&json!({}));',
    ),
    "pdfcraft": ("", 'self.inner.run_command(ctx,"export.image");'),
    "filmcraft": (
        "",
        'filmcraft_ui_egui::menus::invoke(&mut self.inner,ctx,"file.exportFrame",json!({}))?;',
    ),
    "lightcraft": (
        "",
        'lightcraft_ui_egui::menus::run_ui_command(&mut self.inner,"dialog.export",&json!({})).ok_or("Export unavailable")??;',
    ),
    "effectcraft": (
        "",
        'effectcraft_ui_egui::menus::invoke(&mut self.inner,ctx,"renderQueue.add",json!({}))?;',
    ),
}

# Borrow only visible rows. Look up switches again by stable id on actual clicks.
LAYERS = {
    "photocraft": ("layer.select", "layer.new.layer", "layer.setProps", "layer"),
    "vectorcraft": ("layer.setCurrent", "layer.new", "layer.setProps", "id"),
    "designcraft": ("layer.activate", "layer.new", "layer.set", "id"),
    "effectcraft": ("layer.select", "layer.newNull", "layer.setSwitch", "layers"),
}


def bindings(app):
    if app not in LAYERS:
        return (
            "let count=0; let row=|_:usize|None;",
            'return Err("Layers unavailable".into());',
        )
    select, add, change, key = LAYERS[app]
    name = "&l.name"
    visible, locked = "l.visible", "l.locked"
    layers = "active().map(|s| &s.doc.layers)"
    target = "id"
    if app == "effectcraft":
        layers = "active_comp().map(|s| &s.layers)"
        visible, locked, target = "l.switches.video", "l.switches.locked", "[id]"
    elif app == "vectorcraft":
        name = 'l.name.as_deref().unwrap_or("Layer")'
    elif app == "photocraft":
        locked = "l.locks.all"
    view = f"""
        let layers=self.inner.session.{layers};
        let count=layers.map_or(0, |ls|ls.len());
        let row=|i:usize|{{
            let l=layers?.get(i)?;
            Some(hybrid_shell::LayerRowView{{id:l.id.0,name:{name},visible:{visible},locked:{locked}}})
        }};"""
    vis = f'json!({{"{key}":id,"visible":!{visible}}})'
    lock = f'json!({{"{key}":id,"locked":!{locked}}})'
    if app == "photocraft":
        lock = 'json!({"layer":id,"locks":{"all":!l.locks.all}})'
    if app == "effectcraft":
        vis = 'json!({"layers":[id],"switch":"video","value":!l.switches.video})'
        lock = 'json!({"layers":[id],"switch":"lock","value":!l.switches.locked})'
    run = (
        "effectcraft_ui_egui::menus::invoke(&mut self.inner,ctx,cmd,args)"
        if app == "effectcraft"
        else "self.inner.run(cmd,args)"
    )
    return (
        view,
        f"""
        let (cmd,args)=match action {{
            AddLayer=>("{add}",json!({{}})),
            SelectLayer(id)=>("{select}",json!({{"{key}":{target}}})),
            ToggleLayerVisibility(id)|ToggleLayerLock(id)=>{{
                let l=self.inner.session.{layers}.and_then(|ls|ls.iter().find(|l|l.id.0==id)).ok_or("Layer no longer exists")?;
                ("{change}",if matches!(action,ToggleLayerVisibility(_)){{{vis}}}else{{{lock}}})
            }}
            _=>unreachable!(),
        }};
        {run}?;
        """,
    )


def once(s, pattern, replacement):
    matches = list(re.finditer(pattern, s, re.M))
    if len(matches) != 1:
        raise ValueError(f"hybrid layout: expected one {pattern!r}, got {len(matches)}")
    m = matches[0]
    return s[: m.start()] + replacement(m) + s[m.end() :]


def launcher(s, app):
    if MARK in s:
        if (
            s.count(MARK) != 1
            or s.count("self.hybrid_shell.run_frame(") != 1
            or "pub mod hybrid_shell;" not in s
        ):
            raise ValueError("partial hybrid patch")
        return s
    host = {
        "photocraft": "PhotoCraftAndroidApp",
        "vectorcraft": "VectorCraftAndroidApp",
    }.get(app, "AndroidShell")
    custom = host != "AndroidShell"
    activity = "self.bridge.app" if custom else "self.app"
    bridge = "self.bridge" if custom else "self.saf_bridge"
    fields = "\n    pub hybrid_shell: artcraft_android::hybrid_shell::HybridShellState,"
    s = once(s, rf"^struct {host}\s*\{{", lambda m: m[0] + fields)
    init = (
        rf"Box::new\({host}\s*\{{"
        if custom
        else r"\bSelf\s*\{(?=\s*inner\s*,\s*app\s*,)"
    )
    s = once(s, init, lambda m: m[0] + " hybrid_shell: Default::default(),")
    if s.count("self.inner.ui(ui, _frame);") != 1:
        raise ValueError("workspace entry changed")
    if app == "filmcraft" and 'self.inner.file_dialog("file.open",' in s:
        # Current FilmCraft's file_dialog opens a picker and needs a Context.
        # A staged path belongs to the menu dispatcher, like Open Recent.
        for old, new in [
            (
                "fn open_incoming(&mut self, path:",
                "fn open_incoming(&mut self, ctx: &egui::Context, path:",
            ),
            (
                "fn poll_incoming_files(&mut self)",
                "fn poll_incoming_files(&mut self, ctx: &egui::Context)",
            ),
            ("self.poll_incoming_files();", "self.poll_incoming_files(ctx);"),
            ("self.open_incoming(&path)", "self.open_incoming(ctx, &path)"),
            (
                'self.inner.file_dialog("file.open", &serde_json::json!',
                'filmcraft_ui_egui::menus::invoke(&mut self.inner, ctx, "file.open", serde_json::json!',
            ),
        ]:
            s = once(s, re.escape(old), lambda _: new)
    start = s.index("impl eframe::App for " + host)
    prefix, body = s[:start], s[start:]
    # Keep modifier releases and text-bar input in sync, but never forward
    # modal events to the editor or the launcher's close fallback.
    raw_guard = """if self.hybrid_shell.active_modal.occludes_workspace(){
            self.ime.poll(raw);
            apply_android_modifiers(&mut self.modifiers,raw);
            let _ = hardware_keys::inject(&self.bridge,raw,&mut self.modifiers);

            return;
        }"""
    if "self.ime.poll(raw);" not in s:
        raw_guard = raw_guard.replace("self.ime.poll(raw);","")
    if "apply_android_modifiers(&mut self.modifiers, raw);" not in s:
        raw_guard = raw_guard.replace("apply_android_modifiers(&mut self.modifiers,raw);","")
    for fn, guard in [
        ("raw_input_hook", raw_guard),
        ("logic", "if self.hybrid_shell.active_modal.occludes_workspace(){return;}"),
        ("ui", "if self.hybrid_frame(ui){return;}"),
    ]:
        body = once(
            body,
            rf"^    fn {fn}\([^{{]+\)\s*\{{",
            lambda m: m[0] + "\n        " + guard,
        )
    view, actions = bindings(app)
    formats, export = EXPORT[app]
    open_file = {
        "photocraft": 'let bytes=std::fs::read(&path).map_err(|e|e.to_string())?; self.inner.open_bytes(path.file_name().and_then(|n|n.to_str()).ok_or("Invalid file name")?,&bytes)?;',
        "vectorcraft": 'vectorcraft_ui_egui::io::open_path(&mut self.inner,path.to_str().ok_or("Invalid path")?)?;',
    }.get(app, 'self.open_incoming(path.to_str().ok_or("Invalid path")?);')
    if "fn open_incoming(&mut self, ctx:" in s:
        open_file = open_file.replace("self.open_incoming(", "self.open_incoming(ctx,")
    if not custom and "fn open_incoming(" not in s:
        raise ValueError("missing Android file adapter")
    if (
        "fn hybrid_frame(" in s
        or "pub mod hybrid_shell;" in s
        or s.count("pub hybrid_shell:") != 1
    ):
        raise ValueError("unmarked hybrid code already present")
    return prefix + body + f"""
{MARK}
extern crate self as artcraft_android;
pub mod hybrid_shell;
impl {host} {{
    fn hybrid_frame(&mut self,ui:&mut egui::Ui)->bool {{
        #[allow(unused_imports)]
        use hybrid_shell::{{Capabilities,Frame,Format::*}};
        let before=self.hybrid_shell.active_modal.occludes_workspace();
        {view}
        let caps=Capabilities{{formats:&[{formats}],layers:{str(app in LAYERS).lower()},raster_options:{str(app=='vectorcraft').lower()}}};
        let frame=self.hybrid_shell.run_frame(ui,caps,||{bridge}.files_dir().ok().map(std::path::PathBuf::from),count,row);
        let Frame::Modal(action)=frame else {{return false}};
        if let Some(action)=action {{
            if let Err(error)=self.hybrid_action(ui.ctx(),action) {{
                self.hybrid_shell.error=Some(error);
            }}
        }}
        let after=self.hybrid_shell.active_modal.occludes_workspace();
        #[cfg(target_os="android")]
        if before!=after {{
            let app=&{activity};
            // SAFETY: both pointers are borrowed from this launcher's live NativeActivity.
            unsafe {{hybrid_shell::android::sync(ui.ctx(),app.vm_as_ptr().cast(),app.activity_as_ptr().cast(),after);}}
        }}
        true
    }}
    fn hybrid_action(&mut self,ctx:&egui::Context,action:hybrid_shell::ModalAction)->Result<(),String>{{
        #[allow(unused_imports)]
        use hybrid_shell::{{ActiveModal,Format::*,ModalAction::*}};
        #[allow(unused_imports)]
        use serde_json::json;
        match action {{
            Dismiss=>{{}}
            NavigateUp=>self.hybrid_shell.navigate_up(ctx),
            SelectFile(i)=>{{
                let Some(path)=self.hybrid_shell.select_file(ctx,i).map(std::path::Path::to_owned) else {{return Ok(())}};
                {open_file}
                self.hybrid_shell.set_modal(ctx,ActiveModal::None);
            }}
            TriggerExport=>{{
                #[allow(unused_variables)]
                let c=self.hybrid_shell.export_config;
                {export}
                self.hybrid_shell.set_modal(ctx,ActiveModal::None);
            }}
            _=>{{{actions}}}
        }}
        Ok(())
    }}
}}
"""


JAVA = """
    // ARTCRAFT_HYBRID_V1
    private native void hybridWake(boolean back, int top, int bottom, int left, int right);
    private boolean hybridActive;
    private final android.graphics.Rect hybridLast = new android.graphics.Rect();
    private final android.view.ViewTreeObserver.OnGlobalLayoutListener hybridListener = this::hybridMeasure;
    private void hybridMeasure() {
        if (!hybridActive) return;
        android.view.View decor = getWindow().getDecorView();
        android.view.WindowInsets w = decor.getRootWindowInsets();
        if (w == null) return;
        int top, bottom, left, right;
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            android.graphics.Insets p = w.getInsets(android.view.WindowInsets.Type.systemBars()
                | android.view.WindowInsets.Type.displayCutout() | android.view.WindowInsets.Type.ime());
            top=p.top; bottom=p.bottom; left=p.left; right=p.right;
        } else {
            top=w.getSystemWindowInsetTop(); bottom=w.getSystemWindowInsetBottom();
            left=w.getSystemWindowInsetLeft(); right=w.getSystemWindowInsetRight();
        }
        android.view.View content = decor.findViewById(android.R.id.content);
        if (content != null && content.getHeight() > 0) {
            int[] xy = new int[2];
            content.getLocationInWindow(xy);
            bottom=Math.max(0,bottom-Math.max(0,decor.getHeight()-xy[1]-content.getHeight()));
            top=Math.max(0,top-xy[1]);
        }
        if (top==hybridLast.top && bottom==hybridLast.bottom && left==hybridLast.left && right==hybridLast.right) return;
        hybridLast.set(left,top,right,bottom);
        hybridWake(false,top,bottom,left,right);
    }
    public void setHybridModal(boolean active) {
        runOnUiThread(() -> {
            if (isDestroyed() || hybridActive==active) return;
            hybridActive=active;
            android.view.ViewTreeObserver observer=getWindow().getDecorView().getViewTreeObserver();
            if (active) {
                hybridLast.set(-1,-1,-1,-1);
                observer.addOnGlobalLayoutListener(hybridListener);
                hybridMeasure();
            } else {
                observer.removeOnGlobalLayoutListener(hybridListener);
            }
        });
    }
"""

def stage():
    here=Path(__file__).parent
    base=Path('adapters/photocraft')
    rust=base/'src/lib.rs'
    java=base/'java/com/artcraft/photocraft/PhotoCraftActivity.java'
    brand=Path('source/photocraft/crates/ui-egui/src/panels/brand.rs')
    host=launcher(rust.read_text(),'photocraft')
    j=java.read_text()
    if MARK not in j:
        for name in ['pcMoveTaskToBackground','pcRouteUnconfirmedBack']:
            j=once(j,rf'private void {name}\(\)\s*\{{',lambda m:m[0]+'''
        if (hybridActive) { hybridWake(true,0,0,0,0); return; }''')
        j=j[:j.rindex('}')]+JAVA+'}\n'
    b=brand.read_text()
    if MARK not in b:
        b=once(b,r'ui.menu_button\("Appearance", \|ui\| \{',lambda m:'''// ARTCRAFT_HYBRID_V1
            if ui.add_sized([168.0,48.0],egui::Button::new("Mobile tools…")).clicked() {
                ui.ctx().data_mut(|d|d.insert_temp(egui::Id::unique("pc-hybrid-menu"),true));
                ui.close();
                ui.ctx().request_repaint();
            }
            '''+m[0])
    for path,data in [(rust,host),(java,j),(brand,b),(base/'src/hybrid_shell.rs',(here/'hybrid_shell.rs').read_text())]:
        if not path.exists() or path.read_text()!=data:
            path.write_text(data)

if __name__=='__main__':
    stage()
