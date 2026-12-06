use super::InlineFlowState;

impl InlineFlowState {
    pub(in super::super) fn mixed_line_offset(&self, index: usize) -> f32 {
        use super::super::super::style::CssTextAlign;
        let Some(plan) = self
            .line_plan
            .as_ref()
            .filter(|plan| plan.supports_run_alignment())
        else {
            return 0.0;
        };
        let remaining = self
            .visual_line_width(index)
            .map_or(0.0, |width| (self.width - width).max(0.0));
        match plan.root_style.text_align {
            CssTextAlign::Center => remaining / 2.0,
            CssTextAlign::End => remaining,
            _ => 0.0,
        }
    }

    pub(super) fn visual_line_width(&self, index: usize) -> Option<f32> {
        self.line_plan
            .as_ref()?
            .visual_line_width(self.line_index + index)
    }

    pub(in super::super) fn align_run_start(
        &mut self,
        nodes: &[super::super::super::super::html_document::HtmlDocumentNode],
        style: &super::super::super::style::CssStyle,
        clickable: &std::collections::HashSet<u64>,
    ) {
        if !self.has_items && !self.line_start_aligned {
            if !self.supports_run_alignment() {
                self.cursor_x = super::super::InlineMeasurement::run_start_x(
                    nodes, self.x, self.width, style, clickable,
                );
            }
            self.line_start_aligned = true;
        }
    }
}
