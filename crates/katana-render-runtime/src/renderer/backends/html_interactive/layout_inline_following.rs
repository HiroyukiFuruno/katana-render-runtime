use super::super::super::html_document::HtmlDocumentNode;
use super::super::style::{CssStyle, CssTextSpacingTrim};
use super::inline_flow_fragment;
#[path = "layout_inline_following_word.rs"]
mod word;
use icu_properties::{CodePointMapData, props::GeneralCategory};
use std::borrow::Cow;
use std::collections::HashSet;

pub(super) struct InlineFollowing<'a> {
    pub(super) siblings: &'a [HtmlDocumentNode],
    pub(super) style: &'a CssStyle,
    pub(super) outer: Option<&'a Self>,
}

impl<'a> InlineFollowing<'a> {
    pub(super) fn after(
        nodes: &'a [HtmlDocumentNode],
        index: usize,
        style: &'a CssStyle,
        outer: Option<&'a Self>,
    ) -> Self {
        Self {
            siblings: &nodes[index + 1..],
            style,
            outer,
        }
    }

    pub(super) fn style_for_text<'style>(
        &self,
        text: &str,
        style: &'style CssStyle,
        clickable: &HashSet<u64>,
        width: f32,
    ) -> Cow<'style, CssStyle> {
        if style.text_spacing_trim != CssTextSpacingTrim::Normal
            || !text.chars().next_back().is_some_and(is_closing_punctuation)
        {
            return Cow::Borrowed(style);
        }
        let Some(character) = self.character(clickable, width) else {
            return Cow::Borrowed(style);
        };
        let mut resolved = style.clone();
        resolved.inline_following_text = Some(character);
        Cow::Owned(resolved)
    }

    fn character(&self, clickable: &HashSet<u64>, width: f32) -> Option<char> {
        match first_inline_character(self.siblings, self.style, clickable, width) {
            FirstInlineCharacter::Text(character) => Some(character),
            FirstInlineCharacter::Empty => self.outer?.character(clickable, width),
            FirstInlineCharacter::Boundary => None,
        }
    }
}

fn is_closing_punctuation(character: char) -> bool {
    !character.is_ascii()
        && matches!(
            CodePointMapData::<GeneralCategory>::new().get(character),
            GeneralCategory::ClosePunctuation | GeneralCategory::FinalPunctuation
        )
}

enum FirstInlineCharacter {
    Text(char),
    Empty,
    Boundary,
}

pub(super) fn is_hidden_inline_node(node: &HtmlDocumentNode) -> bool {
    matches!(
        node,
        HtmlDocumentNode::Element { attributes, .. }
            if CssStyle::element_has_display_none(attributes)
    )
}

pub(super) fn visible_inline_indices(
    nodes: &[HtmlDocumentNode],
) -> impl Iterator<Item = usize> + '_ {
    nodes
        .iter()
        .enumerate()
        .filter_map(|(index, node)| (!is_hidden_inline_node(node)).then_some(index))
}

fn first_inline_character(
    nodes: &[HtmlDocumentNode],
    inherited: &CssStyle,
    clickable: &HashSet<u64>,
    width: f32,
) -> FirstInlineCharacter {
    for node in nodes {
        match node {
            HtmlDocumentNode::Text(text) => {
                if let Some(character) = text.chars().next() {
                    return FirstInlineCharacter::Text(character);
                }
            }
            HtmlDocumentNode::Element { .. } => {
                if is_hidden_inline_node(node) {
                    continue;
                }
                let Some(fragment) = inline_flow_fragment(node, inherited, clickable, width) else {
                    return FirstInlineCharacter::Boundary;
                };
                let first =
                    first_inline_character(fragment.children, &fragment.style, clickable, width);
                if !matches!(first, FirstInlineCharacter::Empty) {
                    return first;
                }
            }
        }
    }
    FirstInlineCharacter::Empty
}

#[cfg(test)]
mod tests {
    use super::{
        CssStyle, FirstInlineCharacter, HtmlDocumentNode, InlineFollowing, first_inline_character,
    };
    use std::collections::HashSet;

    #[test]
    fn empty_text_is_skipped_when_looking_for_next_inline_character() {
        let nodes = [
            HtmlDocumentNode::Text(String::new()),
            HtmlDocumentNode::Text("次".to_string()),
        ];
        assert!(matches!(
            first_inline_character(&nodes, &CssStyle::browser_default(), &HashSet::new(), 100.0),
            FirstInlineCharacter::Text('次')
        ));
    }

    #[test]
    fn block_sibling_is_a_boundary_for_inline_following_text() {
        let nodes = [HtmlDocumentNode::Element {
            node_id: 1,
            tag: "div".to_string(),
            attributes: Vec::new(),
            children: vec![HtmlDocumentNode::Text("次".to_string())],
        }];
        let style = CssStyle::browser_default();
        let following = InlineFollowing {
            siblings: &nodes,
            style: &style,
            outer: None,
        };

        assert_eq!(following.character(&HashSet::new(), 100.0), None);
    }

    #[test]
    fn hidden_inline_nodes_are_skipped_before_visible_text() {
        let nodes = [
            HtmlDocumentNode::Element {
                node_id: 1,
                tag: "span".to_string(),
                attributes: vec![("style".to_string(), "display:none".to_string())],
                children: vec![HtmlDocumentNode::Text("隠し文字".to_string())],
            },
            HtmlDocumentNode::Text("次".to_string()),
        ];

        assert!(matches!(
            first_inline_character(&nodes, &CssStyle::browser_default(), &HashSet::new(), 100.0),
            FirstInlineCharacter::Text('次')
        ));
    }

    #[test]
    fn empty_inline_element_is_skipped_when_recursing_for_next_character() {
        let nodes = [
            HtmlDocumentNode::Element {
                node_id: 1,
                tag: "span".to_string(),
                attributes: Vec::new(),
                children: Vec::new(),
            },
            HtmlDocumentNode::Element {
                node_id: 2,
                tag: "span".to_string(),
                attributes: Vec::new(),
                children: vec![HtmlDocumentNode::Text("次".to_string())],
            },
        ];

        assert!(matches!(
            first_inline_character(&nodes, &CssStyle::browser_default(), &HashSet::new(), 100.0),
            FirstInlineCharacter::Text('次')
        ));
    }

    #[test]
    fn nonbreaking_space_keeps_the_next_nested_word_in_the_same_line() {
        const WIDTH: f32 = 1000.0;
        let style = CssStyle::browser_default();
        let nodes = [
            HtmlDocumentNode::Text(String::new()),
            HtmlDocumentNode::Element {
                node_id: 2,
                tag: "span".to_string(),
                attributes: vec![("style".to_string(), "display:none".to_string())],
                children: vec![HtmlDocumentNode::Text("hidden".to_string())],
            },
            HtmlDocumentNode::Element {
                node_id: 1,
                tag: "span".to_string(),
                attributes: Vec::new(),
                children: vec![HtmlDocumentNode::Text("beta gamma".to_string())],
            },
        ];
        let following = InlineFollowing {
            siblings: &nodes,
            style: &style,
            outer: None,
        };
        let lines = following.wrapped_text("alpha\u{a0}", WIDTH, WIDTH, &style, &HashSet::new());
        assert_eq!(lines.len(), 1);
        assert_eq!(lines[0].text, "alpha\u{a0}");
    }

    #[test]
    fn nonbreaking_space_does_not_cross_a_block_boundary() {
        const WIDTH: f32 = 1000.0;
        let style = CssStyle::browser_default();
        let nodes = [HtmlDocumentNode::Element {
            node_id: 1,
            tag: "div".to_string(),
            attributes: Vec::new(),
            children: vec![HtmlDocumentNode::Text("beta".to_string())],
        }];
        let following = InlineFollowing {
            siblings: &nodes,
            style: &style,
            outer: None,
        };
        let lines = following.wrapped_text("alpha\u{a0}", WIDTH, WIDTH, &style, &HashSet::new());
        assert_eq!(lines.len(), 1);
        assert!(lines[0].text.starts_with("alpha"));
        assert!(!lines[0].text.contains("beta"));
    }

    #[test]
    fn nonbreaking_space_stops_at_whitespace_or_different_font_metrics() {
        let style = CssStyle::browser_default();
        let expected = wrap_before_nodes(&[], &style);
        let whitespace = [HtmlDocumentNode::Text(" beta".to_string())];
        let different_font = [HtmlDocumentNode::Element {
            node_id: 1,
            tag: "span".to_string(),
            attributes: vec![("style".to_string(), "font-size:30px".to_string())],
            children: vec![HtmlDocumentNode::Text("beta".to_string())],
        }];
        for nodes in [&whitespace[..], &different_font[..]] {
            assert_eq!(wrap_before_nodes(nodes, &style), expected);
        }
    }

    fn wrap_before_nodes(nodes: &[HtmlDocumentNode], style: &CssStyle) -> Vec<String> {
        const WIDTH: f32 = 1000.0;
        InlineFollowing {
            siblings: nodes,
            style,
            outer: None,
        }
        .wrapped_text("alpha\u{a0}", WIDTH, WIDTH, style, &HashSet::new())
        .into_iter()
        .map(|line| line.text)
        .collect()
    }
}
