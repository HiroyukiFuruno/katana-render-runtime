use super::materialize_rich_labels;
use crate::markdown::svg_rasterize::SvgRasterizeOps;

type TestResult = Result<(), Box<dyn std::error::Error>>;
const RGBA_CHANNEL_COUNT: usize = 4;

const RICH_LABEL: &str = r##"<svg xmlns="http://www.w3.org/2000/svg" width="240" height="120" viewBox="0 0 240 120"><g transform="translate(4 4)"><switch><foreignObject width="100%" height="100%"><div xmlns="http://www.w3.org/1999/xhtml" style="width:200px;height:100px;color:#ffffff;font-size:12px"><p style="margin:4px 0;text-align:center"><strong>Header</strong></p><hr/><p style="margin:0">Body</p></div></foreignObject><text id="old-fallback">Fallback</text></switch></g></svg>"##;

#[cfg(target_os = "macos")]
#[test]
fn rich_labels_keep_portable_native_script_fonts() -> TestResult {
    let source = RICH_LABEL
        .replace("font-size:12px", "font-size:12px;font-family:Helvetica")
        .replace("Body", "ص ภาษาไทย தமிழ்");
    let rendered = materialize_rich_labels(source)?;
    assert!(!rendered.contains("__krr_native_html_face_"));
    let document = roxmltree::Document::parse(&rendered)?;
    let families: Vec<_> = document
        .descendants()
        .filter_map(|node| node.attribute("font-family"))
        .collect();
    assert!(
        families.iter().any(|family| family.contains("Geeza Pro")),
        "{families:?}"
    );
    assert!(
        families.iter().any(|family| family.contains("Thonburi")),
        "{families:?}"
    );
    Ok(())
}

#[test]
fn rich_label_has_native_layout_and_retains_browser_html() -> TestResult {
    let rendered = materialize_rich_labels(RICH_LABEL.to_owned())?;
    let document = roxmltree::Document::parse(&rendered)?;
    let native = document
        .descendants()
        .find(|node| node.attribute("data-katana-native-rich-label") == Some("true"))
        .ok_or("native label missing")?;
    assert!(
        native
            .descendants()
            .any(|node| node.text() == Some("Header"))
    );
    assert!(native.descendants().any(|node| node.text() == Some("Body")));
    assert!(
        native
            .descendants()
            .any(|node| node.has_tag_name("rect") || node.has_tag_name("path"))
    );
    assert!(
        document
            .descendants()
            .any(|node| node.has_tag_name("foreignObject"))
    );
    assert!(!rendered.contains("old-fallback"));
    assert_rich_label_raster(&rendered)
}

fn assert_rich_label_raster(rendered: &str) -> TestResult {
    let raster = SvgRasterizeOps::rasterize_svg(rendered, 1.0)?;
    assert_eq!((raster.width, raster.height), (240, 120));
    let pixels = raster.rgba.as_chunks::<RGBA_CHANNEL_COUNT>().0;
    assert!(pixels.iter().any(|rgba| rgba[3] > 0));
    Ok(())
}

#[test]
fn synthetic_label_body_does_not_expand_paint_bounds() -> TestResult {
    let rendered = materialize_rich_labels(RICH_LABEL.to_owned())?;
    let document = roxmltree::Document::parse(&rendered)?;
    let native = document
        .descendants()
        .find(|node| node.attribute("data-katana-native-rich-label") == Some("true"))
        .ok_or("native label missing")?;
    assert!(!native.descendants().any(|node| {
        node.has_tag_name("rect")
            && node.attribute("fill") == Some("transparent")
            && node.attribute("width") == Some("240")
            && node.attribute("height") == Some("120")
    }));
    Ok(())
}

#[test]
fn plain_labels_and_other_svg_are_unchanged() -> TestResult {
    for svg in [
        r#"<svg width="20" height="10"><rect width="20" height="10"/></svg>"#,
        r#"<svg width="20" height="10"><switch><foreignObject width="20" height="10"><div>Hello</div></foreignObject><text>Hello</text></switch></svg>"#,
    ] {
        assert_eq!(materialize_rich_labels(svg.to_owned())?, svg);
    }
    Ok(())
}

#[test]
fn plain_single_line_foreign_object_uses_native_html_layout_for_left_and_center() -> TestResult {
    let left = r#"<svg width="120" height="40" viewBox="0 0 120 40"><g><switch><foreignObject x="0" y="0" width="120" height="40"><div><div><div style="font-family:Helvetica;font-size:12px;text-align:left">Left</div></div></div></foreignObject><text x="0" y="20">Left</text></switch></g></svg>"#;
    let centered = left
        .replace("text-align:left", "text-align:center")
        .replace("Left", "Center");
    let left_rendered = materialize_rich_labels(left.to_owned())?;
    let centered_rendered = materialize_rich_labels(centered)?;
    let left_x = native_text_x(&left_rendered)?;
    let centered_x = native_text_x(&centered_rendered)?;
    assert!(
        centered_x > left_x,
        "centered x={centered_x}, left x={left_x}"
    );
    assert!(!left_rendered.contains("<text x=\"0\" y=\"20\">Left</text>"));
    Ok(())
}

#[test]
fn plain_wrapped_multiline_foreign_object_uses_native_html_layout() -> TestResult {
    let source = r#"<svg width="120" height="40" viewBox="0 0 120 40"><g><switch>
      <foreignObject x="0" y="0" width="120" height="40"><div><div><div style="font-family:Helvetica;font-size:12px"><div>&#160;- first line of</div><div>text</div></div></div></div></foreignObject>
      <text x="6" y="20"><tspan x="6" y="20">&#160;- first line of</tspan><tspan x="6" y="34">text</tspan></text>
    </switch></g></svg>"#;
    let rendered = materialize_rich_labels(source.to_owned())?;
    let document = roxmltree::Document::parse(&rendered)?;
    assert!(
        document
            .descendants()
            .any(|node| { node.attribute("data-katana-native-rich-label") == Some("true") })
    );
    assert!(!rendered.contains("<tspan x=\"6\" y=\"20\">"));
    Ok(())
}

#[test]
fn plain_text_followed_by_block_preserves_both_lines() -> TestResult {
    let source = r#"<svg width="120" height="80" viewBox="0 0 120 80"><switch><foreignObject width="120" height="80"><div><div><div style="font-size:10px;text-align:center">Label<div>1.008</div></div></div></div></foreignObject><text><tspan>Label</tspan><tspan>1.008</tspan></text></switch></svg>"#;
    let rendered = materialize_rich_labels(source.to_owned())?;
    let document = roxmltree::Document::parse(&rendered)?;
    let native = document
        .descendants()
        .find(|node| node.attribute("data-katana-native-rich-label") == Some("true"))
        .ok_or("native label missing")?;
    let lines: Vec<_> = native
        .descendants()
        .filter(|node| node.has_tag_name("text"))
        .collect();
    assert_eq!(lines.len(), 2);
    assert_eq!(lines[0].text(), Some("Label"));
    assert_eq!(lines[1].text(), Some("1.008"));
    assert_ne!(lines[0].attribute("y"), lines[1].attribute("y"));
    let mismatched = source.replace("<tspan>1.008</tspan>", "<tspan>2.008</tspan>");
    assert_eq!(materialize_rich_labels(mismatched.clone())?, mismatched);
    Ok(())
}

#[test]
fn plain_label_accepts_only_bundled_font_metadata() -> TestResult {
    let source = r#"<svg width="120" height="80" viewBox="0 0 120 80"><switch><foreignObject width="120" height="80"><style>@import url("https://fonts.googleapis.com/css?family=Architects+Daughter");</style><link rel="stylesheet" href="https://fonts.googleapis.com/css?family=Architects+Daughter"/><div><div><div style="font-family:Architects Daughter;font-size:14px">Label</div></div></div></foreignObject><text>Label</text></switch></svg>"#;
    let rendered = materialize_rich_labels(source.to_owned())?;
    assert!(rendered.contains("data-katana-native-rich-label=\"true\""));
    assert!(rendered.contains("https://fonts.googleapis.com/css?family=Architects+Daughter"));
    let unknown = source.replace("Architects+Daughter", "Unknown+Family");
    assert_eq!(materialize_rich_labels(unknown.clone())?, unknown);
    let other_css = source.replace(";</style>", ";div{display:none}</style>");
    assert_eq!(materialize_rich_labels(other_css.clone())?, other_css);
    Ok(())
}

#[test]
fn plain_wrapped_markup_or_mismatched_fallback_stays_unchanged() -> TestResult {
    let source = r#"<svg><switch><foreignObject><div><div><div><div>One</div><div>Two</div></div></div></div></foreignObject><text><tspan>One</tspan><tspan>Other</tspan></text></switch></svg>"#;
    assert_eq!(materialize_rich_labels(source.to_owned())?, source);
    let rich = source.replace("<div>Two</div>", "<div><font>Two</font></div>");
    assert_eq!(materialize_rich_labels(rich.clone())?, rich);
    let nested_fallback =
        source.replace("<tspan>Other</tspan>", "<tspan><span>Other</span></tspan>");
    assert_eq!(
        materialize_rich_labels(nested_fallback.clone())?,
        nested_fallback
    );
    Ok(())
}

fn native_text_x(rendered: &str) -> Result<f32, Box<dyn std::error::Error>> {
    let document = roxmltree::Document::parse(rendered)?;
    let native = document
        .descendants()
        .find(|node| node.attribute("data-katana-native-rich-label") == Some("true"))
        .ok_or("native label missing")?;
    let text = native
        .descendants()
        .find(|node| node.has_tag_name("text"))
        .ok_or("native text missing")?;
    Ok(text.attribute("x").ok_or("native x missing")?.parse()?)
}

#[test]
fn invalid_rich_geometry_or_fallback_is_not_silently_dropped() {
    for source in [
        RICH_LABEL.replace("viewBox=\"0 0 240 120\"", "viewBox=\"0 0 240\""),
        RICH_LABEL.replace("width=\"100%\"", "width=\"0\""),
        RICH_LABEL
            .replace("<switch>", "<g>")
            .replace("</switch>", "</g>"),
        RICH_LABEL.replace("<text id=\"old-fallback\">Fallback</text>", "<path/>"),
    ] {
        assert!(materialize_rich_labels(source).is_err());
    }
}

#[test]
fn malformed_foreign_object_svg_returns_a_parse_error() {
    let result = materialize_rich_labels("<svg><foreignObject>".to_owned());
    assert!(matches!(result, Err(error) if !error.trim().is_empty()));
}

#[test]
fn plain_label_rejects_ambiguous_fallback_siblings() -> TestResult {
    let source = r#"<svg><switch><foreignObject><div><div><div>Label</div></div></div></foreignObject><text><tspan>Label</tspan></text></switch></svg>"#;
    for changed in [
        source.replace("<text><tspan>", "<text>unexpected<tspan>"),
        source.replace("<tspan>Label</tspan>", "<path/>"),
        source.replace("<foreignObject>", "<path/><foreignObject>"),
        source
            .replace("<switch>", "<g>")
            .replace("</switch>", "</g>"),
        source.replace("<text><tspan>Label</tspan></text>", "<path/>"),
    ] {
        assert_eq!(materialize_rich_labels(changed.clone())?, changed);
    }
    Ok(())
}

#[test]
fn rich_label_rejects_non_text_after_fallback_and_overlapping_edits() {
    let malformed = RICH_LABEL.replace("</text></switch>", "</text><path/></switch>");
    assert!(materialize_rich_labels(malformed).is_err());
    let edits = vec![(0..3, "a".into()), (2..4, "b".into())];
    assert!(super::apply_edits("abcd".into(), edits).is_err());
}

#[test]
fn rich_label_replaces_all_text_fallback_siblings() -> TestResult {
    let source = RICH_LABEL.replace(
        "</text></switch>",
        "</text><text id=\"second-fallback\">Other</text></switch>",
    );
    let rendered = materialize_rich_labels(source)?;
    assert!(rendered.contains("data-katana-native-rich-label=\"true\""));
    assert!(!rendered.contains("old-fallback"));
    assert!(!rendered.contains("second-fallback"));
    Ok(())
}

#[test]
fn plain_label_ignores_comments_when_matching_fallback() -> TestResult {
    let source = r#"<svg width="120" height="40"><switch><foreignObject width="120" height="40"><div><div><div>Label<!-- ignored --></div></div></div></foreignObject><text>Label</text></switch></svg>"#;
    let rendered = materialize_rich_labels(source.into())?;
    assert!(rendered.contains("data-katana-native-rich-label=\"true\""));
    Ok(())
}
