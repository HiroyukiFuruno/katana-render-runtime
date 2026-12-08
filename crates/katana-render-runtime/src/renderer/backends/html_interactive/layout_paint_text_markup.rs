use super::super::constants::FONT_WEIGHT_NORMAL;
use super::super::svg::escape_xml;
use super::{CssStyle, HtmlLayoutRenderer, SvgRasterizeOps};

impl HtmlLayoutRenderer {
    pub(super) fn text_line_markup(
        &mut self,
        line: &str,
        x: f32,
        y: f32,
        style: &CssStyle,
        measured_width: f32,
        word_spacing: Option<f32>,
    ) -> String {
        let transformed = style.transformed_text(line);
        let feature_dx = font_feature_dx(&transformed, style);
        let (font_markup, content) = self
            .font_markup_cache
            .font_markup_at(&transformed, style, x);
        let text_length = text_length_markup(word_spacing, feature_dx.as_deref(), measured_width);
        let attributes =
            text_markup_attributes(style, feature_dx.as_deref(), text_length, word_spacing);
        format!(r#"<text x="{x}" y="{y}" {font_markup} {attributes}>{content}</text>"#)
    }
}

fn text_length_markup(word_spacing: Option<f32>, dx: Option<&str>, width: f32) -> String {
    match word_spacing {
        Some(_) => String::new(),
        None => measured_length_markup(dx, width),
    }
}

fn text_markup_attributes(
    style: &CssStyle,
    dx: Option<&str>,
    length: String,
    spacing: Option<f32>,
) -> String {
    format!(
        "font-size=\"{}\" fill=\"{}\"{}{}{}{}{}{}{}{}",
        SvgRasterizeOps::effective_html_font_size(style.font_size),
        escape_xml(&style.color),
        font_weight(style),
        font_style(style),
        text_decoration(style),
        letter_spacing(style),
        font_feature_settings(style),
        dx.unwrap_or(""),
        length,
        word_spacing_markup(spacing)
    )
}

fn measured_length_markup(feature_dx: Option<&str>, width: f32) -> String {
    feature_dx.map_or_else(|| text_length(width), |_| String::new())
}

fn word_spacing_markup(word_spacing: Option<f32>) -> String {
    word_spacing.map_or_else(String::new, |value| format!(" word-spacing=\"{value}\""))
}

fn text_length(measured_width: f32) -> String {
    format!(
        " textLength=\"{}\" lengthAdjust=\"spacingAndGlyphs\"",
        measured_width
    )
}

fn font_weight(style: &CssStyle) -> String {
    if style.font_weight == FONT_WEIGHT_NORMAL {
        String::new()
    } else {
        format!(" font-weight=\"{}\"", style.font_weight)
    }
}

fn font_style(style: &CssStyle) -> &'static str {
    if style.italic {
        " font-style=\"italic\""
    } else {
        ""
    }
}

fn text_decoration(style: &CssStyle) -> &'static str {
    if style.underline {
        " text-decoration=\"underline\""
    } else {
        ""
    }
}

fn letter_spacing(style: &CssStyle) -> String {
    if style.letter_spacing == 0.0 {
        String::new()
    } else {
        format!(" letter-spacing=\"{}\"", style.letter_spacing)
    }
}

fn font_feature_settings(style: &CssStyle) -> String {
    let Some(settings) = style.font_feature_settings.as_ref() else {
        return String::new();
    };
    format!(" font-feature-settings=\"{}\"", escape_xml(settings))
}

fn font_feature_dx(text: &str, style: &CssStyle) -> Option<String> {
    let dx = SvgRasterizeOps::shape_html_paint_dx(
        text,
        style.raster_font_style(),
        style.font_feature_settings.as_deref(),
        style.shaping_trim(true),
    )?;
    Some(format!(
        " dx=\"{}\"",
        dx.iter()
            .map(|value| value.to_string())
            .collect::<Vec<_>>()
            .join(" ")
    ))
}
