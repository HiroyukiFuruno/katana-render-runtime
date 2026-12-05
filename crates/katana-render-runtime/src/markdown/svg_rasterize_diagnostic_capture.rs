use super::html_glyph;

pub(crate) struct GlyphPaintDiagnostic(html_glyph::PaintCaptureScope);

impl GlyphPaintDiagnostic {
    pub(crate) fn for_text(text: &str) -> Self {
        Self(html_glyph::PaintCaptureScope::enter_for_text(text))
    }

    pub(crate) fn for_svg_text(text: &str, id: &str) -> Self {
        Self(html_glyph::PaintCaptureScope::enter_for_svg_text(text, id))
    }

    pub(crate) fn for_svg_font(text: &str, id: &str, family: &str) -> Self {
        Self(html_glyph::PaintCaptureScope::enter_for_svg_font(
            text, id, family,
        ))
    }

    pub(crate) fn projection(&self) -> serde_json::Value {
        html_glyph::selected_projection(&self.0.snapshot())
    }

    pub(crate) fn route_projection(&self) -> serde_json::Value {
        html_glyph::selected_route_projection(&self.0.snapshot())
    }
}
