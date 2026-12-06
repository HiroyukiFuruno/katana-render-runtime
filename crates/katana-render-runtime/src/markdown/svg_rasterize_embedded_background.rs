use super::escape_xml_attribute;
use cssparser::Parser;
use cssparser_color::Color;
use resvg::usvg;
use std::sync::Arc;

pub(super) fn image_resolver() -> usvg::ImageHrefResolver<'static> {
    let default = usvg::ImageHrefResolver::default_data_resolver();
    usvg::ImageHrefResolver {
        resolve_data: Box::new(move |mime, data, options| {
            let data = if mime == "image/svg+xml" {
                embedded_background(&data).map_or(data, Arc::new)
            } else {
                data
            };
            default(mime, data, options)
        }),
        ..usvg::ImageHrefResolver::default()
    }
}

fn embedded_background(data: &[u8]) -> Option<Vec<u8>> {
    let svg = std::str::from_utf8(data).ok()?;
    let document = roxmltree::Document::parse(svg).ok()?;
    let root = document.root_element();
    if root.tag_name().name() != "svg" {
        return None;
    }
    let color = solid_background(root.attribute("style")?)?;
    let rect = background_rect(root, &color);
    let mut output = svg.to_owned();
    if let Some(first) = root.first_child() {
        output.insert_str(first.range().start, &rect);
    } else {
        let range = root.range();
        if svg[range.clone()].ends_with("/>") {
            let name: String = svg[range.start + 1..range.end]
                .chars()
                .take_while(|c| !c.is_ascii_whitespace() && *c != '/' && *c != '>')
                .collect();
            output.replace_range(range.end - 2..range.end, &format!(">{rect}</{name}>"));
        } else {
            let closing = svg[range.clone()].rfind("</")?;
            output.insert_str(range.start + closing, &rect);
        }
    }
    Some(output.into_bytes())
}

fn solid_background(style: &str) -> Option<String> {
    let mut background = None;
    let mut important = false;
    for declaration in simplecss::DeclarationTokenizer::from(style) {
        if declaration.name.eq_ignore_ascii_case("background")
            || declaration.name.eq_ignore_ascii_case("background-color")
        {
            if important && !declaration.important {
                continue;
            }
            let value = declaration.value.trim();
            let mut parser = Parser::new(value);
            let valid = Color::parse(&mut parser).is_ok() && parser.expect_exhausted().is_ok();
            if valid || declaration.name.eq_ignore_ascii_case("background") {
                background =
                    (valid && !value.eq_ignore_ascii_case("transparent")).then(|| value.to_owned());
                important = declaration.important;
            }
        }
    }
    background
}

fn background_rect(root: roxmltree::Node<'_, '_>, color: &str) -> String {
    let color = escape_xml_attribute(color);
    if let Some(viewbox) = root
        .attribute("viewBox")
        .and_then(|value| value.parse::<svgtypes::ViewBox>().ok())
    {
        return format!(
            r#"<rect xmlns="http://www.w3.org/2000/svg" x="{}" y="{}" width="{}" height="{}" fill="{color}"/>"#,
            viewbox.x, viewbox.y, viewbox.w, viewbox.h
        );
    }
    format!(
        r#"<rect xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" fill="{color}"/>"#
    )
}

#[cfg(test)]
mod tests {
    use super::{embedded_background, solid_background};
    use crate::markdown::svg_rasterize::SvgRasterizeOps;
    use base64::{Engine, engine::general_purpose::STANDARD};

    #[test]
    fn embedded_svg_background_is_painted_in_native_image() -> Result<(), Box<dyn std::error::Error>>
    {
        let inner = r##"<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 10 10" style="background:#fff"><rect x="2" y="2" width="2" height="2" fill="#000"/></svg>"##;
        let source = format!(
            r#"<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><image width="10" height="10" href="data:image/svg+xml;base64,{}"/></svg>"#,
            STANDARD.encode(inner)
        );
        let image = SvgRasterizeOps::rasterize_svg(&source, 1.0)?;
        assert_eq!(&image.rgba[..4], &[255, 255, 255, 255]);
        assert_eq!(
            &image.rgba[(2 * 10 + 2) * 4..(2 * 10 + 2) * 4 + 4],
            &[0, 0, 0, 255]
        );
        Ok(())
    }

    #[test]
    fn transparent_and_non_color_backgrounds_remain_unchanged() {
        for style in [
            "background:transparent",
            "background:url(example.png)",
            "background:#fff;background-color:transparent",
        ] {
            let source = format!(r#"<svg xmlns="http://www.w3.org/2000/svg" style="{style}"/>"#);
            assert!(embedded_background(source.as_bytes()).is_none());
        }
    }

    #[test]
    fn background_cascade_preserves_important_and_ignores_invalid_color() {
        assert_eq!(
            solid_background("background:red !important;background-color:blue"),
            Some("red".to_owned())
        );
        assert_eq!(
            solid_background("background:red;background-color:not-a-color"),
            Some("red".to_owned())
        );
        assert_eq!(solid_background("background:red;background:url(x)"), None);
    }

    #[test]
    fn rejects_invalid_markup_and_non_svg_roots() {
        for input in [
            b"\xff".as_slice(),
            b"<svg",
            b"<html style='background:red'/>",
        ] {
            assert!(embedded_background(input).is_none());
        }
    }

    #[test]
    fn nonempty_and_empty_svg_receive_background_first() -> Result<(), String> {
        for source in [
            "<svg style='background:red'>\n<circle r='1'/></svg>",
            "<svg style='background:red'></svg>",
            "<svg style='background:red'/>",
        ] {
            let output = embedded_background(source.as_bytes()).ok_or("background missing")?;
            let xml = std::str::from_utf8(&output).map_err(|error| error.to_string())?;
            let document = roxmltree::Document::parse(xml).map_err(|error| error.to_string())?;
            let rect = document
                .root_element()
                .first_element_child()
                .ok_or("rect missing")?;
            assert_eq!(rect.tag_name().name(), "rect");
            assert_eq!(rect.attribute("width"), Some("100%"));
            assert_eq!(rect.attribute("fill"), Some("red"));
        }
        Ok(())
    }

    #[test]
    fn prefixed_svg_and_important_background_preserve_xml_and_cascade()
    -> Result<(), Box<dyn std::error::Error>> {
        let source = r##"<s:svg xmlns:s="http://www.w3.org/2000/svg" viewBox="2 3 10 11" style="BACKGROUND-COLOR:#fff !important;background-color:transparent"/>"##;
        let output = embedded_background(source.as_bytes()).ok_or("missing background")?;
        let xml = std::str::from_utf8(&output)?;
        let document = roxmltree::Document::parse(xml)?;
        let rect = document
            .root_element()
            .first_element_child()
            .ok_or("missing rect")?;
        assert_eq!(
            rect.tag_name().namespace(),
            Some("http://www.w3.org/2000/svg")
        );
        assert_eq!(rect.attribute("fill"), Some("#fff"));
        assert_eq!(rect.attribute("x"), Some("2"));
        Ok(())
    }
}
