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
#[path = "rich_label_font_metadata_tests.rs"]
mod tests;
