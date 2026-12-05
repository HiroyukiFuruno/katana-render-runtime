use super::{PaintCaptureScope, capture};
use resvg::usvg::{Node, roxmltree};
use std::collections::HashSet;

#[test]
fn selected_capture_filters_draws_and_projects_source() -> Result<(), String> {
    let (span, face, _fixture) = super::prepared_fixture(false)?;
    let font = skia_safe::Font::new(face, 14.0);
    let outer = PaintCaptureScope::enter_for_text("other");
    capture::record_source(&span, 1.0, None);
    super::record_test_event(&font, 0.0);
    assert!(outer.snapshot().events.is_empty());
    {
        let scope = PaintCaptureScope::enter_for_text(super::SAMPLE);
        capture::record_source(&span, 1.0, None);
        super::record_test_event(&font, 0.0);
        let projection = capture::selected_projection(&scope.snapshot());
        assert_eq!(projection.as_array().map(Vec::len), Some(1));
        assert_eq!(
            projection[0]["sourceSpan"]["glyphs"]
                .as_array()
                .map(Vec::len),
            Some(span.glyphs.len())
        );
        assert!(projection[0].get("localToDeviceColumnMajor").is_none());
    }
    assert!(outer.snapshot().events.is_empty());
    Ok(())
}

#[test]
fn selected_routes_filter_by_id_and_font_family() -> Result<(), String> {
    let (_, _, fixture) = super::prepared_fixture(false)?;
    let tree = super::parse_fixture_tree(&fixture, false)?;
    let Some(Node::Text(text)) = tree.node_by_id("capture") else {
        return Err("fixture text missing".into());
    };
    let scope = PaintCaptureScope::enter_for_svg_text(super::SAMPLE, "capture");
    capture::record_route(text, "paint", Some(tree.fontdb()));
    let routes = capture::selected_route_projection(&scope.snapshot());
    assert_eq!(routes[0]["textId"], "capture");
    assert_eq!(routes[0]["outcome"], "paint");
    assert_eq!(routes[0]["faces"].as_array().map(Vec::len), Some(1));
    drop(scope);

    let xml = r#"<svg><text id="capture" font-family="Noto Sans">AV</text><text id="other" font-family="serif">other</text></svg>"#;
    let document = roxmltree::Document::parse(xml).map_err(|error| error.to_string())?;
    let mut ids = HashSet::from(["capture".to_owned(), "other".to_owned()]);
    let scope = PaintCaptureScope::enter_for_svg_font(super::SAMPLE, "capture", "noto sans");
    capture::record_tree_route(true, &ids);
    assert!(capture::exclude_selected_routes(&mut ids, &document));
    assert_eq!(ids, HashSet::from(["other".to_owned()]));
    let routes = capture::selected_route_projection(&scope.snapshot());
    assert_eq!(routes[0]["targetInResvgIds"], true);
    assert_eq!(routes[1]["matchingTextCount"], 1);
    assert_eq!(routes[1]["removedResvgTextCount"], 1);
    Ok(())
}

#[test]
fn diagnostic_wrappers_keep_selected_draws_and_routes_isolated() -> Result<(), String> {
    use crate::markdown::svg_rasterize::GlyphPaintDiagnostic;

    let (span, face, fixture) = super::prepared_fixture(false)?;
    let tree = super::parse_fixture_tree(&fixture, false)?;
    let Some(Node::Text(text)) = tree.node_by_id("capture") else {
        return Err("fixture text missing".into());
    };
    let font = skia_safe::Font::new(face, 14.0);
    let selected = GlyphPaintDiagnostic::for_text(super::SAMPLE);
    capture::record_route(text, "text-match", None);
    capture::record_source(&span, 1.0, None);
    super::record_test_event(&font, 0.0);
    assert_eq!(selected.projection().as_array().map(Vec::len), Some(1));
    assert_eq!(selected.route_projection()[0]["outcome"], "text-match");
    {
        let unmatched = GlyphPaintDiagnostic::for_svg_text(super::SAMPLE, "missing");
        capture::record_route(text, "wrong-id", Some(tree.fontdb()));
        assert_eq!(
            unmatched.route_projection().as_array().map(Vec::len),
            Some(0)
        );
    }
    assert_unmatched_family()?;
    assert_eq!(selected.projection().as_array().map(Vec::len), Some(1));
    Ok(())
}

fn assert_unmatched_family() -> Result<(), String> {
    use crate::markdown::svg_rasterize::GlyphPaintDiagnostic;
    let selected = GlyphPaintDiagnostic::for_svg_font(super::SAMPLE, "capture", "serif");
    let document = roxmltree::Document::parse(
        r#"<svg><text id="capture" font-family="Noto Sans">AV</text></svg>"#,
    )
    .map_err(|error| error.to_string())?;
    let mut ids = HashSet::from(["capture".to_owned()]);
    assert!(!capture::exclude_selected_routes(&mut ids, &document));
    assert_eq!(ids.len(), 1);
    assert_eq!(
        selected.route_projection().as_array().map(Vec::len),
        Some(0)
    );
    Ok(())
}

#[test]
fn svg_text_route_exclusion_without_family_targets_only_requested_id() -> Result<(), String> {
    let document = roxmltree::Document::parse(r#"<svg><text id="capture">AV</text></svg>"#)
        .map_err(|error| error.to_string())?;
    let mut ids = HashSet::from(["capture".to_owned(), "other".to_owned()]);
    let scope = PaintCaptureScope::enter_for_svg_text(super::SAMPLE, "capture");
    assert!(capture::exclude_selected_routes(&mut ids, &document));
    assert!(!capture::exclude_selected_routes(&mut ids, &document));
    let routes = capture::selected_route_projection(&scope.snapshot());
    assert_eq!(routes[0]["removedResvgTextCount"], 1);
    assert_eq!(routes[1]["removedResvgTextCount"], 0);
    assert_eq!(ids, HashSet::from(["other".to_owned()]));
    Ok(())
}
