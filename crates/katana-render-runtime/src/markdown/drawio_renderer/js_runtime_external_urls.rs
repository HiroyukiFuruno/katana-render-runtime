use std::collections::BTreeSet;
use url::Url;

const ICON_HOST: &str = "icons.diagrams.net";
const ICON_PREFIX: &str = "/iconfinder/data/icons/";
const MAX_ICON_COUNT: usize = 32;

pub(super) fn icon_urls(source: &str) -> Result<BTreeSet<Url>, String> {
    let mut urls = BTreeSet::new();
    for prefix in [
        "https://icons.diagrams.net/iconfinder/",
        "https://cdn0.iconfinder.com/",
        "https://cdn1.iconfinder.com/",
        "https://cdn2.iconfinder.com/",
        "https://cdn3.iconfinder.com/",
        "https://cdn4.iconfinder.com/",
    ] {
        let mut remaining = source;
        while let Some(index) = remaining.find(prefix) {
            let candidate = &remaining[index..];
            let end = candidate
                .find(['"', '\'', '<', '>', '&', ';', ' ', '\n', '\r', '\t'])
                .unwrap_or(candidate.len());
            if is_image_reference(&remaining[..index]) {
                let url = canonical_icon_url(&candidate[..end])?;
                validate_icon_url(&url)?;
                urls.insert(url);
            }
            remaining = &candidate[end..];
        }
    }
    if urls.len() > MAX_ICON_COUNT {
        return Err("Draw.io external icon count exceeded".to_string());
    }
    Ok(urls)
}

fn is_image_reference(before: &str) -> bool {
    ["image=", "src=\"", "src='", "src=&quot;", "src=&apos;"]
        .iter()
        .any(|prefix| before.ends_with(prefix))
}

fn canonical_icon_url(value: &str) -> Result<Url, String> {
    if value.contains("/../") || value.contains("/./") || value.contains('%') {
        return Err("Draw.io external icon URL path is invalid".to_string());
    }
    let parsed =
        Url::parse(value).map_err(|_| "Draw.io external icon URL is invalid".to_string())?;
    validate_source_url(&parsed)?;
    let suffix = if parsed.host_str() == Some(ICON_HOST) {
        parsed.path().strip_prefix(ICON_PREFIX)
    } else {
        parsed.path().strip_prefix("/data/icons/")
    }
    .ok_or_else(|| "Draw.io external icon URL path is invalid".to_string())?;
    Url::parse(&format!("https://{ICON_HOST}{ICON_PREFIX}{suffix}"))
        .map_err(|_| "Draw.io canonical external icon URL is invalid".to_string())
}

fn validate_source_url(parsed: &Url) -> Result<(), String> {
    let is_proxy = parsed.host_str() == Some(ICON_HOST);
    let is_cdn = matches!(
        parsed.host_str(),
        Some("cdn1.iconfinder.com")
            | Some("cdn0.iconfinder.com")
            | Some("cdn2.iconfinder.com")
            | Some("cdn3.iconfinder.com")
            | Some("cdn4.iconfinder.com")
    );
    if !is_proxy && !is_cdn
        || parsed.scheme() != "https"
        || parsed.port().is_some()
        || !parsed.username().is_empty()
        || parsed.password().is_some()
        || parsed.query().is_some()
        || parsed.fragment().is_some()
    {
        return Err("Draw.io external icon URL metadata is not allowed".to_string());
    }
    Ok(())
}

fn validate_icon_url(url: &Url) -> Result<(), String> {
    let valid = url.scheme() == "https"
        && url.host_str() == Some(ICON_HOST)
        && url.port().is_none()
        && url.username().is_empty()
        && url.password().is_none()
        && url.query().is_none()
        && url.fragment().is_none()
        && url.path().starts_with(ICON_PREFIX)
        && url.path().ends_with(".png")
        && !url.path().contains("..")
        && !url.path().contains('%');
    valid
        .then_some(())
        .ok_or_else(|| "Draw.io external icon URL is not allowed".to_string())
}

pub(super) fn resource_path(url: &Url) -> String {
    url.path().trim_start_matches("/iconfinder/").to_string()
}

pub(super) fn icon_redirect(location: &str) -> Result<Url, String> {
    if location.contains("/../") || location.contains("/./") || location.contains('%') {
        return Err("Draw.io icon redirect path is invalid".to_string());
    }
    let url = Url::parse(location).map_err(|error| error.to_string())?;
    validate_source_url(&url)?;
    if url.host_str() != Some(ICON_HOST)
        || !["/icon-cache1/", "/replacements/iconfinder/"]
            .iter()
            .any(|prefix| url.path().starts_with(prefix))
        || !url.path().ends_with(".png")
    {
        return Err("Draw.io icon redirect is not allowed".to_string());
    }
    Ok(url)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_raw_parent_path_before_url_normalization() {
        assert!(
            canonical_icon_url("https://icons.diagrams.net/iconfinder/data/icons/a/../b.png")
                .is_err()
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
            icon_urls("image=https://icons.diagrams.net/iconfinder/data/icons/a/file.svg;")
                .is_err()
        );
        assert!(icon_redirect("https://icons.diagrams.net/icon-cache1/a/../b.png").is_err());
    }

    #[test]
    fn redirects_stay_on_the_official_image_service() -> Result<(), String> {
        let url = icon_redirect("https://icons.diagrams.net/icon-cache1/png/128/set/avatar.png")?;
        assert_eq!(url.host_str(), Some(ICON_HOST));
        assert!(
            icon_redirect("https://icons.diagrams.net/replacements/iconfinder/1/a.png").is_ok()
        );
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
}
