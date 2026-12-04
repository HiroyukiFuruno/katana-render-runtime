use super::super::types::LayoutResult;
use super::{HtmlInteractiveSession, select_box, select_node_id};

const SELECT_ARROW_LEFT_INSET: f32 = 11.0;
const SELECT_ARROW_HEIGHT: f32 = 4.0;
const SELECT_ARROW_HALF_WIDTH: f32 = 4.0;
const SELECT_ARROW_TOP_ADJUSTMENT: f32 = 0.5;
const EXPECTED_SELECT_ARROW_COLORS: [(&str, &str); 11] = [
    ("native", "#000000"),
    ("background", "#000000"),
    ("border", "#000000"),
    ("disabled", "#808080"),
    ("disabled-color", "#123456"),
    ("color-cascade", "#123456"),
    ("disabled-color-cascade", "#123456"),
    ("invalid", "#000000"),
    ("side-width", "#000000"),
    ("background-cascade", "#000000"),
    ("url-fallback", "#000000"),
];

pub(super) fn assert_select_arrow_colors(
    session: &mut HtmlInteractiveSession,
    layout: &LayoutResult,
) -> Result<(), String> {
    let arrow_count = layout
        .svg
        .matches(r##"l 4 4 l 4 -4" fill="none" stroke=""##)
        .count();
    if arrow_count != EXPECTED_SELECT_ARROW_COLORS.len() {
        return Err(format!(
            "expected {} select arrows, got {arrow_count}",
            EXPECTED_SELECT_ARROW_COLORS.len()
        ));
    }
    for (id, color) in EXPECTED_SELECT_ARROW_COLORS {
        let node_id = select_node_id(session, id)?;
        let element = select_box(&layout.element_boxes, node_id, id)?;
        let path = select_arrow_path(element.x, element.y, element.width, element.height, color);
        if !layout.svg.contains(&path) {
            return Err(format!("{id} arrow path or color is missing: {path}"));
        }
    }
    Ok(())
}

fn select_arrow_path(x: f32, y: f32, width: f32, height: f32, color: &str) -> String {
    let arrow_x = x + width - SELECT_ARROW_LEFT_INSET;
    let arrow_y = y + (height - SELECT_ARROW_HEIGHT) / 2.0 - SELECT_ARROW_TOP_ADJUSTMENT;
    format!(
        r##"M {arrow_x} {arrow_y} l {SELECT_ARROW_HALF_WIDTH} {SELECT_ARROW_HEIGHT} l {SELECT_ARROW_HALF_WIDTH} -{SELECT_ARROW_HEIGHT}" fill="none" stroke="{color}" stroke-width="2"/>"##
    )
}
