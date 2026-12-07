use super::{
    GeneratedClipProvenance, GeneratedHtmlTextProvenance, RasterizedSvg, SvgRasterizeError,
    SvgRasterizeOps, rasterizer_options,
};

impl SvgRasterizeOps {
    pub(crate) fn portable_html_font_names(svg: String) -> Result<String, String> {
        #[cfg(target_os = "macos")]
        return portable_font_names(svg);
        #[cfg(not(target_os = "macos"))]
        Ok(svg)
    }

    pub fn rasterize_svg(svg_text: &str, scale: f32) -> Result<RasterizedSvg, SvgRasterizeError> {
        if is_drawio_text_svg(svg_text) {
            /* WHY: Draw.ioの指定書体と多言語グリフは既存のHTML書体解決で処理する。 */
            return Self::rasterize_html_svg_with_text_provenance(
                svg_text,
                scale,
                &GeneratedClipProvenance::default(),
                &GeneratedHtmlTextProvenance::default(),
            );
        }
        if let Some(markup) = embedded_drawio_text_markup(svg_text) {
            return Self::rasterize_with_options(
                svg_text,
                scale,
                &super::font::html_rasterizer_options(&markup),
            );
        }
        Self::rasterize_with_options(svg_text, scale, &rasterizer_options())
    }
}

#[cfg(target_os = "macos")]
fn portable_font_names(mut svg: String) -> Result<String, String> {
    let document = roxmltree::Document::parse(&svg).map_err(|error| error.to_string())?;
    let edits = document
        .descendants()
        .filter_map(|node| node.attribute_node("font-family"))
        .map(|attribute| {
            super::native_html_faces::portable_font_family(attribute.value()).map(|family| {
                family.map(|family| {
                    (
                        attribute.range_value(),
                        super::escape_xml_attribute(&format!("\"{family}\"")),
                    )
                })
            })
        })
        .collect::<Result<Vec<_>, _>>()?;
    for (range, replacement) in edits.into_iter().flatten().rev() {
        svg.replace_range(range, &replacement);
    }
    Ok(svg)
}

fn is_drawio_text_svg(svg_text: &str) -> bool {
    svg_text.contains("aria-roledescription=\"drawio\"")
        && svg_text.contains("<text")
        && roxmltree::Document::parse(svg_text).is_ok_and(|document| {
            document.root_element().attribute("aria-roledescription") == Some("drawio")
        })
}

fn embedded_drawio_text_markup(svg_text: &str) -> Option<String> {
    if !svg_text.contains("aria-roledescription=\"drawio\"")
        || !svg_text.contains("data:image/svg+xml")
    {
        return None;
    }
    let document = roxmltree::Document::parse(svg_text).ok()?;
    if document.root_element().attribute("aria-roledescription") != Some("drawio") {
        return None;
    }
    let mut markup = String::new();
    for node in document
        .descendants()
        .filter(|node| node.has_tag_name("image"))
    {
        if let Some(text) = embedded_text_svg(node) {
            markup.push_str(&text);
        }
    }
    (!markup.is_empty()).then_some(markup)
}

fn embedded_text_svg(node: roxmltree::Node<'_, '_>) -> Option<String> {
    let href = node
        .attribute("href")
        .or_else(|| node.attribute(("http://www.w3.org/1999/xlink", "href")))?;
    let url = data_url::DataUrl::process(href).ok()?;
    if !url.mime_type().matches("image", "svg+xml") {
        return None;
    }
    let (bytes, _) = url.decode_to_vec().ok()?;
    let svg = String::from_utf8(bytes).ok()?;
    let document = roxmltree::Document::parse(&svg).ok()?;
    (document.root_element().has_tag_name("svg")
        && document.descendants().any(|node| node.has_tag_name("text")))
    .then_some(svg)
}

#[cfg(test)]
#[path = "svg_rasterize_diagram_tests.rs"]
mod tests;
