use crate::renderer::HtmlBrowserViewport;
use roxmltree::Node;

#[derive(Clone, Copy)]
pub(super) struct LabelGeometry {
    pub(super) x: f32,
    pub(super) y: f32,
    pub(super) viewport: HtmlBrowserViewport,
}

pub(super) fn svg_viewport(root: Node<'_, '_>) -> Result<(f32, f32), String> {
    if let Some(view_box) = root.attribute("viewBox") {
        let values = view_box
            .split(|c: char| c.is_ascii_whitespace() || c == ',')
            .filter(|value| !value.is_empty())
            .map(str::parse::<f32>)
            .collect::<Result<Vec<_>, _>>()
            .map_err(|error| error.to_string())?;
        if let [_, _, width, height] = values.as_slice() {
            return Ok((*width, *height));
        }
        return Err("invalid Draw.io SVG viewBox".to_owned());
    }
    Ok((
        length(root.attribute("width"), 0.0, 0.0)?,
        length(root.attribute("height"), 0.0, 0.0)?,
    ))
}

pub(super) fn label_geometry(
    node: Node<'_, '_>,
    root: (f32, f32),
) -> Result<LabelGeometry, String> {
    let x = length(node.attribute("x"), root.0, 0.0)?;
    let y = length(node.attribute("y"), root.1, 0.0)?;
    let width = length(node.attribute("width"), root.0, 0.0)?;
    let height = length(node.attribute("height"), root.1, 0.0)?;
    /* WHY: viewport_dimension は正の寸法を保証し、倍率は常に1なので再検査は不要。 */
    let viewport = HtmlBrowserViewport {
        width: viewport_dimension(width)?,
        height: viewport_dimension(height)?,
        device_scale_factor: 1.0,
    };
    Ok(LabelGeometry { x, y, viewport })
}

fn viewport_dimension(value: f32) -> Result<u32, String> {
    if !value.is_finite() || value <= 0.0 || value > u32::MAX as f32 {
        return Err("invalid Draw.io foreignObject viewport".to_owned());
    }
    Ok(value.ceil() as u32)
}

fn length(value: Option<&str>, relative: f32, default: f32) -> Result<f32, String> {
    let Some(value) = value else {
        return Ok(default);
    };
    let value = value.trim();
    let parsed = if let Some(percent) = value.strip_suffix('%') {
        percent
            .parse::<f32>()
            .map(|number| number * relative / 100.0)
    } else {
        value.strip_suffix("px").unwrap_or(value).parse::<f32>()
    }
    .map_err(|error| format!("invalid Draw.io SVG length {value}: {error}"))?;
    if parsed.is_finite() {
        Ok(parsed)
    } else {
        Err("non-finite Draw.io SVG length".to_owned())
    }
}

#[cfg(test)]
#[path = "rich_label_geometry_tests.rs"]
mod tests;
