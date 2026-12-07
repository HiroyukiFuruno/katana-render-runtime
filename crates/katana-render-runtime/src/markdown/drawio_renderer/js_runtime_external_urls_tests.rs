use super::*;

#[test]
fn canonical_icon_parser_failure_is_reported() {
    let result = canonical_icon_url_with_parser(
        "https://icons.diagrams.net/iconfinder/data/icons/a/b.png",
        |_| Err(url::ParseError::EmptyHost),
    );
    assert_eq!(
        result.err().as_deref(),
        Some("Draw.io canonical external icon URL is invalid")
    );
}

#[test]
fn rejects_raw_parent_path_before_url_normalization() {
    assert!(
        canonical_icon_url("https://icons.diagrams.net/iconfinder/data/icons/a/../b.png").is_err()
    );
}

#[test]
fn rejects_icon_inventory_over_limit() {
    let source = (0..=MAX_ICON_COUNT)
        .map(|index| {
            format!("image=https://icons.diagrams.net/iconfinder/data/icons/a/{index}.png;")
        })
        .collect::<String>();
    assert!(icon_urls(&source).is_err_and(|error| error.contains("count exceeded")));
}

#[test]
fn rejects_invalid_icon_paths_and_redirects() {
    assert!(canonical_icon_url("https://icons.diagrams.net/iconfinder/other/a.png").is_err());
    assert!(icon_urls("image=https://icons.diagrams.net/iconfinder/other/a.png;").is_err());
    assert!(
        icon_urls("image=https://icons.diagrams.net/iconfinder/data/icons/a/file.svg;").is_err()
    );
    assert!(icon_redirect("https://icons.diagrams.net/icon-cache1/a/../b.png").is_err());
}

#[test]
fn redirects_stay_on_the_official_image_service() -> Result<(), String> {
    let url = icon_redirect("https://icons.diagrams.net/icon-cache1/png/128/set/avatar.png")?;
    assert_eq!(url.host_str(), Some(ICON_HOST));
    assert!(icon_redirect("https://icons.diagrams.net/replacements/iconfinder/1/a.png").is_ok());
    assert!(icon_redirect("https://example.com/icon-cache1/a.png").is_err());
    assert!(icon_redirect("https://icons.diagrams.net/other/a.png").is_err());
    Ok(())
}

#[test]
fn redirects_reject_credentials_ports_and_encoded_paths() {
    for location in [
        "https://user@icons.diagrams.net/icon-cache1/a.png",
        "https://icons.diagrams.net:444/icon-cache1/a.png",
        "https://icons.diagrams.net/icon-cache1/a.png?x=1",
        "https://icons.diagrams.net/icon-cache1/a.png#fragment",
        "https://icons.diagrams.net/icon-cache1/%2e%2e/a.png",
        "https://icons.diagrams.net/icon-cache1/a.svg",
    ] {
        assert!(icon_redirect(location).is_err(), "{location}");
    }
}

#[test]
fn extracts_four_iconfinder_urls_from_orgchart_fixture() -> Result<(), String> {
    let source = include_str!(
        "../../../../../tests/fixtures/drawio/official/templates/basic/orgchart.drawio"
    );
    assert_eq!(icon_urls(source)?.len(), 4);
    Ok(())
}

#[test]
fn extracts_cdn0_icons_from_diagram_integrations_fixture() -> Result<(), String> {
    let source = include_str!(
        "../../../../../tests/fixtures/drawio/official/blog/diagram-integrations.drawio"
    );
    let urls = icon_urls(source)?;
    assert!(urls.iter().any(|url| {
        url.as_str()
            == "https://icons.diagrams.net/iconfinder/data/icons/social-network-7/50/25-128.png"
    }));
    Ok(())
}

#[test]
fn extracts_icons_from_html_src_attribute_encodings() -> Result<(), String> {
    let source = concat!(
        r#"<img src="https://icons.diagrams.net/iconfinder/data/icons/a/double.png">"#,
        r#"<img src='https://icons.diagrams.net/iconfinder/data/icons/a/single.png'>"#,
        r#"<img src=&quot;https://icons.diagrams.net/iconfinder/data/icons/a/quoted.png&quot;>"#,
        r#"<img src=&apos;https://icons.diagrams.net/iconfinder/data/icons/a/apostrophe.png&apos;>"#,
    );
    let urls = icon_urls(source)?;
    assert_eq!(urls.len(), 4);
    assert!(urls.iter().any(|url| url.path().ends_with("/double.png")));
    assert!(urls.iter().any(|url| url.path().ends_with("/single.png")));
    assert!(urls.iter().any(|url| url.path().ends_with("/quoted.png")));
    assert!(
        urls.iter()
            .any(|url| url.path().ends_with("/apostrophe.png"))
    );
    Ok(())
}

#[test]
fn rejects_unparseable_icon_and_redirect_urls() {
    assert!(canonical_icon_url("not a URL").is_err());
    assert!(icon_redirect("not a URL").is_err());
}

#[test]
fn extracts_an_icon_reference_at_the_end_of_the_source() -> Result<(), String> {
    let expected = "https://icons.diagrams.net/iconfinder/data/icons/a/b.png";
    let urls = icon_urls(&format!("image={expected}"))?;
    assert_eq!(
        urls,
        BTreeSet::from([Url::parse(expected).map_err(|error| error.to_string())?])
    );
    Ok(())
}

#[test]
fn rejects_unapproved_iconfinder_hosts() {
    assert!(canonical_icon_url("https://cdn5.iconfinder.com/data/icons/a/b.png").is_err());
    assert!(canonical_icon_url("https://example.com/data/icons/a/b.png").is_err());
}

#[test]
fn hyperlink_does_not_trigger_an_image_download() -> Result<(), String> {
    let source = r#"<mxCell link="https://icons.diagrams.net/iconfinder/data/icons/a/b.png"/>"#;
    assert!(icon_urls(source)?.is_empty());
    Ok(())
}
