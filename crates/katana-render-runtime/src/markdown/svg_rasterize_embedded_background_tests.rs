use super::{embedded_background, embedded_background_with_lookup, solid_background};
use crate::markdown::svg_rasterize::SvgRasterizeOps;
use base64::{Engine, engine::general_purpose::STANDARD};

#[test]
fn unavailable_closing_tag_preserves_the_original_svg() {
    const SOURCE: &[u8] = b"<svg style='background:red'></svg>";
    assert!(embedded_background(SOURCE).is_some());
    assert!(
        embedded_background_with_lookup(SOURCE, |value| {
            assert_eq!(value.as_bytes(), SOURCE);
            None
        })
        .is_none()
    );
}

#[test]
fn embedded_svg_background_is_painted_in_native_image() -> Result<(), Box<dyn std::error::Error>> {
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
    assert_eq!(
        solid_background("fill:blue;background:red;stroke:green"),
        Some("red".to_owned())
    );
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
