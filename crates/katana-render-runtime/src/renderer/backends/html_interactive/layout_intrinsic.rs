use super::super::super::html_document::HtmlDocumentNode;
use super::super::layout_flow_axis::logical_flex_direction;
use super::super::layout_media::intrinsic_image_width;
use super::super::layout_text::collapsed_anonymous_text;
use super::super::style::CssStyle;
use super::super::text_metrics::text_width as measured_text_width;
use taffy::prelude::Display;

#[path = "layout_intrinsic_vertical.rs"]
mod vertical;

pub(in crate::renderer::backends::html_interactive) fn is_layout_item(
    node: &HtmlDocumentNode,
) -> bool {
    !matches!(node, HtmlDocumentNode::Text(text) if text.trim().is_empty())
}

pub(in crate::renderer::backends::html_interactive) fn intrinsic_text_width(
    node: &HtmlDocumentNode,
    style: &CssStyle,
) -> f32 {
    intrinsic_styled_node_width(node, style, style.viewport_width)
}

pub(in crate::renderer::backends::html_interactive) fn intrinsic_layout_width(
    node: &HtmlDocumentNode,
    style: &CssStyle,
    available: f32,
) -> f32 {
    if let Some(width) = intrinsic_image_width(node, available, style) {
        return width;
    }
    match node {
        HtmlDocumentNode::Text(text) => measured_text_width(&collapsed_anonymous_text(text), style),
        HtmlDocumentNode::Element { children, .. } => {
            if let Some(width) = vertical::vertical_plan_width(children, style) {
                return width;
            }
            if style.display != Display::Flex {
                style.intrinsic_outer_width(intrinsic_inline_children_width(
                    children, style, available,
                ))
            } else {
                style
                    .intrinsic_outer_width(intrinsic_flex_content_width(children, style, available))
            }
        }
    }
}

fn intrinsic_flex_content_width(
    children: &[HtmlDocumentNode],
    style: &CssStyle,
    available: f32,
) -> f32 {
    let widths = children
        .iter()
        .filter_map(|child| intrinsic_flex_child_width(child, style, available))
        .collect::<Vec<_>>();
    if matches!(
        logical_flex_direction(style),
        taffy::style::FlexDirection::Column | taffy::style::FlexDirection::ColumnReverse
    ) {
        widths.into_iter().reduce(f32::max).unwrap_or(0.0)
    } else {
        let gaps =
            widths.len().saturating_sub(1) as f32 * style.flow_column_gap.unwrap_or(style.gap);
        widths.into_iter().sum::<f32>() + gaps
    }
}

fn intrinsic_inline_children_width(
    children: &[HtmlDocumentNode],
    inherited: &CssStyle,
    available: f32,
) -> f32 {
    let mut maximum = 0.0_f32;
    let mut inline_run = 0.0_f32;
    for child in children {
        if matches!(
            child,
            HtmlDocumentNode::Element { tag, .. } if tag == "br"
        ) {
            maximum = maximum.max(inline_run);
            inline_run = 0.0;
            continue;
        }
        let style = child_style(child, inherited);
        if style.display == Display::None {
            continue;
        }
        let width = intrinsic_inline_child_width(child, &style, available);
        if matches!(child, HtmlDocumentNode::Text(_)) || style.inline_block {
            inline_run += width;
        } else {
            maximum = maximum.max(inline_run).max(width);
            inline_run = 0.0;
        }
    }
    maximum.max(inline_run)
}

fn intrinsic_inline_child_width(node: &HtmlDocumentNode, style: &CssStyle, available: f32) -> f32 {
    let content = if let HtmlDocumentNode::Text(text) = node {
        measured_text_width(&collapsed_inline_text(text), style)
    } else {
        intrinsic_styled_node_width(node, style, available)
    };
    content + style.margin_left + style.margin_right
}

fn collapsed_inline_text(text: &str) -> String {
    let collapsed = text
        .split([' ', '\t', '\n', '\r', '\u{000c}'])
        .filter(|part| !part.is_empty())
        .collect::<Vec<_>>()
        .join(" ");
    if collapsed.is_empty() {
        return collapsed;
    }
    let leading = text
        .chars()
        .next()
        .is_some_and(|character| matches!(character, ' ' | '\t' | '\n' | '\r' | '\u{000c}'));
    let trailing = text
        .chars()
        .next_back()
        .is_some_and(|character| matches!(character, ' ' | '\t' | '\n' | '\r' | '\u{000c}'));
    format!(
        "{}{}{}",
        if leading { " " } else { "" },
        collapsed,
        if trailing { " " } else { "" }
    )
}

fn intrinsic_styled_node_width(node: &HtmlDocumentNode, style: &CssStyle, available: f32) -> f32 {
    if let Some(width) = style.explicit_width(available) {
        return width;
    }
    if let Some(width) = intrinsic_image_width(node, available, style) {
        return width;
    }
    let measured = match node {
        HtmlDocumentNode::Text(text) => measured_text_width(&collapsed_anonymous_text(text), style),
        HtmlDocumentNode::Element { children, .. } => {
            style.intrinsic_outer_width(intrinsic_inline_children_width(children, style, available))
        }
    };
    style.max_width.map_or(measured, |maximum| {
        measured.min(style.outer_width(maximum.resolve(available)))
    })
}

fn child_style(node: &HtmlDocumentNode, inherited: &CssStyle) -> CssStyle {
    match node {
        HtmlDocumentNode::Element {
            tag, attributes, ..
        } => CssStyle::from_element(tag, attributes, inherited),
        HtmlDocumentNode::Text(_) => inherited.inherited_text_style(),
    }
}

fn intrinsic_flex_child_width(
    node: &HtmlDocumentNode,
    inherited: &CssStyle,
    available: f32,
) -> Option<f32> {
    if !is_layout_item(node) {
        return None;
    }
    let style = child_style(node, inherited);
    if style.display == Display::None {
        return None;
    }
    let width = style
        .explicit_width(available)
        .unwrap_or_else(|| intrinsic_layout_width(node, &style, available));
    Some(width + style.margin_left + style.margin_right)
}

#[path = "layout_min_content.rs"]
mod min_content;

pub(in crate::renderer::backends::html_interactive) use min_content::longest_unbreakable_width;

pub(in crate::renderer::backends::html_interactive) fn min_content_text_width(
    node: &HtmlDocumentNode,
    style: &CssStyle,
) -> f32 {
    min_content::min_content_node_width(node, style)
}

#[cfg(test)]
mod tests {
    use super::{
        CssStyle, Display, HtmlDocumentNode, intrinsic_layout_width, intrinsic_styled_node_width,
        intrinsic_text_width, measured_text_width, min_content_text_width, vertical,
    };

    #[test]
    fn descendant_max_width_limits_parent_intrinsic_size() {
        let node = element(
            "div",
            "",
            vec![element(
                "p",
                "max-width:40px",
                vec![HtmlDocumentNode::Text(
                    "A long description that must wrap".to_string(),
                )],
            )],
        );
        assert_eq!(
            intrinsic_layout_width(&node, &CssStyle::browser_default(), 400.0),
            40.0
        );
    }

    fn element(tag: &str, style: &str, children: Vec<HtmlDocumentNode>) -> HtmlDocumentNode {
        HtmlDocumentNode::Element {
            node_id: 1,
            tag: tag.to_string(),
            attributes: vec![("style".to_string(), style.to_string())],
            children,
        }
    }

    #[test]
    fn flex_column_intrinsic_width_uses_widest_child() {
        let node = element(
            "div",
            "",
            vec![
                HtmlDocumentNode::Text("short".to_string()),
                HtmlDocumentNode::Text("considerably wider".to_string()),
            ],
        );
        let mut style = CssStyle::browser_default();
        style.display = Display::Flex;
        style.flex_direction = taffy::style::FlexDirection::Column;

        assert!(intrinsic_layout_width(&node, &style, 400.0) > 100.0);
    }

    #[test]
    fn anonymous_text_intrinsic_width_collapses_html_whitespace() {
        let style = CssStyle::browser_default();
        let node = HtmlDocumentNode::Text("\n  Section\t title\n".to_string());

        assert_eq!(
            intrinsic_text_width(&node, &style),
            measured_text_width("Section title", &style)
        );
    }

    #[test]
    fn inline_text_intrinsic_width_preserves_collapsed_boundary_spaces() {
        let style = CssStyle::browser_default();
        let node = element("span", "", vec![HtmlDocumentNode::Text(" / ".to_string())]);

        assert_eq!(
            intrinsic_styled_node_width(&node, &style, 300.0),
            measured_text_width(" / ", &style)
        );
    }

    #[test]
    fn inline_intrinsic_width_skips_hidden_and_flushes_block_children() {
        let node = element(
            "div",
            "",
            vec![
                element(
                    "span",
                    "display: none",
                    vec![HtmlDocumentNode::Text("hidden".into())],
                ),
                HtmlDocumentNode::Text("inline".to_string()),
                element(
                    "div",
                    "",
                    vec![HtmlDocumentNode::Text("block content".into())],
                ),
            ],
        );

        assert!(intrinsic_layout_width(&node, &CssStyle::browser_default(), 400.0) > 50.0);
    }

    #[test]
    fn nowrap_nested_inline_intrinsic_width_uses_widest_explicit_line() {
        let text = "external\u{00a0}threat\u{00a0}10";
        let span_style = "display:inline-block;white-space:nowrap;font-size:15px";
        let nested = element(
            "div",
            "font-size:0",
            vec![element(
                "span",
                span_style,
                vec![
                    HtmlDocumentNode::Text("first".to_string()),
                    element("br", "", Vec::new()),
                    HtmlDocumentNode::Text(text.to_string()),
                ],
            )],
        );
        let style = CssStyle::from_element(
            "span",
            &[("style".to_string(), span_style.to_string())],
            &CssStyle::browser_default(),
        );
        assert_eq!(
            intrinsic_layout_width(&nested, &CssStyle::browser_default(), 400.0),
            measured_text_width(text, &style)
        );
    }

    #[test]
    fn styled_image_uses_png_intrinsic_width() {
        let source = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB";
        let node = HtmlDocumentNode::Element {
            node_id: 1,
            tag: "img".to_string(),
            attributes: vec![("src".to_string(), source.to_string())],
            children: Vec::new(),
        };

        assert_eq!(
            intrinsic_styled_node_width(&node, &CssStyle::browser_default(), 100.0),
            1.0
        );
    }

    #[test]
    fn element_min_content_width_recurses_through_children() {
        let node = element(
            "span",
            "padding: 2px",
            vec![HtmlDocumentNode::Text("longest-word".to_string())],
        );

        let style = CssStyle::browser_default();
        let expected =
            measured_text_width("longest-", &style).max(measured_text_width("word", &style));
        assert_eq!(min_content_text_width(&node, &style), expected);
    }

    #[test]
    fn nowrap_min_content_keeps_nested_inline_run_together() {
        let style = CssStyle::from_attributes(
            &[(
                "style".to_string(),
                "white-space:nowrap;font-size:15px".to_string(),
            )],
            &CssStyle::browser_default(),
        );
        let node = element(
            "span",
            "white-space:nowrap;font-size:15px",
            vec![
                HtmlDocumentNode::Text("- external ".to_string()),
                element(
                    "span",
                    "",
                    vec![HtmlDocumentNode::Text("threat".to_string())],
                ),
                HtmlDocumentNode::Text(" 10".to_string()),
            ],
        );
        assert_eq!(
            min_content_text_width(&node, &style),
            intrinsic_layout_width(&node, &style, style.viewport_width)
        );
    }

    #[test]
    fn vertical_intrinsic_width_propagates_nested_wrapper_height() {
        let style = CssStyle::from_element(
            "div",
            &[("style".to_string(), "writing-mode:vertical-rl".to_string())],
            &CssStyle::browser_default(),
        );
        let children = vec![element(
            "div",
            "display:inline-block;height:190px",
            vec![element(
                "p",
                "",
                vec![HtmlDocumentNode::Text("wrapped text".into())],
            )],
        )];
        let expected = vertical::plan_width_for_test(&children, &style, 190.0);
        assert_eq!(
            vertical::vertical_plan_width(&children, &style),
            Some(expected)
        );
    }

    #[test]
    fn vertical_automatic_width_uses_height_constrained_nested_block_content() {
        let parent = CssStyle::from_element(
            "div",
            &[(
                "style".into(),
                "display:flex;writing-mode:vertical-rl;width:158px;height:200px".into(),
            )],
            &CssStyle::browser_default(),
        );
        let declaration = "box-sizing:border-box;font-size:0;text-align:left;max-height:200px;overflow:hidden;color:#ffffff";
        let children=vec![element("div", "display:inline-block;font-size:12px;font-family:Helvetica;line-height:1.2;white-space:normal;word-wrap:normal",vec![element("h1","",vec![HtmlDocumentNode::Text("Vertical - Right to Left".into())]),element("p","",vec![HtmlDocumentNode::Text("五月のしまいの日曜でした。わたくしは賑にぎやかな市の教会の鐘の音で眼をさましました。もう日はよほど登って、まわりはみんなきらきらしていました。時計を見るとちょうど六時でした。".into())])])];
        let style = CssStyle::from_element("div", &[("style".into(), declaration.into())], &parent);
        let planned = vertical::vertical_plan_width(&children, &style);
        assert!(
            planned.is_some_and(|value| (160.0..220.0).contains(&value)),
            "planned {planned:?}"
        );
        let node = element("div", declaration, children);
        assert_eq!(Some(intrinsic_layout_width(&node, &style, 158.0)), planned);
    }

    #[test]
    fn flex_item_intrinsic_width_keeps_inline_badge_padding() {
        let tag = "span".to_string();
        let attributes = vec![(
            "style".to_string(),
            "display:inline-block;padding:4px 10px".to_string(),
        )];
        let children = vec![HtmlDocumentNode::Text("要件仕様 v1".to_string())];
        let mut badge_style =
            CssStyle::from_element(&tag, &attributes, &CssStyle::browser_default());
        badge_style.resolve_text_line_height(&children);
        let badge = HtmlDocumentNode::Element {
            node_id: 1,
            tag,
            attributes,
            children,
        };
        let text_width = measured_text_width("要件仕様 v1", &badge_style);

        assert!(intrinsic_layout_width(&badge, &badge_style, 300.0) >= text_width + 20.0);
    }
}
