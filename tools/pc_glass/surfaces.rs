
// Only alter chrome in floating UI layers. Never restyle document primitives.
const PC_GLASS: epaint::TextureId = epaint::TextureId::User(u64::MAX-42);

fn pc_panel(rect: Rect, band: f32, alpha:u8) -> Shape {
    let mut mesh = epaint::Mesh::with_texture(PC_GLASS);
    mesh.add_rect_with_uv(rect,Rect::from_min_max(epaint::emath::pos2(band,0.0),epaint::emath::pos2(band+1.0,1.0)),
        epaint::Color32::from_white_alpha(alpha));
    Shape::mesh(mesh)
}

fn pc_style_layer(order: Order, items: &mut [ClippedShape]) {
    if !matches!(order,Order::Foreground | Order::Middle | Order::Tooltip) { return; }
    let mut surface = None;
    fn style(shape: &mut Shape, surface: &mut Option<Rect>, order:Order) {
        match shape {
            Shape::Vec(group) => for child in group { style(child,surface,order); },
            Shape::Rect(r) if r.brush.is_none() && r.blur_width == 0.0 && r.angle == 0.0 => {
                let rect = r.rect;
                let [red,green,blue,alpha] = r.fill.to_array();
                let neutral = red.max(green).max(blue)-red.min(green).min(blue)<52;
                if surface.is_none() && neutral && alpha>=154 && rect.width()>=82.0 && rect.height()>=44.0
                    && (order!=Order::Middle || r.corner_radius.nw>=3) {
                    *surface = Some(rect);
                    *shape = pc_panel(rect,if green>alpha/2 {-30.0} else {-32.0},alpha);
                } else if order==Order::Foreground && surface.is_some_and(|s| s.contains(rect.center()))
                    && rect.width()>64.0 && (16.0..=42.0).contains(&rect.height()) && alpha>18 && blue>red.saturating_add(15) {
                    r.corner_radius = 6.into();
                    r.fill = epaint::Color32::from_rgba_unmultiplied(38,145,230,126);
                }
            },
            _=>{}
        }
    }
    for item in items {style(&mut item.shape,&mut surface,order);}
}

pub(crate) fn pc_composite(items: &mut Vec<ClippedShape>,screen:Rect) {
    fn uses_glass(shape:&Shape)->bool {
        match shape {
            Shape::Mesh(m)=>m.texture_id==PC_GLASS,
            Shape::Vec(v)=>v.iter().any(uses_glass),
            _=>false,
        }
    }
    if let Some(index)=items.iter().position(|item| uses_glass(&item.shape)) {
        items.insert(index,ClippedShape{clip_rect:screen,shape:pc_panel(screen,40.0,255)});
    }
}
