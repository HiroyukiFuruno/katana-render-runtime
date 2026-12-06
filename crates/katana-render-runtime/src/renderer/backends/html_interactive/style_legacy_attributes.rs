use super::super::document::attribute;
use super::CssStyle;

impl CssStyle {
    pub(super) fn inherit_legacy_table_cell_padding(&mut self, tag: &str, inherited: &Self) {
        if matches!(tag, "thead" | "tbody" | "tfoot" | "tr" | "td" | "th") {
            self.legacy_table_cell_padding = inherited.legacy_table_cell_padding;
        }
        if matches!(tag, "td" | "th")
            && let Some(padding) = self.legacy_table_cell_padding
        {
            self.padding_top = padding;
            self.padding_right = padding;
            self.padding_bottom = padding;
            self.padding_left = padding;
        }
    }

    pub(super) fn apply_legacy_attributes(
        style: &mut CssStyle,
        tag: Option<&str>,
        attributes: &[(String, String)],
    ) {
        if let Some(background) = attribute(attributes, "bgcolor") {
            style.apply_background(background);
        }
        let Some(tag) = tag else {
            return;
        };
        Self::apply_legacy_dimensions(style, tag, attributes);
        if tag == "hr"
            && let Some(size) = attribute(attributes, "size")
            && let Ok(size) = size.parse::<u32>()
        {
            style.height = Some(size.max(1) as f32);
        }
        Self::apply_legacy_alignment(style, tag, attributes);
        Self::apply_legacy_font(style, tag, attributes);
        Self::apply_legacy_table_border(style, tag, attributes);
        Self::apply_legacy_table_spacing(style, tag, attributes);
    }

    fn apply_legacy_dimensions(style: &mut CssStyle, tag: &str, attributes: &[(String, String)]) {
        if matches!(tag, "table" | "td" | "th" | "img")
            && let Some(width) = attribute(attributes, "width")
        {
            style.apply("width", width);
        }
        if matches!(tag, "table" | "tr" | "td" | "th" | "img")
            && let Some(height) = attribute(attributes, "height")
        {
            style.apply("height", height);
        }
    }

    fn apply_legacy_alignment(style: &mut CssStyle, tag: &str, attributes: &[(String, String)]) {
        if !matches!(tag, "tr" | "td" | "th") {
            return;
        }
        if let Some(align) = attribute(attributes, "align") {
            style.apply("text-align", align);
        }
        if let Some(valign) = attribute(attributes, "valign") {
            style.apply_vertical_align(valign, style.vertical_align);
        }
    }

    fn apply_legacy_font(style: &mut CssStyle, tag: &str, attributes: &[(String, String)]) {
        if tag == "font"
            && let Some(face) = attribute(attributes, "face")
        {
            style.apply("font-family", face);
        }
    }

    fn apply_legacy_table_border(style: &mut CssStyle, tag: &str, attributes: &[(String, String)]) {
        if tag != "table" {
            return;
        }
        style.legacy_table_border = false;
        if let Some(border) = attribute(attributes, "border")
            && border.parse::<f32>().is_ok_and(|value| value > 0.0)
        {
            style.apply("border", &format!("{border}px solid"));
            style.legacy_table_border = true;
        }
    }

    fn apply_legacy_table_spacing(
        style: &mut CssStyle,
        tag: &str,
        attributes: &[(String, String)],
    ) {
        if tag != "table" {
            return;
        }
        style.legacy_table_cell_padding = attribute(attributes, "cellpadding")
            .and_then(parse_finite_pixel)
            .map(|value| value.max(0.0).trunc());
        style.legacy_table_cell_spacing = attribute(attributes, "cellspacing")
            .and_then(parse_finite_pixel)
            .filter(|value| *value >= 0.0);
    }
}

fn parse_finite_pixel(value: &str) -> Option<f32> {
    let value = value.trim().strip_suffix("px").unwrap_or(value.trim());
    let value = value.parse::<f32>().ok()?;
    value.is_finite().then_some(value)
}
