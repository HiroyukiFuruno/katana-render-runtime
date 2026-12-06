use super::super::html_css::{HtmlAttributes, StaticCss};
use super::super::html_css_selector::CssAncestor;
use super::{HtmlDocument, HtmlDocumentNode};
use markup5ever_rcdom::{Handle, NodeData};
use std::collections::HashSet;

#[cfg(test)]
use std::collections::HashMap;

#[path = "html_document_projection_children.rs"]
mod children;
#[path = "html_document_projection_elements.rs"]
mod elements;
#[path = "html_document_projection_svg.rs"]
mod embedded_svg;
#[path = "html_document_projection_generated.rs"]
mod generated;
#[path = "html_document_projection_siblings.rs"]
mod sibling_positions;
#[path = "html_document_projection_snapshot.rs"]
mod snapshot;
#[path = "html_document_projection_tags.rs"]
mod tags;

pub(in crate::renderer::backends) use elements::attributes;
pub(in crate::renderer::backends) use snapshot::InteractiveDocumentProjection;

struct InteractiveElementProjection<'a> {
    node: &'a Handle,
    tag: String,
    source_attributes: HtmlAttributes,
    css: &'a StaticCss,
    ancestors: &'a [CssAncestor],
    sibling_index: usize,
    sibling_type_index: usize,
    sibling_type_count: usize,
    state: ProjectionState<'a>,
}

#[derive(Clone, Copy)]
pub(super) struct ProjectionState<'a> {
    hovered: &'a HashSet<u64>,
    focused: &'a HashSet<u64>,
    focus_visible: &'a HashSet<u64>,
}

impl HtmlDocument {
    #[cfg(test)]
    pub(in crate::renderer::backends) fn interactive_nodes_with_styles(
        &self,
        external_stylesheets: &HashMap<String, String>,
    ) -> Vec<HtmlDocumentNode> {
        self.interactive_nodes_with_styles_at_width(external_stylesheets, 1024.0)
    }

    #[cfg(test)]
    pub(in crate::renderer::backends) fn interactive_nodes_with_styles_at_width(
        &self,
        external_stylesheets: &HashMap<String, String>,
        viewport_width: f32,
    ) -> Vec<HtmlDocumentNode> {
        self.interactive_nodes_with_styles_at_width_and_hover(
            external_stylesheets,
            viewport_width,
            &HashSet::new(),
        )
    }

    fn interactive_children(
        &self,
        node: &Handle,
        css: &StaticCss,
        ancestors: &[CssAncestor],
        state: ProjectionState<'_>,
    ) -> Vec<HtmlDocumentNode> {
        elements::project_interactive_children(self, node, css, ancestors, state)
    }

    fn interactive_node_with_state(
        &self,
        node: &Handle,
        css: &StaticCss,
        ancestors: &[CssAncestor],
        sibling_positions: (usize, usize, usize),
        state: ProjectionState<'_>,
    ) -> Option<HtmlDocumentNode> {
        match &node.data {
            NodeData::Text { contents } => {
                let text = contents.borrow().to_string();
                (!text.is_empty()).then_some(HtmlDocumentNode::Text(text))
            }
            NodeData::Element { .. } => {
                self.project_element_node(node, css, ancestors, sibling_positions, state)
            }
            NodeData::Document => None,
            _ => None,
        }
    }

    fn project_element_node(
        &self,
        node: &Handle,
        css: &StaticCss,
        ancestors: &[CssAncestor],
        sibling_positions: (usize, usize, usize),
        state: ProjectionState<'_>,
    ) -> Option<HtmlDocumentNode> {
        let NodeData::Element { name, attrs, .. } = &node.data else {
            return None;
        };
        let (sibling_index, sibling_type_index, sibling_type_count) = sibling_positions;
        InteractiveElementProjection {
            node,
            tag: name.local.to_string().to_ascii_lowercase(),
            source_attributes: attributes(&attrs.borrow()),
            css,
            ancestors,
            sibling_index,
            sibling_type_index,
            sibling_type_count,
            state,
        }
        .project(self)
    }
}

#[cfg(test)]
#[path = "html_document_projection_tests.rs"]
mod tests;
