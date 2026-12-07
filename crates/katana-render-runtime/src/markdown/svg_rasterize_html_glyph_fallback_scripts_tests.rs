use super::{FragmentsBuilder, resolved_layout_scripts};

#[test]
fn empty_layout_has_no_scripts_or_fragments() {
    assert_eq!(resolved_layout_scripts(&[]), Some(Vec::new()));
    assert!(FragmentsBuilder::new().finish(0).is_empty());
}

#[test]
fn multi_character_ligature_is_not_eligible_for_single_script_layout() -> Result<(), String> {
    let mut options = resvg::usvg::Options::default();
    options
        .fontdb_mut()
        .load_font_data(include_bytes!("../../assets/fonts/NotoSans-Regular.ttf").to_vec());
    let tree = resvg::usvg::Tree::from_str(
        r#"<svg xmlns="http://www.w3.org/2000/svg" width="160" height="40"><text id="label" x="4" y="24" font-family="Noto Sans">office</text></svg>"#,
        &options,
    )
    .map_err(|error| error.to_string())?;
    assert!(
        matches!(tree.node_by_id("label"), Some(resvg::usvg::Node::Text(text))
        if text.layouted().iter().flat_map(|span| &span.positioned_glyphs)
            .any(|glyph| glyph.text.chars().count() > 1)
            && resolved_layout_scripts(text.layouted()).is_none())
    );
    Ok(())
}
