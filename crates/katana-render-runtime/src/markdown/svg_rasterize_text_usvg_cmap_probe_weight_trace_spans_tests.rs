use super::{TRACE_FIXTURE, bundled_trace_options, capture, trace_spans};

#[test]
fn captures_shaped_span_using_bundled_font() -> Result<(), String> {
    let options = bundled_trace_options()?;
    let records = || std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
    let report = capture(TRACE_FIXTURE, &options, records(), records())?;
    assert!(
        report["spans"]
            .as_array()
            .is_some_and(|spans| !spans.is_empty())
    );
    Ok(())
}

#[test]
fn weight_trace_rejects_a_font_database_without_the_shaped_face() -> Result<(), String> {
    let options = bundled_trace_options()?;
    let tree = crate::markdown::svg_rasterize::text_shaping::with_validated_tree_parse(|| {
        resvg::usvg::Tree::from_str(TRACE_FIXTURE, &options)
    })
    .map_err(|error| error.to_string())?;
    let Some(resvg::usvg::Node::Text(text)) = tree.node_by_id("weight-runs") else {
        return Err("text fixture missing".into());
    };
    assert!(
        text.layouted()
            .iter()
            .any(|span| !span.positioned_glyphs.is_empty())
    );
    assert_eq!(
        trace_spans(text, &resvg::usvg::fontdb::Database::new())
            .err()
            .as_deref(),
        Some("layout font face missing")
    );
    Ok(())
}
