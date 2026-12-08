use super::{CssStyle, HtmlDocumentNode, InlineMeasurement};

pub(super) fn plain_link_width(
    node: &HtmlDocumentNode,
    inherited: &CssStyle,
    available: f32,
) -> Option<f32> {
    let HtmlDocumentNode::Element {
        tag,
        attributes,
        children,
        ..
    } = node
    else {
        return None;
    };
    if tag != "a"
        || children
            .iter()
            .any(|child| !matches!(child, HtmlDocumentNode::Text(_)))
    {
        return None;
    }
    let style = CssStyle::from_element(tag, attributes, inherited);
    if !plain_link_box(&style) {
        return None;
    }
    InlineMeasurement::node_width(node, inherited, available)
}

fn plain_link_box(style: &CssStyle) -> bool {
    style.width.is_none()
        && style.height.is_none()
        && style.border_left_width() == 0.0
        && style.border_right_width() == 0.0
        && style.border_top_width() == 0.0
        && style.border_bottom_width() == 0.0
        && [
            style.padding_left,
            style.padding_right,
            style.padding_top,
            style.padding_bottom,
            style.margin_left,
            style.margin_right,
            style.margin_top,
            style.margin_bottom,
        ]
        .iter()
        .all(|value| *value == 0.0)
}

#[cfg(test)]
mod tests {
    use super::{CssStyle, HtmlDocumentNode, plain_link_width};

    #[test]
    fn plain_link_measurement_rejects_text_without_an_element() {
        let node = HtmlDocumentNode::Text("not a link".to_owned());
        assert_eq!(
            plain_link_width(&node, &CssStyle::browser_default(), 200.0),
            None
        );
    }

    #[test]
    fn plain_link_measurement_rejects_nested_elements() {
        let node = HtmlDocumentNode::Element {
            node_id: 1,
            tag: "a".to_owned(),
            attributes: Vec::new(),
            children: vec![HtmlDocumentNode::Element {
                node_id: 2,
                tag: "strong".to_owned(),
                attributes: Vec::new(),
                children: vec![HtmlDocumentNode::Text("link".to_owned())],
            }],
        };

        assert_eq!(
            plain_link_width(&node, &CssStyle::browser_default(), 200.0),
            None
        );
    }

    #[test]
    fn plain_link_measurement_rejects_box_styles() {
        let node = HtmlDocumentNode::Element {
            node_id: 1,
            tag: "a".to_owned(),
            attributes: vec![("style".to_owned(), "padding-left:2px".to_owned())],
            children: vec![HtmlDocumentNode::Text("link".to_owned())],
        };

        assert_eq!(
            plain_link_width(&node, &CssStyle::browser_default(), 200.0),
            None
        );
    }
}
