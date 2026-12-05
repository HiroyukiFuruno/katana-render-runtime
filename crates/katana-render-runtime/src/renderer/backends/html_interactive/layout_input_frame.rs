use super::super::document::attribute;
use super::super::layout::HtmlLayoutRenderer;
use super::super::style::CssStyle;
use super::super::svg::snap_paint_coordinate;
use super::geometry::InputGeometry;

const NATIVE_INPUT_BORDER: &str = "#767676";
const NATIVE_INPUT_FILL: &str = "#ffffff";
const NATIVE_INPUT_RADIUS: f32 = 2.5;
const NATIVE_INPUT_INNER_RADIUS: f32 = 1.5;
const NATIVE_INPUT_INSET: f32 = 1.0;

pub(super) fn paint_input_frame(
    renderer: &mut HtmlLayoutRenderer,
    geometry: InputGeometry,
    style: &CssStyle,
    attributes: &[(String, String)],
    focused: bool,
    uses_native_text_frame: bool,
) {
    let legacy_focus_frame = focused && style.outline.is_none();
    if !legacy_focus_frame && should_paint_native_frame(uses_native_text_frame, attributes, style) {
        append_native_input_frame(renderer, geometry);
        renderer.paint_outline(
            geometry.x,
            geometry.y,
            geometry.width,
            geometry.height,
            style,
        );
        return;
    }
    renderer.paint_box(
        geometry.x,
        geometry.y,
        geometry.width,
        geometry.height,
        style,
    );
}

fn should_paint_native_frame(
    uses_native_text_frame: bool,
    attributes: &[(String, String)],
    style: &CssStyle,
) -> bool {
    uses_native_text_frame
        && attribute(attributes, "disabled").is_none()
        && uses_native_input_frame(style)
}

fn uses_native_input_frame(style: &CssStyle) -> bool {
    !style.appearance_none && !style.input_author_frame_override
}

fn append_native_input_frame(renderer: &mut HtmlLayoutRenderer, geometry: InputGeometry) {
    let (x, y, width, height) = native_input_geometry(renderer, geometry);
    let inner_x = x + NATIVE_INPUT_INSET;
    let inner_y = y + NATIVE_INPUT_INSET;
    let inner_width = (width - NATIVE_INPUT_INSET * 2.0).max(0.0);
    let inner_height = (height - NATIVE_INPUT_INSET * 2.0).max(0.0);
    renderer.svg.push_str(&format!(
        r#"<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{NATIVE_INPUT_RADIUS}" ry="{NATIVE_INPUT_RADIUS}" fill="{NATIVE_INPUT_BORDER}"/><rect x="{inner_x}" y="{inner_y}" width="{inner_width}" height="{inner_height}" rx="{NATIVE_INPUT_INNER_RADIUS}" ry="{NATIVE_INPUT_INNER_RADIUS}" fill="{NATIVE_INPUT_FILL}"/>"#
    ));
}

fn native_input_geometry(
    renderer: &HtmlLayoutRenderer,
    geometry: InputGeometry,
) -> (f32, f32, f32, f32) {
    let x = snap_paint_coordinate(geometry.x - renderer.scroll_x);
    let y = snap_paint_coordinate(geometry.y - renderer.scroll_y);
    let right = snap_paint_coordinate(geometry.x + geometry.width - renderer.scroll_x);
    let bottom = snap_paint_coordinate(geometry.y + geometry.height - renderer.scroll_y);
    (x, y, right - x, bottom - y)
}

#[cfg(test)]
mod tests {
    use super::{
        NATIVE_INPUT_INNER_RADIUS, NATIVE_INPUT_INSET, NATIVE_INPUT_RADIUS, uses_native_input_frame,
    };
    use crate::renderer::backends::html_interactive::style::CssStyle;

    const AUTHOR_FRAME_OVERRIDE_COUNT: usize = 5;

    #[test]
    fn native_input_frame_is_limited_to_unthemed_controls() {
        let style = CssStyle::browser_default();
        assert!(uses_native_input_frame(&style));
        for style in styled_control_variants() {
            assert!(!uses_native_input_frame(&style));
        }
        let mut parsed_radius = CssStyle::from_element(
            "input",
            &[("style".to_string(), "border-radius:0".to_string())],
            &style,
        );
        assert!(parsed_radius.explicit_border_radius);
        parsed_radius.apply_input_frame_author_override(Some("border-radius:0"));
        assert!(!uses_native_input_frame(&parsed_radius));
    }

    #[test]
    fn native_input_frame_uses_the_measured_inset_corner_pair() {
        const { assert!(NATIVE_INPUT_RADIUS > NATIVE_INPUT_INNER_RADIUS) };
        assert_eq!(
            NATIVE_INPUT_RADIUS - NATIVE_INPUT_INNER_RADIUS,
            NATIVE_INPUT_INSET
        );
    }

    fn styled_control_variants() -> [CssStyle; AUTHOR_FRAME_OVERRIDE_COUNT] {
        let mut background = CssStyle::browser_default();
        background.input_author_frame_override = true;
        let mut border = CssStyle::browser_default();
        border.input_author_frame_override = true;
        let mut padding = CssStyle::browser_default();
        padding.input_author_frame_override = true;
        let mut appearance = CssStyle::browser_default();
        appearance.appearance_none = true;
        let mut radius = CssStyle::browser_default();
        radius.input_author_frame_override = true;
        [background, border, padding, appearance, radius]
    }
}
