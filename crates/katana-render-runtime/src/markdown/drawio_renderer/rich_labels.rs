use super::rich_label_fragment::render_label_fragment;
use super::rich_label_geometry::{label_geometry, svg_viewport};
use crate::markdown::svg_rasterize::{HtmlFontFrameCache, SvgRasterizeOps};
use roxmltree::{Document, Node};
use std::ops::Range;

type LabelEdit = (Range<usize>, String);

#[path = "rich_label_font_metadata.rs"]
mod font_metadata;

pub(super) fn materialize_rich_labels(svg: String) -> Result<String, String> {
    if !svg.contains("<foreignObject") {
        return Ok(svg);
    }
    let document = Document::parse(&svg).map_err(|error| error.to_string())?;
    let labels: Vec<_> = document
        .descendants()
        .filter(|node| is_rich_foreign_object(node) || is_plain_html_foreign_object(node))
        .collect();
    if labels.is_empty() {
        return Ok(svg);
    }
    let root = svg_viewport(document.root_element())?;
    let font_frame = HtmlFontFrameCache::default();
    let edits = SvgRasterizeOps::with_html_font_render_scope(|| {
        #[cfg(windows)]
        SvgRasterizeOps::enable_windows_font_snapshots();
        font_frame.with_frame(|| collect_edits(&svg, &labels, root))
    })?;
    apply_edits(svg, edits)
}

fn collect_edits(
    svg: &str,
    labels: &[Node<'_, '_>],
    root: (f32, f32),
) -> Result<Vec<LabelEdit>, String> {
    labels
        .iter()
        .copied()
        .enumerate()
        .map(|(sequence, node)| {
            let range = fallback_range(node)?;
            let fragment = render_label_fragment(svg, node, label_geometry(node, root)?, sequence)?;
            Ok((range, fragment))
        })
        .collect()
}

fn is_rich_foreign_object(node: &Node<'_, '_>) -> bool {
    node.has_tag_name("foreignObject")
        && node.descendants().any(|child| {
            child.is_element()
                && matches!(
                    child.tag_name().name(),
                    "p" | "hr"
                        | "strong"
                        | "b"
                        | "i"
                        | "em"
                        | "table"
                        | "span"
                        | "ul"
                        | "ol"
                        | "li"
                        | "br"
                        | "img"
                )
        })
}

fn is_plain_html_foreign_object(node: &Node<'_, '_>) -> bool {
    if !node.has_tag_name("foreignObject") {
        return false;
    }
    let Some(content) = font_metadata::foreign_object_div(*node)
        .and_then(only_div_child)
        .and_then(only_div_child)
    else {
        return false;
    };
    let Some(text) = plain_text_content(content) else {
        return false;
    };
    plain_text_fallback(*node).is_some_and(|fallback| fallback == text)
}

fn only_div_child<'a, 'input>(node: Node<'a, 'input>) -> Option<Node<'a, 'input>> {
    let mut elements = node.children().filter(Node::is_element);
    let child = elements.next().filter(|child| child.has_tag_name("div"))?;
    elements.next().is_none().then_some(child)
}

fn plain_text_content(node: Node<'_, '_>) -> Option<String> {
    let mut parts = Vec::new();
    let mut direct = String::new();
    for child in node.children() {
        if child.is_text()
            && let Some(text) = child.text()
        {
            direct.push_str(text);
            continue;
        }
        if !child.is_element() {
            continue;
        }
        if !child.has_tag_name("div") {
            return None;
        }
        parts.extend(normalize_plain_text(&direct));
        direct.clear();
        parts.push(plain_text_content(child)?);
    }
    parts.extend(normalize_plain_text(&direct));
    normalize_plain_text(&parts.join(" "))
}

fn plain_text_fallback(node: Node<'_, '_>) -> Option<String> {
    let fallback = single_fallback_node(node)?;
    let children = fallback
        .children()
        .filter(Node::is_element)
        .collect::<Vec<_>>();
    if children.is_empty() {
        return plain_text_content(fallback);
    }
    if fallback
        .children()
        .filter(Node::is_text)
        .filter_map(|child| child.text())
        .any(|text| !text.trim().is_empty())
        || !children.iter().all(|child| child.has_tag_name("tspan"))
    {
        return None;
    }
    let parts = children
        .into_iter()
        .map(plain_text_content)
        .collect::<Option<Vec<_>>>()?;
    normalize_plain_text(&parts.join(" "))
}

fn single_fallback_node<'a, 'input>(node: Node<'a, 'input>) -> Option<Node<'a, 'input>> {
    let parent = node
        .parent_element()
        .filter(|parent| parent.has_tag_name("switch"))?;
    let mut siblings = parent.children().filter(Node::is_element);
    if siblings.next()? != node {
        return None;
    }
    let fallback = siblings.next().filter(|child| child.has_tag_name("text"))?;
    siblings.next().is_none().then_some(fallback)
}

fn normalize_plain_text(text: &str) -> Option<String> {
    let normalized = text
        .replace('\u{a0}', " ")
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ");
    (!normalized.is_empty()).then_some(normalized)
}
fn fallback_range(node: Node<'_, '_>) -> Result<Range<usize>, String> {
    let parent = node
        .parent_element()
        .filter(|parent| parent.has_tag_name("switch"))
        .ok_or_else(|| "Draw.io rich label has no SVG switch".to_owned())?;
    let mut fallback = parent
        .children()
        .filter(Node::is_element)
        .skip_while(|child| *child != node)
        .skip(1);
    let first = fallback
        .next()
        .filter(|child| child.has_tag_name("text"))
        .ok_or_else(|| "Draw.io rich label has no SVG text fallback".to_owned())?;
    let mut end = first.range().end;
    for next in fallback {
        if !next.has_tag_name("text") {
            return Err("unexpected Draw.io rich label fallback".to_owned());
        }
        end = next.range().end;
    }
    Ok(first.range().start..end)
}

fn apply_edits(mut svg: String, edits: Vec<LabelEdit>) -> Result<String, String> {
    if edits.windows(2).any(|pair| pair[0].0.end > pair[1].0.start) {
        return Err("overlapping Draw.io rich label fallbacks".to_owned());
    }
    for (range, replacement) in edits.into_iter().rev() {
        svg.replace_range(range, &replacement);
    }
    Ok(svg)
}

#[cfg(test)]
#[path = "rich_labels_tests.rs"]
mod tests;
