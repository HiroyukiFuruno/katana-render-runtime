use super::super::style::{CssClear, CssFloat};
#[path = "layout_inline_state_alignment.rs"]
mod alignment;

pub(super) struct InlineFlowState {
    pub(super) x: f32,
    pub(super) width: f32,
    pub(super) cursor_x: f32,
    pub(super) y: f32,
    pub(super) bottom: f32,
    pub(super) has_items: bool,
    pub(super) line_start_aligned: bool,
    pub(super) pending_space_width: Option<f32>,
    pub(super) baseline_offset: Option<f32>,
    pub(super) line_height: Option<f32>,
    left_float_bottom: f32,
    right_float_bottom: f32,
    line_plan: Option<super::line_plan::InlineLinePlan>,
    line_index: usize,
    pub(super) line_plan_stale: bool,
}

impl InlineFlowState {
    pub(super) fn new(x: f32, y: f32, width: f32) -> Self {
        Self {
            x,
            width,
            cursor_x: x,
            y,
            bottom: y,
            has_items: false,
            line_start_aligned: false,
            pending_space_width: None,
            baseline_offset: None,
            line_height: None,
            left_float_bottom: y,
            right_float_bottom: y,
            line_plan: None,
            line_index: 0,
            line_plan_stale: false,
        }
    }

    pub(super) fn resolve_line_metrics(
        &mut self,
        nodes: &[super::super::super::html_document::HtmlDocumentNode],
        inherited: &super::super::style::CssStyle,
        clickable: &std::collections::HashSet<u64>,
    ) {
        let plan =
            super::line_plan::InlineLinePlan::for_run(nodes, inherited, clickable, self.width);
        self.baseline_offset = plan.metrics(0).and_then(|metrics| metrics.baseline());
        self.line_height = plan.metrics(0).and_then(|metrics| metrics.height());
        self.line_plan = Some(plan);
        self.line_index = 0;
    }

    pub(super) fn has_single_text_run(&self) -> bool {
        self.line_plan
            .as_ref()
            .is_some_and(super::line_plan::InlineLinePlan::has_single_text_run)
    }

    pub(super) fn supports_run_alignment(&self) -> bool {
        self.line_plan
            .as_ref()
            .is_some_and(super::line_plan::InlineLinePlan::supports_run_alignment)
    }

    pub(super) fn resolve_nested_line_metrics(
        &mut self,
        nodes: &[super::super::super::html_document::HtmlDocumentNode],
        inherited: &super::super::style::CssStyle,
        clickable: &std::collections::HashSet<u64>,
    ) {
        let plan = self
            .line_plan
            .as_ref()
            .map(|p| p.root_style.clone())
            .map_or_else(
                || {
                    super::line_plan::InlineLinePlan::for_run(
                        nodes, inherited, clickable, self.width,
                    )
                },
                |root| {
                    super::line_plan::InlineLinePlan::with_nested_strut(
                        nodes, inherited, clickable, self.width, &root,
                    )
                },
            );
        self.baseline_offset = plan.metrics(0).and_then(|m| m.baseline());
        self.line_height = plan.metrics(0).and_then(|m| m.height());
        self.line_plan = Some(plan);
        self.line_index = 0;
    }

    pub(super) fn root_line_height(&self) -> Option<f32> {
        self.line_plan.as_ref().map(|p| p.root_style.line_height)
    }

    pub(super) fn line_advance(&self, count: usize, style: &super::super::style::CssStyle) -> f32 {
        self.line_plan
            .as_ref()
            .and_then(|plan| plan.advance(self.line_index, count))
            .unwrap_or(count as f32 * style.line_height)
    }

    pub(super) fn text_line_style(
        &self,
        index: usize,
        style: &super::super::style::CssStyle,
    ) -> super::super::style::CssStyle {
        let mut resolved = style.clone();
        if let Some(metrics) = self
            .line_plan
            .as_ref()
            .and_then(|plan| plan.metrics(self.line_index + index))
        {
            resolved.text_baseline_offset = metrics.baseline();
            resolved.line_height = metrics.height().unwrap_or(style.line_height);
        }
        resolved
    }

    pub(super) fn advance_line_index(&mut self, count: usize) {
        self.line_index += count;
    }

    pub(super) fn remember_float(&mut self, side: CssFloat, bottom: f32) {
        match side {
            CssFloat::Left => self.left_float_bottom = self.left_float_bottom.max(bottom),
            CssFloat::Right => self.right_float_bottom = self.right_float_bottom.max(bottom),
            CssFloat::None => {}
        }
    }

    pub(super) fn clearance_y(&self, clear: CssClear) -> Option<f32> {
        match clear {
            CssClear::None => None,
            CssClear::Left => Some(self.left_float_bottom),
            CssClear::Right => Some(self.right_float_bottom),
            CssClear::Both => Some(self.left_float_bottom.max(self.right_float_bottom)),
        }
    }

    pub(super) fn float_bottom(&self) -> f32 {
        self.left_float_bottom.max(self.right_float_bottom)
    }

    pub(super) fn bottom(&self) -> f32 {
        if self.has_items { self.bottom } else { self.y }
    }
}

#[cfg(test)]
mod tests {
    use super::{CssClear, CssFloat, InlineFlowState};
    use crate::renderer::backends::html_document::HtmlDocumentNode;
    use crate::renderer::backends::html_interactive::style::CssStyle;
    use std::collections::HashSet;

    #[test]
    fn clearance_tracks_left_and_right_floats_independently() {
        let mut state = InlineFlowState::new(0.0, 10.0, 100.0);
        state.remember_float(CssFloat::Left, 30.0);
        state.remember_float(CssFloat::Right, 50.0);
        state.remember_float(CssFloat::None, 100.0);
        assert_eq!(state.clearance_y(CssClear::None), None);
        assert_eq!(state.clearance_y(CssClear::Left), Some(30.0));
        assert_eq!(state.clearance_y(CssClear::Right), Some(50.0));
        assert_eq!(state.clearance_y(CssClear::Both), Some(50.0));
    }

    #[test]
    fn nested_line_metrics_initialize_an_absent_plan() {
        const WIDTH: f32 = 100.0;
        const UNKNOWN_LINE: usize = 100;
        let style = CssStyle::browser_default();
        let nodes = [HtmlDocumentNode::Text("inline text".to_string())];
        let mut state = InlineFlowState::new(0.0, 0.0, WIDTH);
        state.resolve_nested_line_metrics(&nodes, &style, &HashSet::new());
        assert_eq!(state.root_line_height(), Some(style.line_height));
        assert_eq!(state.line_index, 0);
        assert!(state.text_line_style(0, &style).line_height > 0.0);
        let fallback = state.text_line_style(UNKNOWN_LINE, &style);
        assert_eq!(fallback.line_height, style.line_height);
        assert_eq!(fallback.text_baseline_offset, style.text_baseline_offset);
    }
}
