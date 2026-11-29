use super::super::style::CssStyle;
use super::super::types::ElementRenderContext;
use super::HtmlLayoutRenderer;

impl HtmlLayoutRenderer {
    pub(in crate::renderer::backends::html_interactive) fn element_style(
        &self,
        element: ElementRenderContext<'_>,
        inherited: &CssStyle,
    ) -> CssStyle {
        let mut style = CssStyle::from_element(element.tag, element.attributes, inherited);
        if element.tag.eq_ignore_ascii_case("input") {
            style.apply_input_frame_author_override(
                self.input_author_frame_sources
                    .get(&element.node_id)
                    .map(String::as_str),
            );
        }
        style.resolve_min_content_width(element.children);
        style.resolve_text_line_height(element.children);
        style
    }
}
