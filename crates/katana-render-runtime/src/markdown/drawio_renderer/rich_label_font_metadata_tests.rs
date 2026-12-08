use super::*;

#[test]
fn rejects_malformed_and_untrusted_font_urls() {
    for url in [
        "not a URL",
        "http://fonts.googleapis.com/css?family=Architects+Daughter",
        "https://example.com/css?family=Architects+Daughter",
        "https://fonts.googleapis.com/css?family=Architects+Daughter#fragment",
        "https://fonts.googleapis.com/css?family=Unknown",
    ] {
        assert!(!is_bundled_font_url(url), "{url}");
    }
}

#[test]
fn rejects_font_urls_with_unapproved_authority_or_query_shape() {
    for url in [
        "https://fonts.googleapis.com:444/css?family=Architects+Daughter",
        "https://user@fonts.googleapis.com/css?family=Architects+Daughter",
        "https://user:password@fonts.googleapis.com/css?family=Architects+Daughter",
        "https://fonts.googleapis.com/not-css?family=Architects+Daughter",
        "https://fonts.googleapis.com/css?display=swap&family=Architects+Daughter",
    ] {
        assert!(!is_bundled_font_url(url), "{url}");
    }
}

#[test]
fn foreign_object_rejects_other_nodes_and_multiple_wrappers() -> Result<(), String> {
    for xml in [
        "<foreignObject><div/><div/></foreignObject>",
        "<foreignObject><style><span/></style><div/></foreignObject>",
        "<foreignObject><link rel='stylesheet' href='not-a-url'/><div/></foreignObject>",
    ] {
        let document = roxmltree::Document::parse(xml).map_err(|error| error.to_string())?;
        assert!(foreign_object_div(document.root_element()).is_none());
    }
    Ok(())
}

#[test]
fn foreign_object_accepts_bundled_metadata_and_ignores_non_elements() -> Result<(), String> {
    let xml = r#"<foreignObject>\n<!-- note --><link rel="stylesheet" href="https://fonts.googleapis.com/css?family=Architects+Daughter"/><div>Label</div><style>@import url('https://fonts.googleapis.com/css?family=Architects+Daughter');</style></foreignObject>"#;
    let document = roxmltree::Document::parse(xml).map_err(|error| error.to_string())?;
    let wrapper = foreign_object_div(document.root_element()).ok_or("wrapper missing")?;
    assert_eq!(wrapper.text(), Some("Label"));
    Ok(())
}
