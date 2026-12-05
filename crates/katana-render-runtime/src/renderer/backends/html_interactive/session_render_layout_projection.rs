use super::super::session::HtmlInteractiveSession;
use super::super::{HtmlBrowserError, runtime_failure};
use crate::renderer::backends::html_document::InteractiveDocumentProjection;
use std::collections::HashSet;

impl HtmlInteractiveSession {
    pub(in crate::renderer::backends::html_interactive) fn project_nodes(
        &self,
    ) -> Result<InteractiveDocumentProjection, HtmlBrowserError> {
        let focused_nodes = self.focused_node.into_iter().collect::<HashSet<_>>();
        let focus_visible_nodes = self
            .focus_visible
            .then_some(self.focused_node)
            .flatten()
            .into_iter()
            .collect::<HashSet<_>>();
        self.runtime
            .interactive_projection_at_width_with_focus(
                self.viewport.logical_width(),
                &self.hovered_nodes,
                &focused_nodes,
                &focus_visible_nodes,
            )
            .map_err(runtime_failure)
    }
}
