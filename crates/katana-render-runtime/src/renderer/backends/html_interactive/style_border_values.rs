use super::super::super::document::{border_color, css_px, css_value_components};
use super::super::types::CssBorderStyle;

const BORDER_SIDE_COUNT: usize = 4;
const THIN_BORDER_WIDTH: f32 = 1.0;
const MEDIUM_BORDER_WIDTH: f32 = 3.0;
const THICK_BORDER_WIDTH: f32 = 5.0;

pub(super) enum BorderComponents {
    Values {
        color: Option<String>,
        style: Option<CssBorderStyle>,
        width: Option<f32>,
    },
}

enum BorderComponent {
    Color(String),
    Style(CssBorderStyle),
    Width(f32),
}

#[derive(Default)]
struct ParsedBorderComponents {
    color: Option<String>,
    style: Option<CssBorderStyle>,
    width: Option<f32>,
}

pub(super) fn border_components(value: &str) -> Option<BorderComponents> {
    let mut parsed = ParsedBorderComponents::default();
    for token in css_value_components(value) {
        parsed.insert(border_component(token)?)?;
    }
    (!value.trim().is_empty()).then_some(BorderComponents::Values {
        color: parsed.color,
        style: parsed.style,
        width: parsed.width,
    })
}

impl ParsedBorderComponents {
    fn insert(&mut self, component: BorderComponent) -> Option<()> {
        let inserted = match component {
            BorderComponent::Color(value) => self.color.replace(value).is_none(),
            BorderComponent::Style(value) => self.style.replace(value).is_none(),
            BorderComponent::Width(value) => self.width.replace(value).is_none(),
        };
        inserted.then_some(())
    }
}

fn border_component(value: &str) -> Option<BorderComponent> {
    border_style(value)
        .map(BorderComponent::Style)
        .or_else(|| border_color(value).map(BorderComponent::Color))
        .or_else(|| border_width(value).map(BorderComponent::Width))
}

fn border_width(value: &str) -> Option<f32> {
    match value.trim().to_ascii_lowercase().as_str() {
        "thin" => Some(THIN_BORDER_WIDTH),
        "medium" => Some(MEDIUM_BORDER_WIDTH),
        "thick" => Some(THICK_BORDER_WIDTH),
        _ => css_px(value),
    }
}

pub(super) fn border_style(value: &str) -> Option<CssBorderStyle> {
    match value.trim().to_ascii_lowercase().as_str() {
        "solid" => Some(CssBorderStyle::Solid),
        "dashed" => Some(CssBorderStyle::Dashed),
        "dotted" => Some(CssBorderStyle::Dotted),
        "none" | "hidden" => Some(CssBorderStyle::None),
        _ => None,
    }
}

pub(super) fn border_styles(value: &str) -> Option<[CssBorderStyle; BORDER_SIDE_COUNT]> {
    let values = value
        .split_whitespace()
        .map(border_style)
        .collect::<Option<Vec<_>>>()?;
    match values.as_slice() {
        [one] => Some([*one; BORDER_SIDE_COUNT]),
        [top, right] => Some([*top, *right, *top, *right]),
        [top, right, bottom] => Some([*top, *right, *bottom, *right]),
        [top, right, bottom, left] => Some([*top, *right, *bottom, *left]),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::{BorderComponents, border_components, border_style, border_styles};
    use crate::renderer::backends::html_interactive::style::CssBorderStyle;

    #[test]
    fn border_style_accepts_only_a_single_supported_keyword() {
        assert_eq!(border_style("2px solid red"), None);
        assert_eq!(border_style("dashed"), Some(CssBorderStyle::Dashed));
        assert_eq!(border_style("dotted"), Some(CssBorderStyle::Dotted));
        assert_eq!(border_style("hidden"), Some(CssBorderStyle::None));
        assert_eq!(border_style("solid bogus"), None);
        assert_eq!(border_style("2px invalid"), None);
    }

    #[test]
    fn border_styles_expands_one_to_three_values() {
        assert_eq!(border_styles("solid"), Some([CssBorderStyle::Solid; 4]));
        assert_eq!(
            border_styles("solid dashed"),
            Some([
                CssBorderStyle::Solid,
                CssBorderStyle::Dashed,
                CssBorderStyle::Solid,
                CssBorderStyle::Dashed,
            ])
        );
        assert_eq!(
            border_styles("solid dashed dotted"),
            Some([
                CssBorderStyle::Solid,
                CssBorderStyle::Dashed,
                CssBorderStyle::Dotted,
                CssBorderStyle::Dashed,
            ])
        );
    }

    #[test]
    fn border_styles_accepts_four_sides_and_rejects_excess_values() {
        assert_eq!(
            border_styles("solid dashed dotted none"),
            Some([
                CssBorderStyle::Solid,
                CssBorderStyle::Dashed,
                CssBorderStyle::Dotted,
                CssBorderStyle::None,
            ])
        );
        assert_eq!(border_styles("solid dashed dotted none hidden"), None);
    }

    #[test]
    fn border_components_require_each_token_to_match_a_border_component() {
        assert!(matches!(
            border_components("3px solid rgba(1, 2, 3, 0.5)"),
            Some(BorderComponents::Values { .. })
        ));
        assert!(border_components("solid bogus").is_none());
        assert!(border_components("solid solid").is_none());
    }

    #[test]
    fn border_styles_reject_unknown_tokens_instead_of_filtering_them() {
        assert!(border_styles("solid bogus").is_none());
    }
}
