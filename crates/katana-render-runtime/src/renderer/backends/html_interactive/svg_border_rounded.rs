use super::super::super::style::CssStyle;
use super::super::escape_xml;
use crate::renderer::backends::html_interactive::constants::BORDER_RADIUS_CORNER_COUNT;

#[path = "svg_border_paths.rs"]
mod paths;

pub(super) fn rounded_edge_colors(style: &CssStyle) -> Option<[&str; BORDER_RADIUS_CORNER_COUNT]> {
    let [top, right, bottom, left] = [
        style.border_top_color(),
        style.border_right_color(),
        style.border_bottom_color(),
        style.border_left_color(),
    ];
    Some([top?, right?, bottom?, left?])
}

pub(super) fn append_rounded_border_edges(
    svg: &mut String,
    x: f32,
    y: f32,
    width: f32,
    height: f32,
    style: &CssStyle,
    colors: [&str; BORDER_RADIUS_CORNER_COUNT],
) {
    let geometry = rounded_border_dimensions(x, y, width, height, style);
    for (index, color) in colors.into_iter().enumerate() {
        if geometry.widths[index] <= 0.0 {
            continue;
        }
        let path = paths::rounded_border_edge_path(index, &geometry);
        svg.push_str(&format!(
            r#"<path d="{path}" fill="{}" fill-rule="evenodd" clip-rule="evenodd"/>"#,
            escape_xml(color)
        ));
    }
}

struct RoundedBorderGeometry {
    x: f32,
    y: f32,
    width: f32,
    height: f32,
    left: f32,
    right: f32,
    top: f32,
    bottom: f32,
    outer: [(f32, f32); BORDER_RADIUS_CORNER_COUNT],
    inner: [(f32, f32); BORDER_RADIUS_CORNER_COUNT],
    widths: [f32; BORDER_RADIUS_CORNER_COUNT],
}

fn rounded_border_dimensions(
    x: f32,
    y: f32,
    width: f32,
    height: f32,
    style: &CssStyle,
) -> RoundedBorderGeometry {
    let outer_radius = style.resolved_border_radius(width, height);
    let left = style.border_left_width();
    let right = style.border_right_width();
    let top = style.border_top_width();
    let bottom = style.border_bottom_width();
    let inner = inner_border_radii(style, width, height, left, right, top, bottom);
    RoundedBorderGeometry {
        x,
        y,
        width,
        height,
        left,
        right,
        top,
        bottom,
        outer: [outer_radius; BORDER_RADIUS_CORNER_COUNT],
        inner,
        widths: [top, right, bottom, left],
    }
}

fn inner_border_radii(
    style: &CssStyle,
    width: f32,
    height: f32,
    left: f32,
    right: f32,
    top: f32,
    bottom: f32,
) -> [(f32, f32); BORDER_RADIUS_CORNER_COUNT] {
    let inner_width = (width - left - right).max(0.0);
    let inner_height = (height - top - bottom).max(0.0);
    style
        .resolved_inner_border_radii(width, height)
        .map(|(rx, ry)| (rx.min(inner_width / 2.0), ry.min(inner_height / 2.0)))
}

#[cfg(test)]
mod tests {
    use super::{CssStyle, append_rounded_border_edges, rounded_edge_colors};

    #[test]
    fn rounded_edges_emit_one_path_per_colored_border_side() -> Result<(), &'static str> {
        let mut style = CssStyle::browser_default();
        style.apply("border", "2px solid red");
        style.apply("border-radius", "4px");
        let mut svg = String::new();

        let colors = rounded_edge_colors(&style).ok_or("missing rounded edge colors")?;
        append_rounded_border_edges(&mut svg, 0.0, 0.0, 40.0, 20.0, &style, colors);

        assert_eq!(svg.matches("<path ").count(), 4);
        assert!(svg.contains("fill=\"red\""));
        Ok(())
    }

    #[test]
    fn zero_width_borders_do_not_emit_rounded_edge_paths() -> Result<(), &'static str> {
        let mut style = CssStyle::browser_default();
        let mut svg = String::new();

        assert!(rounded_edge_colors(&style).is_none());
        style.apply("border", "0px solid red");
        let colors = rounded_edge_colors(&style).ok_or("missing rounded edge colors")?;
        append_rounded_border_edges(&mut svg, 0.0, 0.0, 40.0, 20.0, &style, colors);

        assert!(svg.is_empty());
        Ok(())
    }
}
