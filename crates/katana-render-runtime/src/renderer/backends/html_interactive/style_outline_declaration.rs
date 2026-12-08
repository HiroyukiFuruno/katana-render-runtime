use super::super::super::document::{css_px, css_value_components, single_border_color};
use super::super::{CssBorderStyle, CssOutline, CssStyle, normalized_property_name};

const MEDIUM_WIDTH: f32 = 3.0;
const THICK_WIDTH: f32 = 5.0;
const OUTLINE_COMPONENT_COUNT: usize = 3;

impl CssStyle {
    pub(super) fn apply_outline_declaration(&mut self, name: &str, value: &str) -> bool {
        let name = normalized_property_name(name);
        if !matches!(
            name.as_ref(),
            "outline" | "outline-width" | "outline-style" | "outline-color"
        ) {
            return false;
        }
        let mut outline = if name == "outline" {
            let mut outline = initial_outline();
            outline.style_explicit = true;
            outline
        } else {
            self.outline.clone().unwrap_or_else(initial_outline)
        };
        if matches!(
            value.trim().to_ascii_lowercase().as_str(),
            "initial" | "unset"
        ) {
            reset_outline_property(&mut outline, &name);
            self.outline = Some(outline);
            return true;
        }
        if parse_outline(&name, value, &mut outline) {
            self.outline = Some(outline);
        }
        true
    }
}

fn initial_outline() -> CssOutline {
    CssOutline {
        width: MEDIUM_WIDTH,
        style: CssBorderStyle::None,
        style_explicit: false,
        color: None,
        color_explicit: false,
    }
}

fn reset_outline_property(outline: &mut CssOutline, name: &str) {
    match name {
        "outline-width" => outline.width = MEDIUM_WIDTH,
        "outline-style" => {
            outline.style = CssBorderStyle::None;
            outline.style_explicit = true;
        }
        "outline-color" => {
            outline.color = None;
            outline.color_explicit = true;
        }
        _ => {}
    }
}

fn parse_outline(name: &str, value: &str, outline: &mut CssOutline) -> bool {
    let parts = css_value_components(value);
    if parts.is_empty() {
        return false;
    }
    let mut seen = [false; OUTLINE_COMPONENT_COUNT];
    parts
        .into_iter()
        .all(|part| parse_outline_component(name, part, outline, &mut seen))
}

fn parse_outline_component(
    name: &str,
    part: &str,
    outline: &mut CssOutline,
    seen: &mut [bool; OUTLINE_COMPONENT_COUNT],
) -> bool {
    if matches!(name, "outline" | "outline-width")
        && !seen[0]
        && let Some(width) = outline_width(part)
    {
        outline.width = width;
        seen[0] = true;
    } else if matches!(name, "outline" | "outline-style")
        && !seen[1]
        && let Some(style) = outline_style(part)
    {
        outline.style = style;
        outline.style_explicit = true;
        seen[1] = true;
    } else {
        return parse_outline_color(name, part, outline, seen);
    }
    true
}

fn parse_outline_color(
    name: &str,
    part: &str,
    outline: &mut CssOutline,
    seen: &mut [bool; OUTLINE_COMPONENT_COUNT],
) -> bool {
    if !matches!(name, "outline" | "outline-color") || seen[2] {
        return false;
    }
    let Some(color) = outline_color(part) else {
        return false;
    };
    outline.color = color;
    outline.color_explicit = true;
    seen[2] = true;
    true
}

fn outline_width(value: &str) -> Option<f32> {
    match value.to_ascii_lowercase().as_str() {
        "thin" => Some(1.0),
        "medium" => Some(MEDIUM_WIDTH),
        "thick" => Some(THICK_WIDTH),
        "0" => Some(0.0),
        _ if value.ends_with("px") => css_px(value),
        _ => None,
    }
}

fn outline_style(value: &str) -> Option<CssBorderStyle> {
    match value.to_ascii_lowercase().as_str() {
        "none" => Some(CssBorderStyle::None),
        "solid" => Some(CssBorderStyle::Solid),
        "dashed" => Some(CssBorderStyle::Dashed),
        "dotted" => Some(CssBorderStyle::Dotted),
        _ => None,
    }
}

fn outline_color(value: &str) -> Option<Option<String>> {
    if value.eq_ignore_ascii_case("currentcolor") {
        Some(None)
    } else {
        single_border_color(value).map(Some)
    }
}

#[cfg(test)]
mod tests {
    use super::{CssBorderStyle, CssStyle};

    #[test]
    fn duplicate_outline_components_leave_previous_declaration_intact() {
        let mut style = CssStyle::browser_default();
        style.apply("outline", "2px solid red");
        let expected = style.outline.clone();
        style.apply("outline", "2px 3px solid red");
        assert_eq!(style.outline, expected);
        style.apply("outline", "2px solid red blue");
        assert_eq!(style.outline, expected);
        style.apply("outline", "initial");
        assert_eq!(
            style.outline.as_ref().map(|outline| outline.style),
            Some(CssBorderStyle::None)
        );
    }

    #[test]
    fn outline_shorthand_is_atomic_and_not_inherited() {
        let mut parent = CssStyle::browser_default();
        parent.apply("outline", "3px solid #2878c8");
        let expected = parent.outline.clone();
        parent.apply("outline", "4px solid invalid-color");
        assert_eq!(parent.outline, expected);
        parent.apply("outline", "4 solid red");
        assert_eq!(parent.outline, expected);
        let child = CssStyle::from_element("span", &[], &parent);
        assert!(child.outline.is_none());
        parent.apply("outline", "none");
        assert_eq!(
            parent.outline.as_ref().map(|outline| outline.style),
            Some(CssBorderStyle::None)
        );
    }

    #[test]
    fn outline_width_keywords_and_zero_are_resolved() {
        const THIN_OUTLINE: f32 = 1.0;
        const MEDIUM_OUTLINE: f32 = 3.0;
        let mut style = CssStyle::browser_default();
        for (value, expected) in [
            ("thin", THIN_OUTLINE),
            ("medium", MEDIUM_OUTLINE),
            ("0", 0.0),
        ] {
            style.apply("outline-width", value);
            assert_eq!(
                style.outline.as_ref().map(|outline| outline.width),
                Some(expected)
            );
        }
    }

    #[test]
    fn outline_longhands_reset_independently_and_reject_invalid_values() -> Result<(), String> {
        let mut style = CssStyle::browser_default();
        style.apply("outline", "thick dashed red");
        style.apply("outline-width", "initial");
        style.apply("outline-style", "unset");
        style.apply("outline-color", "initial");
        let outline = style.outline.as_ref().ok_or("missing outline")?;
        assert_eq!(outline.width, 3.0);
        assert_eq!(outline.style, CssBorderStyle::None);
        assert!(outline.style_explicit && outline.color_explicit);
        assert_eq!(outline.color, None);
        let before = style.outline.clone();
        style.apply("outline", "");
        assert_eq!(style.outline, before);
        style.apply("outline-color", "currentcolor");
        assert_eq!(
            style
                .outline
                .as_ref()
                .and_then(|outline| outline.color.as_ref()),
            None
        );
        Ok(())
    }
}
