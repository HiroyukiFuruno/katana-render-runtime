use super::super::{HtmlDocument, HtmlDocumentNode};
use super::ProjectionState;
use crate::renderer::backends::html_css::StaticCss;
use markup5ever_rcdom::{Handle, NodeData};
use std::collections::{HashMap, HashSet};

#[test]
fn interactive_projection_keeps_rendered_children_and_drops_non_rendered_tags() {
    let document = HtmlDocument::parse(
        "<main><p id=target>Text</p><script>ignored()</script><template>hidden</template></main>",
    );
    let nodes = document.interactive_nodes_with_styles(&HashMap::new());
    assert!(contains_tag(&nodes, "p"));
    assert!(!contains_tag(&nodes, "script"));
    assert!(!contains_tag(&nodes, "template"));
}

#[test]
fn element_projection_guard_rejects_a_text_handle() -> Result<(), String> {
    let document = HtmlDocument::parse("<main>text</main>");
    let text = find_text(&document.document).ok_or("text node")?;
    let css = StaticCss::for_interactive_document_with_styles_at_width(
        &document.document,
        &HashMap::new(),
        1024.0,
    );
    let hovered = HashSet::new();
    let focused = HashSet::new();
    let focus_visible = HashSet::new();
    assert!(
        document
            .project_element_node(
                &text,
                &css,
                &[],
                (1, 1, 1),
                ProjectionState {
                    hovered: &hovered,
                    focused: &focused,
                    focus_visible: &focus_visible,
                },
            )
            .is_none()
    );
    Ok(())
}

#[test]
fn interactive_projection_omits_the_document_root() {
    let document = HtmlDocument::parse("<main><p>text</p></main>");
    let css = StaticCss::for_interactive_document_with_styles_at_width(
        &document.document,
        &HashMap::new(),
        1024.0,
    );
    let empty = HashSet::new();

    assert!(
        document
            .interactive_node_with_state(
                &document.document,
                &css,
                &[],
                (0, 0, 0),
                ProjectionState {
                    hovered: &empty,
                    focused: &empty,
                    focus_visible: &empty,
                },
            )
            .is_none()
    );
}

fn find_text(node: &Handle) -> Option<Handle> {
    if matches!(node.data, NodeData::Text { .. }) {
        return Some(node.clone());
    }
    node.children.borrow().iter().find_map(find_text)
}

fn contains_tag(nodes: &[HtmlDocumentNode], expected: &str) -> bool {
    nodes.iter().any(|node| match node {
        HtmlDocumentNode::Element { tag, children, .. } => {
            tag == expected || contains_tag(children, expected)
        }
        HtmlDocumentNode::Text(_) => false,
    })
}
