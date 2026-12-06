use crate::markdown::svg_rasterize::SvgRasterizeOps;
use roxmltree::Node;

pub(super) fn foreign_object_div<'a, 'input>(node: Node<'a, 'input>) -> Option<Node<'a, 'input>> {
    let mut wrapper = None;
    for child in node.children().filter(Node::is_element) {
        if child.has_tag_name("div") && wrapper.is_none() {
            wrapper = Some(child);
        } else if !is_bundled_font_metadata(child) {
            return None;
        }
    }
    wrapper
}

fn is_bundled_font_metadata(node: Node<'_, '_>) -> bool {
    if node.has_tag_name("link") && node.attribute("rel") == Some("stylesheet") {
        return node.attribute("href").is_some_and(is_bundled_font_url);
    }
    if !node.has_tag_name("style") || node.children().any(|child| child.is_element()) {
        return false;
    }
    let css = node
        .children()
        .filter_map(|child| child.text())
        .collect::<String>();
    css.trim()
        .strip_prefix("@import url(")
        .and_then(|text| text.strip_suffix(");"))
        .map(|text| text.trim().trim_matches(['\'', '"']))
        .is_some_and(is_bundled_font_url)
}

fn is_bundled_font_url(value: &str) -> bool {
    let Ok(url) = url::Url::parse(value) else {
        return false;
    };
    if url.scheme() != "https"
        || url.host_str() != Some("fonts.googleapis.com")
        || url.path() != "/css"
        || url.port().is_some()
        || !url.username().is_empty()
        || url.password().is_some()
        || url.fragment().is_some()
    {
        return false;
    }
    let pairs: Vec<_> = url.query_pairs().collect();
    matches!(pairs.as_slice(), [(key, family)] if key == "family" && SvgRasterizeOps::has_bundled_drawio_font(family))
}

#[cfg(test)]
mod tests {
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
}
