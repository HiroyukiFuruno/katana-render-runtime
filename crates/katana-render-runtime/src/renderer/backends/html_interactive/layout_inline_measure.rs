use super::super::super::html_document::HtmlDocumentNode;
use super::super::constants::MIN_LAYOUT_WIDTH;
use super::super::document::node_text;
use super::super::style::CssStyle;
use super::super::text_metrics::text_width;

#[path = "layout_inline_measure_alignment.rs"]
mod alignment;

pub(in crate::renderer::backends::html_interactive) struct InlineMeasurement;

impl InlineMeasurement {
    pub(in crate::renderer::backends::html_interactive) fn node_width(
        node: &HtmlDocumentNode,
        inherited: &CssStyle,
        available: f32,
    ) -> Option<f32> {
        match node {
            HtmlDocumentNode::Text(text) => Some(Self::text_width(text, inherited).min(available)),
            HtmlDocumentNode::Element {
                tag,
                attributes,
                children,
                ..
            } => Self::element_width(tag, attributes, children, inherited, available),
        }
    }

    fn element_width(
        tag: &str,
        attributes: &[(String, String)],
        children: &[HtmlDocumentNode],
        inherited: &CssStyle,
        available: f32,
    ) -> Option<f32> {
        let mut style = CssStyle::from_element(tag, attributes, inherited);
        style.resolve_margin_against_inline_size(available);
        style.resolve_text_line_height(children);
        if !style.inline_block || style.display == taffy::style::Display::None {
            return None;
        }
        if tag == "a" && style.width.is_none() && style.max_width.is_none() {
            let box_width = style.intrinsic_outer_width(
                super::super::layout_text::link_intrinsic_content_width(children, &style),
            );
            return Some(
                (box_width + style.margin_left + style.margin_right)
                    .min(available)
                    .max(MIN_LAYOUT_WIDTH),
            );
        }
        Some(Self::inline_element_width(children, &style, available))
    }

    pub(super) fn inline_element_width(
        children: &[HtmlDocumentNode],
        style: &CssStyle,
        available: f32,
    ) -> f32 {
        let available_box =
            (available - style.margin_left - style.margin_right).max(MIN_LAYOUT_WIDTH);
        let box_width = Self::content_box_width(children, style, available_box);
        (box_width + style.margin_left + style.margin_right)
            .min(available)
            .max(MIN_LAYOUT_WIDTH)
    }

    pub(in crate::renderer::backends::html_interactive) fn content_box_width(
        children: &[HtmlDocumentNode],
        style: &CssStyle,
        available: f32,
    ) -> f32 {
        if style.width.is_some() || style.max_width.is_some() {
            style.box_width(available)
        } else {
            let content = children
                .iter()
                .map(|child| {
                    Self::node_width(child, style, available).unwrap_or_else(|| {
                        Self::text_width(&node_text(std::slice::from_ref(child)), style)
                    })
                })
                .sum::<f32>();
            style.intrinsic_outer_width(content)
        }
    }

    pub(in crate::renderer::backends::html_interactive) fn text_width(
        text: &str,
        style: &CssStyle,
    ) -> f32 {
        text_width(
            &super::super::layout_text::collapsed_inline_whitespace(text),
            style,
        )
    }

    pub(super) fn visible_line<'a>(line: &'a str, style: &CssStyle) -> (f32, &'a str) {
        let visible = line.trim_start_matches(super::super::layout_text::is_css_whitespace);
        let leading = &line[..line.len() - visible.len()];
        (text_width(leading, style), visible)
    }
}

#[cfg(test)]
mod tests {
    use super::{CssStyle, HtmlDocumentNode, InlineMeasurement};
    use crate::renderer::backends::html_interactive::style::CssTextAlign;
    use std::collections::HashSet;

    #[test]
    fn border_box_auto_inline_size_keeps_padding_but_explicit_size_is_outer() {
        let inherited = CssStyle::browser_default();
        let auto = CssStyle::from_attributes(
            &[(
                "style".to_string(),
                "display:inline-block;box-sizing:border-box;padding:4px 10px".to_string(),
            )],
            &inherited,
        );
        assert_eq!(
            InlineMeasurement::content_box_width(&[], &auto, 200.0),
            20.0
        );
        let explicit = CssStyle::from_attributes(
            &[(
                "style".to_string(),
                "display:inline-block;box-sizing:border-box;padding:4px 10px;width:80px"
                    .to_string(),
            )],
            &inherited,
        );
        assert_eq!(
            InlineMeasurement::content_box_width(&[], &explicit, 200.0),
            80.0
        );
    }

    #[test]
    fn end_aligned_inline_run_starts_after_available_space() {
        let nodes = [HtmlDocumentNode::Text("short".to_string())];
        let mut style = CssStyle::browser_default();
        style.text_align = CssTextAlign::End;

        assert!(
            InlineMeasurement::run_start_x(&nodes, 10.0, 200.0, &style, &HashSet::new()) > 100.0
        );
    }

    #[test]
    fn justify_starts_at_origin_and_hidden_nodes_do_not_affect_centering() {
        const WIDTH: f32 = 200.0;
        const ORIGIN: f32 = 10.0;
        let visible = HtmlDocumentNode::Text("visible".to_string());
        let nodes = [
            HtmlDocumentNode::Element {
                node_id: 1,
                tag: "span".to_string(),
                attributes: vec![("style".to_string(), "display:none".to_string())],
                children: vec![HtmlDocumentNode::Text("long hidden content".to_string())],
            },
            visible.clone(),
        ];
        let mut style = CssStyle::browser_default();
        style.text_align = CssTextAlign::Justify;
        assert_eq!(
            InlineMeasurement::run_start_x(&nodes, ORIGIN, WIDTH, &style, &HashSet::new()),
            ORIGIN
        );
        style.text_align = CssTextAlign::Center;
        assert_eq!(
            InlineMeasurement::run_start_x(&nodes, ORIGIN, WIDTH, &style, &HashSet::new()),
            InlineMeasurement::run_start_x(&[visible], ORIGIN, WIDTH, &style, &HashSet::new())
        );
    }

    #[test]
    fn start_aligned_inline_run_skips_width_and_style_measurements() {
        let nodes = [
            HtmlDocumentNode::Text("short".to_string()),
            HtmlDocumentNode::Element {
                node_id: 1,
                tag: "span".to_string(),
                attributes: Vec::new(),
                children: vec![HtmlDocumentNode::Text("inline".to_string())],
            },
        ];
        let style = CssStyle::browser_default();
        let _cache = super::super::super::text_metrics::TextMeasurementCacheScope::enter();
        let mut diagnostic =
            super::super::super::text_measurement_diagnostic::TextMeasurementDiagnosticScope::enter(
                true,
            );

        assert_eq!(
            InlineMeasurement::run_start_x(&nodes, 10.0, 200.0, &style, &HashSet::new()),
            10.0
        );
        let stats = diagnostic.finish();
        assert_eq!((stats.style_calls, stats.lookups, stats.misses), (0, 0, 0));
    }

    #[test]
    fn center_aligned_inline_run_uses_measured_width() {
        let nodes = [HtmlDocumentNode::Text("short".to_string())];
        let mut style = CssStyle::browser_default();
        style.text_align = CssTextAlign::Center;
        let expected_width = InlineMeasurement::text_width("short", &style);

        assert_eq!(
            InlineMeasurement::run_start_x(&nodes, 10.0, 200.0, &style, &HashSet::new()),
            10.0 + (200.0 - expected_width) / 2.0
        );
    }

    #[test]
    fn right_aligned_nested_inline_uses_first_visual_line_width() {
        let nodes = [
            plain_inline_element(
                1,
                "span",
                vec![
                    HtmlDocumentNode::Text("Title".to_string()),
                    plain_inline_element(2, "br", Vec::new()),
                    HtmlDocumentNode::Text("long second line".to_string()),
                ],
            ),
            plain_inline_element(3, "span", vec![HtmlDocumentNode::Text("tail".to_string())]),
        ];
        let mut style = CssStyle::browser_default();
        style.text_align = CssTextAlign::End;
        let first_line = InlineMeasurement::text_width("Title", &style);
        assert_eq!(
            InlineMeasurement::run_start_x(&nodes, 10.0, 200.0, &style, &HashSet::new()),
            10.0 + (200.0 - first_line)
        );
    }

    fn plain_inline_element(
        node_id: u64,
        tag: &str,
        children: Vec<HtmlDocumentNode>,
    ) -> HtmlDocumentNode {
        HtmlDocumentNode::Element {
            node_id,
            tag: tag.to_string(),
            attributes: Vec::new(),
            children,
        }
    }

    #[test]
    fn inline_parent_intrinsic_width_includes_descendant_padding_and_margins() -> Result<(), String>
    {
        let node = HtmlDocumentNode::Element {
            node_id: 1,
            tag: "li".to_string(),
            attributes: vec![("style".to_string(), "display:inline".to_string())],
            children: vec![HtmlDocumentNode::Element {
                node_id: 2,
                tag: "a".to_string(),
                attributes: vec![(
                    "style".to_string(),
                    "display:inline;padding:3px 7px;margin:3px".to_string(),
                )],
                children: vec![HtmlDocumentNode::Text("Active".to_string())],
            }],
        };
        let style = CssStyle::browser_default();
        let width = InlineMeasurement::node_width(&node, &style, 300.0)
            .ok_or("inline width was missing")?;

        assert!(width > InlineMeasurement::text_width("Active", &style) + 15.0);
        Ok(())
    }
}
