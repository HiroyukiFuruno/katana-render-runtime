use super::{
    ProbeResult, html_rasterizer_options, observe_span, probe_svg, record_probe_rows, text_node,
    usvg,
};

#[test]
fn bbox_probe_rejects_empty_text_without_publishing_partial_rows() -> ProbeResult<()> {
    let directory = tempfile::tempdir()?;
    let output = directory.path().join("probe.json");
    let result = record_probe_rows(&[("Animal", 400), ("", 400)], &output);
    assert!(result.is_err_and(|error| error.to_string().contains("text node missing")));
    assert!(!output.exists());
    Ok(())
}

#[test]
fn bbox_span_rejects_missing_font_identity_in_the_supplied_database() -> ProbeResult<()> {
    let svg = probe_svg("Animal", 400);
    let options = html_rasterizer_options(&svg);
    let tree = crate::markdown::svg_rasterize::text_shaping::with_validated_tree_parse(|| {
        usvg::Tree::from_str(&svg, &options)
    })?;
    let (_, text) = text_node(&tree)?;
    let span = text.layouted().first().ok_or("text span missing")?;
    assert!(!span.positioned_glyphs.is_empty());
    assert!(
        observe_span(span, &usvg::fontdb::Database::new())
            .is_err_and(|error| error.to_string() == "face missing")
    );
    Ok(())
}
