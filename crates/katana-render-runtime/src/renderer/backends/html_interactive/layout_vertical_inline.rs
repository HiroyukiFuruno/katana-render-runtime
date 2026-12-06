use super::super::html_document::HtmlDocumentNode;
use super::document::css_auto_linebreak_ends;
use super::layout_text::collapsed_anonymous_text;
use super::layout_vertical_columns::{ColumnItem, VerticalColumns};
use super::style::{CssStyle, CssTextOrientation, CssWhiteSpace};
use super::text_metrics::text_width;
use std::rc::Rc;
#[path = "layout_vertical_inline_children.rs"]
mod children;
#[path = "layout_vertical_orientation.rs"]
mod orientation;
#[path = "layout_vertical_inline_paint.rs"]
mod paint;
#[cfg(test)]
#[path = "layout_vertical_inline_whitespace_tests.rs"]
mod whitespace_tests;
use orientation::oriented_runs;

enum InlineEvent {
    Enter(u64),
    Leave(u64),
    Text {
        text: String,
        style: Rc<CssStyle>,
        item: ColumnItem,
        sideways: bool,
    },
}

pub(super) struct VerticalInlinePlan {
    columns: VerticalColumns,
    events: Vec<InlineEvent>,
    pending_space: Option<Rc<CssStyle>>,
    previous_block_end_margin: Option<f32>,
    inline_end: f32,
    inline_limit: f32,
}

impl VerticalInlinePlan {
    pub(super) fn new(nodes: &[HtmlDocumentNode], style: &CssStyle, limit: f32) -> Self {
        let mut plan = Self {
            columns: VerticalColumns::new(),
            events: Vec::new(),
            pending_space: None,
            previous_block_end_margin: None,
            inline_end: 0.0,
            inline_limit: limit,
        };
        plan.add_nodes(nodes, &Rc::new(style.clone()));
        plan
    }

    pub(super) fn width(&self) -> f32 {
        self.columns.block_size()
    }

    pub(super) fn height(&self) -> f32 {
        self.columns.inline_size()
    }

    fn add_nodes(&mut self, nodes: &[HtmlDocumentNode], inherited: &Rc<CssStyle>) {
        for node in nodes {
            match node {
                HtmlDocumentNode::Text(text) => self.add_text(text, inherited),
                HtmlDocumentNode::Element { tag, .. } if tag == "br" => {
                    self.columns.finish_column(inherited.line_height);
                    self.inline_end = 0.0;
                    self.pending_space = None;
                    self.previous_block_end_margin = None;
                }
                HtmlDocumentNode::Element {
                    node_id,
                    tag,
                    attributes,
                    children,
                } => self.add_element(*node_id, tag, attributes, children, inherited),
            }
        }
    }

    fn add_text(&mut self, text: &str, style: &Rc<CssStyle>) {
        if text.starts_with([' ', '\t', '\n', '\r', '\u{000c}']) {
            self.remember_space(style);
        }
        let trailing_space = text.ends_with([' ', '\t', '\n', '\r', '\u{000c}']);
        let text = collapsed_anonymous_text(text);
        if text.is_empty() {
            return;
        }
        self.previous_block_end_margin = None;
        let mut start = 0;
        for end in css_auto_linebreak_ends(&text) {
            self.add_text_segment(&text[start..end], style);
            start = end;
        }
        if trailing_space {
            self.remember_space(style);
        }
    }

    fn remember_space(&mut self, style: &Rc<CssStyle>) {
        if self.inline_end > 0.0 && self.pending_space.is_none() {
            self.pending_space = Some(Rc::clone(style));
        }
    }

    fn add_text_segment(&mut self, text: &str, style: &Rc<CssStyle>) {
        let trimmed = text.trim_end_matches(' ');
        if !trimmed.is_empty() {
            self.add_segment(trimmed, style);
        }
        if trimmed.len() != text.len() {
            self.remember_space(style);
        }
    }

    fn add_segment(&mut self, text: &str, style: &Rc<CssStyle>) {
        let runs = oriented_runs(text, style.text_flow.orientation);
        let advances: Vec<_> = runs
            .iter()
            .map(|(text, sideways)| {
                if *sideways {
                    text_width(text, style)
                } else {
                    style.font_size
                }
            })
            .collect();
        self.place_pending_space(advances.iter().sum(), style);
        for ((text, sideways), advance) in runs.into_iter().zip(advances) {
            self.place_text(text, style, advance, sideways);
        }
    }

    fn place_pending_space(&mut self, advance: f32, style: &CssStyle) {
        let pending = self.pending_space.take();
        let space_advance = pending.as_ref().map_or(0.0, |space_style| {
            if space_is_sideways(space_style) {
                text_width(" ", space_style)
            } else {
                space_style.font_size
            }
        });
        let total = advance + space_advance;
        let wraps = style.white_space != CssWhiteSpace::NoWrap
            && self.inline_end > 0.0
            && self.inline_end + total > self.inline_limit;
        if wraps {
            self.columns.finish_column(0.0);
            self.inline_end = 0.0;
        } else if let Some(space_style) = pending {
            self.columns.place(space_advance, space_style.line_height);
            self.inline_end += space_advance;
        }
    }

    fn place_text(&mut self, text: &str, style: &Rc<CssStyle>, advance: f32, sideways: bool) {
        let item = self.columns.place(advance, style.line_height);
        self.inline_end += advance;
        self.events.push(InlineEvent::Text {
            text: text.to_owned(),
            style: Rc::clone(style),
            item,
            sideways,
        });
    }
}

fn space_is_sideways(style: &CssStyle) -> bool {
    oriented_runs(" ", style.text_flow.orientation)[0].1
}

#[cfg(test)]
mod coverage_tests {
    use super::{CssStyle, HtmlDocumentNode, InlineEvent, VerticalInlinePlan};

    #[test]
    fn trailing_collapsed_whitespace_is_pending_without_creating_a_fragment() {
        let style = CssStyle::from_element(
            "div",
            &[("style".into(), "writing-mode:vertical-rl".into())],
            &CssStyle::browser_default(),
        );
        let nodes = [HtmlDocumentNode::Element {
            node_id: 1,
            tag: "span".into(),
            attributes: Vec::new(),
            children: vec![HtmlDocumentNode::Text("A  ".into())],
        }];
        let plan = VerticalInlinePlan::new(&nodes, &style, 200.0);

        let text: String = plan
            .events
            .iter()
            .filter_map(|event| match event {
                InlineEvent::Text { text, .. } => Some(text.as_str()),
                _ => None,
            })
            .collect();
        assert_eq!(text, "A");
        assert!(plan.pending_space.is_some());
    }

    #[test]
    fn nowrap_pending_space_does_not_trigger_a_column_break() {
        let style = CssStyle::from_element(
            "div",
            &[(
                "style".into(),
                "writing-mode:vertical-rl;white-space:nowrap".into(),
            )],
            &CssStyle::browser_default(),
        );
        let nodes = [HtmlDocumentNode::Element {
            node_id: 2,
            tag: "span".into(),
            attributes: Vec::new(),
            children: vec![
                HtmlDocumentNode::Text("A ".into()),
                HtmlDocumentNode::Text("B".into()),
            ],
        }];
        let plan = VerticalInlinePlan::new(&nodes, &style, 1.0);

        let columns: Vec<_> = plan
            .events
            .iter()
            .filter_map(|event| match event {
                InlineEvent::Text { item, .. } => Some(item.column),
                _ => None,
            })
            .collect();
        assert_eq!(columns, vec![0, 0]);
    }
}
