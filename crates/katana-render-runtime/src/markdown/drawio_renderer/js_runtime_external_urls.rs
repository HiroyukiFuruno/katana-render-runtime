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
    canonical_icon_url_with_parser(value, Url::parse)
}

fn canonical_icon_url_with_parser(
    value: &str,
    parse_canonical: fn(&str) -> Result<Url, url::ParseError>,
) -> Result<Url, String> {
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
    parse_canonical(&format!("https://{ICON_HOST}{ICON_PREFIX}{suffix}"))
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
#[path = "js_runtime_external_urls_tests.rs"]
mod tests;
