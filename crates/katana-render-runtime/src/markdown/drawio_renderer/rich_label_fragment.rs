use super::rich_label_geometry::LabelGeometry;
use crate::markdown::svg_rasterize::{SvgRasterizeOps, escape_xml_attribute};
use crate::renderer::StaticHtmlFragmentRenderer;
use roxmltree::{Document, Node};

pub(super) fn render_label_fragment(
    source: &str,
    node: Node<'_, '_>,
    geometry: LabelGeometry,
    sequence: usize,
) -> Result<String, String> {
    let html = node
        .children()
        .map(|child| &source[child.range()])
        .collect::<String>();
    let document =
        format!(r#"<!doctype html><html><body style="margin:0;padding:0;">{html}</body></html>"#);
    let svg = SvgRasterizeOps::portable_html_font_names(StaticHtmlFragmentRenderer::render(
        &document,
        geometry.viewport,
    )?)?;
    let fragment = uniquely_scoped_fragment(&svg, sequence)?;
    Ok(format!(
        "<g xmlns=\"http://www.w3.org/2000/svg\" xml:space=\"preserve\" data-katana-native-rich-label=\"true\"{}>{fragment}</g>",
        placement_attributes(node, geometry)
    ))
}

fn uniquely_scoped_fragment(svg: &str, sequence: usize) -> Result<String, String> {
    let parsed = Document::parse(svg).map_err(|error| error.to_string())?;
    let root = parsed.root_element();
    let mut content: String = root.children().map(|child| &svg[child.range()]).collect();
    for id in root.descendants().filter_map(|node| node.attribute("id")) {
        let scoped = format!("krr-drawio-label-{sequence}-{id}");
        content = content.replace(&format!("id=\"{id}\""), &format!("id=\"{scoped}\""));
        content = content.replace(&format!("url(#{id})"), &format!("url(#{scoped})"));
        content = content.replace(&format!("href=\"#{id}\""), &format!("href=\"#{scoped}\""));
    }
    Ok(content)
}

fn placement_attributes(node: Node<'_, '_>, geometry: LabelGeometry) -> String {
    let transform = node.attribute("transform").unwrap_or("");
    let mut attrs = format!(
        " transform=\"{} translate({} {})\"",
        escape_xml_attribute(transform),
        geometry.x,
        geometry.y
    );
    for name in ["opacity", "clip-path", "mask", "filter", "style"] {
        if let Some(value) = node.attribute(name) {
            attrs.push_str(&format!(" {name}=\"{}\"", escape_xml_attribute(value)));
        }
    }
    attrs
}
