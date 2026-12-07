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
    embedded_background_with_lookup(data, |value| value.rfind("</"))
}

fn embedded_background_with_lookup(
    data: &[u8],
    find_closing_tag: fn(&str) -> Option<usize>,
) -> Option<Vec<u8>> {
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
            let closing = find_closing_tag(&svg[range.clone()])?;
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
#[path = "svg_rasterize_embedded_background_tests.rs"]
mod tests;
