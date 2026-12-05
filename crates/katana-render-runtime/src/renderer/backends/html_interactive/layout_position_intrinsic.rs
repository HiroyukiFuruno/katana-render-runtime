use super::super::super::html_document::HtmlDocumentNode;
use super::super::layout_flow_measure::{intrinsic_text_width, longest_unbreakable_width};
use super::super::layout_inline::InlineMeasurement;
use super::super::style::{CssLength, CssPosition, CssStyle, CssTaffyLengthAuto};
use taffy::prelude::Display;

#[path = "layout_position_intrinsic_input.rs"]
mod input;

use input::{InlineEdges, IntrinsicAggregate, PositionedIntrinsicContribution};

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct PositionedIntrinsicWidths {
    pub(super) min_content: f32,
    pub(super) max_content: f32,
}

pub(super) fn positioned_intrinsic_widths(
    children: &[HtmlDocumentNode],
    inherited: &CssStyle,
) -> Option<PositionedIntrinsicWidths> {
    positioned_intrinsic_contribution(children, inherited).map(|value| value.widths)
}

fn positioned_intrinsic_contribution(
    children: &[HtmlDocumentNode],
    inherited: &CssStyle,
) -> Option<PositionedIntrinsicContribution> {
    if !inherited
        .text_wrap_provenance
        .supports_positioned_intrinsic_widths()
    {
        return None;
    }
    let mut aggregate = IntrinsicAggregate::default();
    for child in children {
        match positioned_child_widths(child, inherited)? {
            Some((widths, inline, edges)) if inline => {
                aggregate.push_inline(widths, edges, inherited)
            }
            Some((widths, _, _)) => aggregate.push_block(widths),
            None => {}
        }
    }
    Some(aggregate.finish())
}

fn positioned_child_widths(
    node: &HtmlDocumentNode,
    inherited: &CssStyle,
) -> Option<Option<(PositionedIntrinsicWidths, bool, InlineEdges)>> {
    match node {
        HtmlDocumentNode::Text(text) => Some(Some(positioned_text_widths(node, text, inherited))),
        HtmlDocumentNode::Element {
            tag,
            attributes,
            children,
            ..
        } => positioned_element_node_widths(tag, attributes, children, inherited),
    }
}

fn positioned_text_widths(
    node: &HtmlDocumentNode,
    text: &str,
    style: &CssStyle,
) -> (PositionedIntrinsicWidths, bool, InlineEdges) {
    (
        PositionedIntrinsicWidths {
            min_content: longest_unbreakable_width(text, style),
            max_content: intrinsic_text_width(node, style),
        },
        true,
        text_edges(text, style),
    )
}

fn positioned_element_node_widths(
    tag: &str,
    attributes: &[(String, String)],
    children: &[HtmlDocumentNode],
    inherited: &CssStyle,
) -> Option<Option<(PositionedIntrinsicWidths, bool, InlineEdges)>> {
    let style = CssStyle::from_element(tag, attributes, inherited);
    if !style
        .text_wrap_provenance
        .supports_positioned_intrinsic_widths()
    {
        return None;
    }
    if style.inline_block && style.white_space != inherited.white_space {
        return None;
    }
    positioned_element_widths(tag, children, style)
}

fn text_edges(text: &str, style: &CssStyle) -> InlineEdges {
    let space_width = || InlineMeasurement::text_width(" ", style);
    InlineEdges {
        leading_space: text
            .chars()
            .next()
            .filter(|character| is_css_whitespace(*character))
            .map(|_| space_width()),
        trailing_space: text
            .chars()
            .next_back()
            .filter(|character| is_css_whitespace(*character))
            .map(|_| space_width()),
        has_content: text.chars().any(|character| !is_css_whitespace(character)),
    }
}

fn is_css_whitespace(character: char) -> bool {
    matches!(character, ' ' | '\t' | '\n' | '\r' | '\u{000c}')
}

fn positioned_element_widths(
    tag: &str,
    children: &[HtmlDocumentNode],
    style: CssStyle,
) -> Option<Option<(PositionedIntrinsicWidths, bool, InlineEdges)>> {
    if matches!(style.position, CssPosition::Absolute | CssPosition::Fixed)
        || style.display == Display::None
    {
        return Some(None);
    }
    if !supported_child(tag, &style) {
        return None;
    }
    positioned_supported_element_widths(children, style).map(Some)
}

fn positioned_supported_element_widths(
    children: &[HtmlDocumentNode],
    style: CssStyle,
) -> Option<(PositionedIntrinsicWidths, bool, InlineEdges)> {
    let contribution = positioned_intrinsic_contribution(children, &style)?;
    let widths = contribution.widths;
    let outer_width = style.intrinsic_outer_width(0.0) + style.margin_left + style.margin_right;
    let edges = InlineEdges {
        has_content: contribution.edges.has_content || outer_width != 0.0,
        ..contribution.edges
    };
    Some((
        PositionedIntrinsicWidths {
            min_content: style.intrinsic_outer_width(widths.min_content)
                + style.margin_left
                + style.margin_right,
            max_content: style.intrinsic_outer_width(widths.max_content)
                + style.margin_left
                + style.margin_right,
        },
        style.inline_block,
        edges,
    ))
}

fn supported_child(tag: &str, style: &CssStyle) -> bool {
    !matches!(tag, "img" | "input" | "select" | "textarea" | "button")
        && !matches!(style.display, Display::Flex | Display::Grid)
        && !style.explicit_width
        && style.width.is_none()
        && style.min_width.is_none()
        && style.max_width.is_none()
        && !has_percentage_box_override(style)
}

fn has_percentage_box_override(style: &CssStyle) -> bool {
    style
        .taffy_box_overrides
        .padding
        .iter()
        .flatten()
        .any(|value| matches!(value, CssLength::Percent(_)))
        || style
            .taffy_box_overrides
            .margin
            .iter()
            .flatten()
            .any(|value| matches!(value, CssTaffyLengthAuto::Length(CssLength::Percent(_))))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn node(style: &str, text: &str) -> HtmlDocumentNode {
        HtmlDocumentNode::Element {
            node_id: 1,
            tag: "span".into(),
            attributes: vec![("style".into(), style.into())],
            children: vec![HtmlDocumentNode::Text(text.into())],
        }
    }
    fn style(value: &str) -> CssStyle {
        CssStyle::from_attributes(
            &[("style".into(), value.into())],
            &CssStyle::browser_default(),
        )
    }
    #[test]
    fn unicode_nowrap_and_out_of_flow_are_measured_or_excluded() {
        let normal = positioned_intrinsic_widths(&[node("", "日本語 abcdef")], &style(""));
        let nowrap = positioned_intrinsic_widths(
            &[node("white-space:nowrap", "日本語 abcdef")],
            &style("white-space:nowrap"),
        );
        let oof = positioned_intrinsic_widths(&[node("position:absolute", "ignored")], &style(""));
        assert!(normal.is_some_and(|v| v.max_content >= v.min_content));
        assert!(nowrap.is_some_and(|v| v.min_content == v.max_content));
        assert_eq!(
            oof,
            Some(PositionedIntrinsicWidths {
                min_content: 0.0,
                max_content: 0.0
            })
        );
    }
    #[test]
    fn percentage_and_non_normal_white_space_are_rejected() {
        assert!(positioned_intrinsic_widths(&[node("padding:10%", "x")], &style("")).is_none());
        assert!(positioned_intrinsic_widths(&[node("margin:10%", "x")], &style("")).is_none());
        assert!(positioned_intrinsic_widths(&[node("white-space:pre", "x")], &style("")).is_none());
        assert!(
            positioned_intrinsic_widths(&[node("width:min-content", "x")], &style("")).is_none()
        );
    }

    #[test]
    fn unsupported_nested_control_rejects_ancestor_intrinsic_measurement() {
        let children = [HtmlDocumentNode::Element {
            node_id: 1,
            tag: "span".into(),
            attributes: Vec::new(),
            children: vec![HtmlDocumentNode::Element {
                node_id: 2,
                tag: "button".into(),
                attributes: Vec::new(),
                children: vec![HtmlDocumentNode::Text("Continue".into())],
            }],
        }];
        assert!(positioned_intrinsic_widths(&children, &style("")).is_none());
    }

    #[test]
    fn inline_boundary_whitespace_contributes_once_to_max_content() {
        let inherited = style("");
        let (expected, no_space, space) = inline_boundary_metrics(&inherited);
        for (name, children) in [
            ("trailing-span", vec![node("", "A "), node("", "B")]),
            (
                "text-node",
                vec![
                    node("", "A"),
                    HtmlDocumentNode::Text(" \n".into()),
                    node("", "B"),
                ],
            ),
        ] {
            assert_inline_boundary_width(name, &children, &inherited, expected, no_space, space);
        }
    }

    #[test]
    fn nowrap_boundary_spaces_contribute_to_both_intrinsic_widths() {
        let inherited = style("white-space:nowrap");
        let children = [
            node("white-space:nowrap", "A "),
            node("white-space:nowrap", "B"),
        ];
        let (expected, _, _) = inline_boundary_metrics(&inherited);
        assert!(
            positioned_intrinsic_widths(&children, &inherited).is_some_and(|widths| {
                (widths.min_content - expected).abs() <= f32::EPSILON
                    && (widths.max_content - expected).abs() <= f32::EPSILON
            })
        );
    }

    fn inline_boundary_metrics(style: &CssStyle) -> (f32, f32, f32) {
        let first = InlineMeasurement::text_width("A", style);
        let space = InlineMeasurement::text_width(" ", style);
        let second = InlineMeasurement::text_width("B", style);
        (first + space + second, first + second, space)
    }

    fn assert_inline_boundary_width(
        name: &str,
        children: &[HtmlDocumentNode],
        style: &CssStyle,
        expected: f32,
        no_space: f32,
        space: f32,
    ) {
        assert!(
            positioned_intrinsic_widths(children, style).is_some_and(|widths| {
                (widths.max_content - expected).abs() <= f32::EPSILON
                    && widths.max_content > no_space
                    && widths.max_content < expected + space
            }),
            "ordinary inline boundary whitespace must be supported: {name}"
        );
    }

    #[test]
    fn child_white_space_override_is_rejected_when_parent_nowrap() {
        assert!(
            positioned_intrinsic_widths(
                &[node("white-space:normal", "A B")],
                &style("white-space:nowrap")
            )
            .is_none()
        );
    }

    #[test]
    fn japanese_min_content_uses_css_line_break_opportunities() {
        let widths =
            positioned_intrinsic_widths(&[HtmlDocumentNode::Text("日本語".into())], &style(""));
        assert!(widths.is_some_and(|widths| widths.min_content < widths.max_content));
    }

    #[test]
    fn target_and_inherited_text_wrap_provenance_are_rejected() {
        let children = [HtmlDocumentNode::Text("x".into())];
        assert!(positioned_intrinsic_widths(&children, &style("white-space:pre-wrap")).is_none());
        assert!(positioned_intrinsic_widths(&children, &style("text-wrap:balance")).is_none());

        let ancestor = style("text-wrap-mode:nowrap");
        let target = CssStyle::from_element("span", &[], &ancestor);
        assert!(positioned_intrinsic_widths(&children, &target).is_none());
    }

    #[test]
    fn nowrap_inline_run_uses_max_content_and_child_margins() {
        let children = [
            node("margin-left:3px;margin-right:5px", "abc"),
            node("margin-left:7px", "def"),
        ];
        let widths = positioned_intrinsic_widths(&children, &style("white-space:nowrap"));
        assert!(widths.is_some_and(|value| value.min_content == value.max_content));
        assert!(widths.is_some_and(|value| value.max_content >= 15.0));
    }
}
