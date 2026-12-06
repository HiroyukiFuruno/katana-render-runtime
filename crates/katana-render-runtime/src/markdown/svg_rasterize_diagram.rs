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
mod tests {
    use super::{embedded_drawio_text_markup, is_drawio_text_svg};
    use crate::markdown::svg_rasterize::SvgRasterizeOps;
    use base64::{Engine, engine::general_purpose::STANDARD};

    #[test]
    fn selects_only_drawio_root_with_text() {
        assert!(is_drawio_text_svg(
            r#"<svg aria-roledescription="drawio"><text>日本語</text></svg>"#
        ));
        assert!(!is_drawio_text_svg(
            r#"<svg><g aria-roledescription="drawio"><text>日本語</text></g></svg>"#
        ));
        assert!(!is_drawio_text_svg(
            r#"<svg aria-roledescription="drawio"><rect/></svg>"#
        ));
        assert!(!is_drawio_text_svg(
            r#"<svg aria-roledescription="drawio"><text>"#
        ));
    }

    #[test]
    fn embedded_text_detection_checks_document_and_image_types() {
        let nested = STANDARD.encode("<svg><text>hello</text></svg>");
        let image = format!(r#"<image xlink:href="data:image/svg+xml;base64,{nested}"/>"#);
        let wrap = |role: &str, image: &str| {
            format!(
                r#"<svg xmlns:xlink="http://www.w3.org/1999/xlink" aria-roledescription="{role}">{image}</svg>"#
            )
        };
        assert!(embedded_drawio_text_markup(&wrap("drawio", &image)).is_some());
        let nested_role = format!(r#"<g aria-roledescription="drawio">{image}</g>"#);
        assert!(embedded_drawio_text_markup(&wrap("other", &nested_role)).is_none());
        let raster = r#"<image href="data:image/png;base64,YQ==" data-hint="data:image/svg+xml"/>"#;
        assert!(embedded_drawio_text_markup(&wrap("drawio", raster)).is_none());
        let missing_href = r#"<image data-hint="data:image/svg+xml"/>"#;
        assert!(embedded_drawio_text_markup(&wrap("drawio", missing_href)).is_none());
        for payload in ["%%%", "/w==", "PG5vdC14bWw+", "PHN2Zz48cmVjdC8+PC9zdmc+"] {
            let invalid = format!(r#"<image href="data:image/svg+xml;base64,{payload}"/>"#);
            assert!(embedded_drawio_text_markup(&wrap("drawio", &invalid)).is_none());
        }
        assert!(
            embedded_drawio_text_markup(
                "<svg aria-roledescription=\"drawio\"><image href=\"data:image/svg+xml"
            )
            .is_none()
        );
    }

    #[cfg(target_os = "macos")]
    #[test]
    fn portable_names_reject_unknown_internal_aliases() {
        let normal = r#"<svg><text font-family="sans-serif">x</text></svg>"#;
        assert_eq!(
            super::portable_font_names(normal.to_owned()).as_deref(),
            Ok(normal)
        );
        let missing = r#"<svg><text font-family="__krr_native_html_face_missing">x</text></svg>"#;
        assert!(super::portable_font_names(missing.to_owned()).is_err());
    }

    #[test]
    fn embedded_drawio_text_preserves_bold_font() -> Result<(), Box<dyn std::error::Error>> {
        let bold = embedded_text_document("bold");
        let regular = embedded_text_document("normal");
        assert!(embedded_drawio_text_markup(&bold).is_some());
        let bold = SvgRasterizeOps::rasterize_svg(&bold, 1.0)?;
        let regular = SvgRasterizeOps::rasterize_svg(&regular, 1.0)?;
        let opacity = |image: &super::RasterizedSvg| {
            image
                .rgba
                .as_chunks::<4>()
                .0
                .iter()
                .map(|pixel| u64::from(pixel[3]))
                .sum::<u64>()
        };
        assert!(
            opacity(&bold) > opacity(&regular),
            "embedded bold face must paint more ink"
        );
        Ok(())
    }

    fn embedded_text_document(weight: &str) -> String {
        let svg = format!(
            r#"<svg xmlns="http://www.w3.org/2000/svg" width="160" height="40"><text x="1" y="30" font-family="sans-serif" font-size="24" font-weight="{weight}">Bold text</text></svg>"#
        );
        let encoded = STANDARD.encode(svg);
        format!(
            r#"<svg xmlns="http://www.w3.org/2000/svg" aria-roledescription="drawio" width="160" height="40"><image width="160" height="40" href="data:image/svg+xml;base64,{encoded}"/></svg>"#
        )
    }
}
