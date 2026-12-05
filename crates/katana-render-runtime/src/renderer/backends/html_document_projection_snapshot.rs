use super::{HtmlDocument, HtmlDocumentNode, ProjectionState};
use crate::renderer::backends::html_css::StaticCss;
use std::collections::{HashMap, HashSet};

pub(in crate::renderer::backends) struct InteractiveDocumentProjection {
    pub(in crate::renderer::backends) nodes: Vec<HtmlDocumentNode>,
    pub(in crate::renderer::backends) input_author_frame_sources: HashMap<u64, String>,
}

impl HtmlDocument {
    pub(in crate::renderer::backends) fn interactive_nodes_with_styles_at_width_and_hover(
        &self,
        external_stylesheets: &HashMap<String, String>,
        viewport_width: f32,
        hovered_nodes: &HashSet<u64>,
    ) -> Vec<HtmlDocumentNode> {
        self.interactive_nodes_with_styles_at_width_and_state(
            external_stylesheets,
            viewport_width,
            ProjectionState {
                hovered: hovered_nodes,
                focused: &HashSet::new(),
                focus_visible: &HashSet::new(),
            },
        )
    }

    pub(in crate::renderer::backends) fn interactive_projection_with_styles_at_width_and_focus(
        &self,
        external_stylesheets: &HashMap<String, String>,
        viewport_width: f32,
        hovered_nodes: &HashSet<u64>,
        focused_nodes: &HashSet<u64>,
        focus_visible_nodes: &HashSet<u64>,
    ) -> InteractiveDocumentProjection {
        self.interactive_projection_with_styles_at_width_and_state(
            external_stylesheets,
            viewport_width,
            ProjectionState {
                hovered: hovered_nodes,
                focused: focused_nodes,
                focus_visible: focus_visible_nodes,
            },
        )
    }

    #[cfg(test)]
    pub(in crate::renderer::backends) fn interactive_nodes_with_styles_at_width_and_focus(
        &self,
        external_stylesheets: &HashMap<String, String>,
        viewport_width: f32,
        hovered_nodes: &HashSet<u64>,
        focused_nodes: &HashSet<u64>,
        focus_visible_nodes: &HashSet<u64>,
    ) -> Vec<HtmlDocumentNode> {
        self.interactive_projection_with_styles_at_width_and_focus(
            external_stylesheets,
            viewport_width,
            hovered_nodes,
            focused_nodes,
            focus_visible_nodes,
        )
        .nodes
    }

    fn interactive_nodes_with_styles_at_width_and_state(
        &self,
        external_stylesheets: &HashMap<String, String>,
        viewport_width: f32,
        state: ProjectionState<'_>,
    ) -> Vec<HtmlDocumentNode> {
        self.interactive_projection_with_styles_at_width_and_state(
            external_stylesheets,
            viewport_width,
            state,
        )
        .nodes
    }

    fn interactive_projection_with_styles_at_width_and_state(
        &self,
        external_stylesheets: &HashMap<String, String>,
        viewport_width: f32,
        state: ProjectionState<'_>,
    ) -> InteractiveDocumentProjection {
        let css = StaticCss::for_interactive_document_with_styles_at_width(
            &self.document,
            external_stylesheets,
            viewport_width,
        );
        let nodes = self.interactive_children(&self.document, &css, &[], state);
        InteractiveDocumentProjection {
            nodes,
            input_author_frame_sources: css.take_input_author_frame_sources(),
        }
    }
}
