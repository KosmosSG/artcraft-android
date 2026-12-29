// Only the visible layer rows own this gesture. The panel header, footer,
// popups, brush picker and document keep their usual input paths.
#[path="panel_policy.rs"] pub mod policy;
use egui::{Event, Pos2, PointerButton, TouchPhase, RawInput, MouseWheelSource, MouseWheelUnit};

pub fn hit(ctx: &egui::Context, p: Pos2) -> bool {
    panel_hit(ctx,p,"pc-android-layer-rows")
}

pub fn scroll_hit(ctx:&egui::Context, p:Pos2) -> bool {
    target(ctx,p).is_some()
}

fn target(ctx:&egui::Context,p:Pos2)->Option<(&'static str,egui::Rect)> {
    for name in ["pc-android-layer-rows","pc-android-properties","pc-r1-history","pc-r1-actions","pc-r1-channels","pc-r1-paths","pc-r1-layerComps","pc-r1-swatches","pc-r1-brushes","pc-r1-brushSettings","pc-r1-patterns","pc-r1-gradients","pc-r1-toolPresets","pc-r1-adjustments"] {
        if panel_hit(ctx,p,name) {
            return ctx.data(|d|d.get_temp::<(u64,egui::Rect,egui::LayerId)>(egui::Id::new(name))).map(|(_,r,_)|(name,r));
        }
    }
    // Body registrations exclude the tab strip, footer and fixed controls.
    // Resolve these against the complete group under the pointer. The
    // active Properties viewport receives vertical input even on its tabs.
    let frame = ctx.cumulative_frame_nr();
    let group = ctx.data(|d| {
        let (f,groups) = d.get_temp::<(u64,std::sync::Arc<Vec<(String,egui::Rect)>>)>(egui::Id::new("pc-r2-dock-groups"))?;
        if frame.saturating_sub(f)>1 { return None; }
        groups.iter().rev().find(|(_,r)|r.contains(p)).map(|(n,r)|(n=="properties",*r))
    })?;
    if ctx.layer_id_at(p).is_some_and(|top|top.order>=egui::Order::Foreground) {return None;}
    let key = if group.0 {"pc-android-properties"} else {"pc-r2-dock-chrome"};
    Some((key,group.1))
}

fn panel_hit(ctx:&egui::Context, p:Pos2, panel:&'static str) -> bool {
    let key = egui::Id::new(panel);
    let area = ctx.data(|d| d.get_temp::<(u64, egui::Rect, egui::LayerId)>(key));
    area.is_some_and(|(frame, rect, layer)| {
        ctx.cumulative_frame_nr().saturating_sub(frame) <= 1
            && rect.contains(p) && ctx.layer_id_at(p).is_none_or(|top| top == layer || top.order < layer.order)
    })
}

#[derive(Default)]
struct Input {
    fingers: Vec<((u64,u64),Pos2)>,
    origin: Option<Pos2>,
    scrolling: bool,
    dragging: bool,
}
thread_local! { static INPUT: std::cell::RefCell<Input> = Default::default(); }

pub fn route(ctx: &egui::Context, raw: &mut RawInput) {
    INPUT.with(|cell| cell.borrow_mut().route(ctx,raw))
}

impl Input {
    fn route(&mut self, ctx: &egui::Context, raw: &mut RawInput) {
        if !raw.focused || raw.events.iter().any(|e| matches!(e,Event::WindowFocused(false))) {
            *self = Self::default();
            return;
        }
        let menu = photocraft_ui_egui::menus::pc_menu_active(ctx);
        let pointer = raw.events.iter().rev().find_map(|e| match e {
            Event::PointerMoved(p) => Some(*p), _ => None,
        }).or_else(||ctx.pointer_hover_pos());
        let wheel = raw.events.iter().any(|e| matches!(e,Event::MouseWheel{modifiers,..} if !modifiers.any()));
        let new_touch = !menu && raw.events.iter().any(|e|
            matches!(e, Event::Touch{phase:TouchPhase::Start,pos,..} if hit(ctx,*pos)));
        if self.fingers.is_empty() && !new_touch {
            if !menu && wheel && pointer.is_some_and(|p|scroll_hit(ctx,p)) && !ctx.input(|i|i.pointer.primary_down()) {
                // Some trackpads emulate a press in the wheel packet.
                raw.events.retain(|e| !matches!(e,Event::PointerButton{button:PointerButton::Primary,..}));
            }
            return;
        }
        let mut out = Vec::new();
        let modifiers = ctx.input(|i|i.modifiers);
        let button = |pos,pressed| Event::PointerButton{pos,button:PointerButton::Primary,pressed,modifiers};
        // Android also synthesizes a pointer stream for the first contact.
        // Only emit a press once we know it is a tap or a one-finger drag.
        for event in raw.events.drain(..) {
            match event {
                Event::PointerMoved(_) | Event::PointerGone |
                Event::PointerButton{button:PointerButton::Primary,..} => (),
                Event::Touch{device_id,id,phase,pos,..} => {
                    let key=(device_id.0,id.0);
                    if phase == TouchPhase::Start {
                        self.fingers.retain(|(k,_)| *k!=key);
                        if self.fingers.is_empty() {
                            self.origin=Some(pos);
                            self.scrolling=wheel;
                            self.dragging=false;
                        } else if !self.dragging {
                            self.scrolling=true;
                        }
                        self.fingers.push((key,pos));
                        continue;
                    }
                    let Some(index)=self.fingers.iter().position(|(k,_)|*k==key) else {
                        out.push(event); continue;
                    };
                    let start=self.origin.unwrap_or(pos);
                    let previous=self.fingers[index].1;
                    self.fingers[index].1=pos;
                    self.scrolling |= wheel && !self.dragging;
                    if phase == TouchPhase::Move {
                        if self.scrolling {
                            if self.fingers.len()==2 && !wheel {
                                let dy=(pos.y-previous.y)*0.5;
                                if dy.is_finite() && dy.abs()>0.01 {
                                    out.push(Event::PointerMoved(start));
                                    out.push(Event::MouseWheel{
                                        unit:MouseWheelUnit::Point,delta:egui::vec2(0.0,dy),
                                        phase:TouchPhase::Move,modifiers:egui::Modifiers::NONE,
                                        source:MouseWheelSource::Trackpad,
                                    });
                                }
                            }
                        } else if index==0 && (self.dragging || pos.distance(start)>7.0) {
                            if !self.dragging {
                                out.push(Event::PointerMoved(start));
                                out.push(button(start,true));
                                self.dragging=true;
                            }
                            out.push(Event::PointerMoved(pos));
                        }
                    } else if matches!(phase,TouchPhase::End|TouchPhase::Cancel) {
                        self.fingers.remove(index);
                        if index==0 && !self.scrolling {
                            if self.dragging {
                                out.push(button(if phase==TouchPhase::Cancel {start} else {pos},false));
                            } else if phase==TouchPhase::End && pos.distance(start)<=7.0 {
                                out.push(Event::PointerMoved(start));
                                out.push(button(start,true));
                                out.push(button(start,false));
                            }
                            self.scrolling=true;
                            self.dragging=false;
                        }
                        if self.fingers.is_empty() {
                            out.push(Event::PointerGone);
                            *self=Self::default();
                        }
                    }
                }
                other => out.push(other),
            }
        }
        raw.events=out;
        if !raw.events.is_empty() { ctx.request_repaint(); }
    }
}

// A wheel packet over the list must never reach the document's independent
// pan/zoom handling. Keep the vertical component for the list service alone.
pub fn isolate(ctx: &egui::Context, raw: &mut RawInput) {
    if !raw.focused || photocraft_ui_egui::menus::pc_menu_active(ctx) { return; }
    let current = raw.events.iter().rev().find_map(|e| match e {
        Event::PointerMoved(p) => Some(*p), _ => None,
    });
    let Some(at) = current.or_else(||ctx.pointer_hover_pos()).filter(|p|scroll_hit(ctx,*p)) else { return };
    if raw.events.iter().any(|e|matches!(e,Event::MouseWheel{modifiers,..} if modifiers.any())) {return;}
    let Some((name,panel))=target(ctx,at) else {return};
    let mut y = 0.0_f32;
    let mut consumed = false;
    let page = panel.height();
    raw.events.retain(|e| match e {
        Event::MouseWheel {delta, unit, modifiers, ..} if !modifiers.any() => {
            let scale = match unit {
                MouseWheelUnit::Line => 42.0,
                MouseWheelUnit::Page => page,
                MouseWheelUnit::Point => 1.0,
            };
            if delta.y.is_finite() { y += delta.y * scale; }
            consumed = true;
            false
        }
        Event::Zoom(_) => false,
        _ => true,
    });
    if name=="pc-android-properties" {
        // Apply short, bounded smoothing only inside the Properties inspector.
        let frame = ctx.cumulative_frame_nr();
        let key = egui::Id::new("pc-properties-remainder");
        let previous = ctx.data(|d| d.get_temp::<(u64,Pos2,f32)>(key));
        let tail = previous.filter(|(f,p,_)| frame == f.saturating_add(1)
            && p.distance(at) < 12.0).map_or(0.0,|v|v.2);
        let carry = if y * tail < 0.0 {0.0} else {tail};
        if y.is_finite() && (consumed || carry.abs() > 0.01) {
            let (step,left)=policy::smooth(y,carry);
            y=step;
            ctx.data_mut(|d| d.insert_temp(key,(frame,at,left)));
            consumed = true;
        }
    }
    if consumed {
        let frame = ctx.cumulative_frame_nr();
        let key = egui::Id::new("pc-exclusive-layer-wheel");
        ctx.data_mut(|d| d.insert_temp(key,(frame,at,y,panel,egui::Id::new(name))));
        ctx.request_repaint();
    }
}

// Android can send the contacts' centroid separately from the desktop cursor.
// Remember a stationary cursor through PointerGone, and pin a wheel burst
// before any native sample can enqueue a document view transform.
#[derive(Default)]
struct Inspector {
    cursor: Option<Pos2>,
    burst: Option<(std::time::Instant,Pos2,egui::Id)>,
}
thread_local! { static PANEL: std::cell::RefCell<Inspector> = Default::default(); }

pub fn inspector(ctx:&egui::Context, raw:&RawInput, blocked:bool, packet:bool) -> Option<Pos2> {
    PANEL.with(|cell| {
        let mut state = cell.borrow_mut();
        if blocked || !raw.focused || raw.events.iter().any(|e|matches!(e,Event::WindowFocused(false))) {
            *state = Inspector::default();
            return None;
        }
        let moved = raw.events.iter().rev().find_map(|e| match e {
            Event::PointerMoved(p) => Some(*p), _ => None
        });
        let touch = raw.events.iter().any(|e|matches!(e,Event::Touch{..}));
        let press = raw.events.iter().any(|e|matches!(e,Event::PointerButton{pressed:true,..}));
        let over = |p: &Pos2| scroll_hit(ctx,*p);
        if press && !packet {
            state.burst = None;
            state.cursor = moved;
            return None;
        }
        if let Some((when,p,key)) = state.burst {
            if policy::keep_burst(when.elapsed().as_millis(),packet,moved.is_some(),touch,target(ctx,p).is_some_and(|(n,_)|egui::Id::new(n)==key)) {
                return Some(p);
            }
            state.burst = None;
        }
        let parked = state.cursor.or_else(||ctx.pointer_hover_pos());
        if !touch && (!packet || moved.is_some_and(|p|over(&p)) || !parked.as_ref().is_some_and(over)) {
            state.cursor = moved.or(parked);
        }
        state.cursor.or(parked).filter(over).or_else(||ctx.pointer_hover_pos().filter(over).filter(|_|packet))
    })
}

pub fn capture(ctx:&egui::Context,at:Pos2, raw:&mut RawInput, fallback:f32) {
    let Some((name,_))=target(ctx,at) else {return};
    PANEL.with(|cell| cell.borrow_mut().burst = Some((std::time::Instant::now(),at,egui::Id::new(name))));
    // Multiple Android paths may deliver the same motion. Keep winit first.
    raw.events.retain(|e| !matches!(e,Event::Zoom(_) | Event::PointerGone));
    raw.events.push(Event::PointerMoved(at));
    if !raw.events.iter().any(|e|matches!(e,Event::MouseWheel{..})) {
        raw.events.push(Event::MouseWheel {
            unit: MouseWheelUnit::Point, delta: egui::vec2(0.0,fallback),
            phase: TouchPhase::Move, modifiers: egui::Modifiers::NONE,
            source: MouseWheelSource::Trackpad,
        });
    }
}

pub fn owns_frame(ctx:&egui::Context) -> bool {
    let frame = ctx.cumulative_frame_nr();
    ctx.data(|d|d.get_temp::<(u64,Pos2,f32,egui::Rect,egui::Id)>(egui::Id::new("pc-exclusive-layer-wheel")))
        .is_some_and(|(f,_,_,_,_)| f==frame)
}
