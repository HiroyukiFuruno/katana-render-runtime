use super::super::super::document::{WrappedTextLine, wrap_text_with_initial_width_metadata};
use super::{
    CssStyle, HashSet, HtmlDocumentNode, InlineFollowing, inline_flow_fragment,
    is_hidden_inline_node,
};

#[cfg(test)]
#[path = "layout_inline_following_word_tests.rs"]
mod tests;

impl InlineFollowing<'_> {
    pub(in super::super) fn wrapped_text(
        &self,
        text: &str,
        initial: f32,
        width: f32,
        style: &CssStyle,
        clickable: &HashSet<u64>,
    ) -> Vec<WrappedTextLine> {
        let Some(word) = text
            .ends_with('\u{a0}')
            .then(|| self.next_word(style, clickable, width))
            .flatten()
        else {
            return wrap_text_with_initial_width_metadata(text, initial, width, style);
        };
        let extended = format!("{text}{word}");
        let mut lines = wrap_text_with_initial_width_metadata(&extended, initial, width, style);
        if let Some(last) = lines.last_mut()
            && let Some(prefix) = last.text.strip_suffix(&word)
            && !prefix.is_empty()
        {
            last.text = prefix.to_owned();
            return lines;
        }
        wrap_text_with_initial_width_metadata(text, initial, width, style)
    }

    fn next_word(&self, style: &CssStyle, clickable: &HashSet<u64>, width: f32) -> Option<String> {
        match run_word(self.siblings, self.style, style, clickable, width) {
            Word::Text(word) => Some(word),
            Word::Empty => self.outer?.next_word(style, clickable, width),
            Word::Boundary => None,
        }
    }
}

enum Word {
    Text(String),
    Empty,
    Boundary,
}

fn run_word(
    nodes: &[HtmlDocumentNode],
    inherited: &CssStyle,
    style: &CssStyle,
    clickable: &HashSet<u64>,
    width: f32,
) -> Word {
    for node in nodes {
        if is_hidden_inline_node(node) {
            continue;
        }
        let result = match node {
            HtmlDocumentNode::Text(text) => word_from_text(text, inherited, style),
            _ => inline_flow_fragment(node, inherited, clickable, width)
                .map_or(Word::Boundary, |fragment| {
                    run_word(fragment.children, &fragment.style, style, clickable, width)
                }),
        };
        if !matches!(result, Word::Empty) {
            return result;
        }
    }
    Word::Empty
}

fn word_from_text(text: &str, inherited: &CssStyle, style: &CssStyle) -> Word {
    if text.is_empty() {
        return Word::Empty;
    }
    if inherited.differs_in_inline_metrics(style) {
        return Word::Boundary;
    }
    let prefix = text
        .split(super::super::super::layout_text::is_css_whitespace)
        .next()
        .unwrap_or("");
    if prefix.is_empty() {
        Word::Boundary
    } else {
        Word::Text(prefix.to_string())
    }
}
