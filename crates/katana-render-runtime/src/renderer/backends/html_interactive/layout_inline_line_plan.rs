use super::super::super::html_document::HtmlDocumentNode;
use super::super::style::CssStyle;
use super::line_metrics::InlineLineMetrics;
use std::collections::HashSet;

#[path = "layout_inline_line_plan_builder.rs"]
mod builder;
#[cfg(test)]
#[path = "layout_inline_line_plan_tests.rs"]
mod tests;
use builder::LinePlanBuilder;

pub(super) struct InlineLinePlan {
    metrics: Vec<InlineLineMetrics>,
    offsets: Vec<f32>,
    single_text_run: bool,
    has_atomic_or_block: bool,
    pub(super) root_style: CssStyle,
    line_widths: Vec<f32>,
}

impl InlineLinePlan {
    pub(super) fn for_run(
        nodes: &[HtmlDocumentNode],
        inherited: &CssStyle,
        clickable: &HashSet<u64>,
        width: f32,
    ) -> Self {
        Self::with_nested_strut(nodes, inherited, clickable, width, inherited)
    }

    pub(super) fn has_single_text_run(&self) -> bool {
        self.single_text_run
    }

    pub(super) fn supports_run_alignment(&self) -> bool {
        !self.has_atomic_or_block && !self.single_text_run
    }

    pub(super) fn visual_line_width(&self, index: usize) -> Option<f32> {
        self.line_widths.get(index).copied()
    }

    pub(super) fn with_nested_strut(
        nodes: &[HtmlDocumentNode],
        inherited: &CssStyle,
        clickable: &HashSet<u64>,
        width: f32,
        root_style: &CssStyle,
    ) -> Self {
        let mut builder = LinePlanBuilder::new(root_style, width);
        builder.add_nodes(nodes, inherited, clickable, None);
        builder.finish_line();
        let mut offsets = vec![0.0];
        let mut offset = 0.0;
        for metrics in &builder.completed_metrics {
            offset += metrics.height().unwrap_or(root_style.line_height);
            offsets.push(offset);
        }
        Self {
            metrics: builder.completed_metrics,
            offsets,
            single_text_run: builder.text_runs == 1 && !builder.has_atomic_or_block,
            has_atomic_or_block: builder.has_atomic_or_block,
            root_style: root_style.clone(),
            line_widths: builder.line_widths,
        }
    }

    pub(super) fn metrics(&self, index: usize) -> Option<&InlineLineMetrics> {
        self.metrics.get(index)
    }

    pub(super) fn advance(&self, index: usize, count: usize) -> Option<f32> {
        Some(self.offsets.get(index + count)? - self.offsets.get(index)?)
    }
}

#[cfg(test)]
#[path = "layout_inline_line_plan_parsed_dom_regression_tests.rs"]
mod parsed_dom_regression_tests;
