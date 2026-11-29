#[path = "layout_input_frame.rs"]
mod frame;
#[path = "layout_input_geometry.rs"]
mod geometry;
#[path = "layout_input_render.rs"]
mod render;
#[path = "layout_input_values.rs"]
mod values;

#[cfg(test)]
#[path = "layout_input_native_frame_tests.rs"]
mod native_frame_tests;
#[cfg(test)]
#[path = "layout_input_native_frame_type_tests.rs"]
mod native_frame_type_tests;
#[cfg(test)]
#[path = "layout_input_tests.rs"]
mod tests;

#[cfg(test)]
fn input_geometry(
    x: f32,
    y: f32,
    width: f32,
    style: &super::style::CssStyle,
) -> geometry::InputGeometry {
    geometry::input_geometry(x, y, width, &[], style)
}

pub(super) fn is_checkbox(attributes: &[(String, String)]) -> bool {
    geometry::is_checkbox(attributes)
}

pub(super) fn uses_native_text_input_frame(attributes: &[(String, String)]) -> bool {
    !super::document::attribute(attributes, "type").is_some_and(is_non_text_input_type)
}

fn is_non_text_input_type(input_type: &str) -> bool {
    [
        "button",
        "checkbox",
        "color",
        "date",
        "datetime-local",
        "file",
        "hidden",
        "image",
        "month",
        "number",
        "radio",
        "range",
        "reset",
        "submit",
        "time",
        "week",
    ]
    .iter()
    .any(|non_text| input_type.eq_ignore_ascii_case(non_text))
}

#[cfg(test)]
pub(super) use super::style::CssStyle;
