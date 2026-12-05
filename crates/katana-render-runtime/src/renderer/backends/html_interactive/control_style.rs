use super::super::html_document::HtmlDocumentNode;
use super::constants::{BUTTON_UA_BORDER_WIDTH, BUTTON_UA_HORIZONTAL_PADDING};
use super::document::{attribute, node_text};
use super::style::{CssBorderStyle, CssOutline, CssStyle};
use super::text_metrics::text_width;
use crate::markdown::svg_rasterize::SvgRasterizeOps;

const UA_CONTROL_FONT_SIZE: f32 = 13.3333;
const UA_CONTROL_LINE_HEIGHT: f32 = 15.3333;

pub(super) fn ua_control_style(style: &CssStyle) -> CssStyle {
    let mut style = style.clone();
    apply_control_typography(&mut style, SvgRasterizeOps::html_control_arial_family());
    style
}

fn apply_control_typography(style: &mut CssStyle, family: &str) {
    if style.explicit_typography {
        if family != "Arial"
            && style
                .font_family
                .trim_matches(['\'', '"'])
                .eq_ignore_ascii_case("Arial")
        {
            style.set_font_family(family.to_string());
        }
        return;
    }
    style.set_font_family(family.to_string());
    style.font_size = UA_CONTROL_FONT_SIZE;
    style.line_height = UA_CONTROL_LINE_HEIGHT;
    style.line_height_factor = None;
    style.normal_line_height = false;
}

pub(super) fn button_width(children: &[HtmlDocumentNode], width: f32, style: &CssStyle) -> f32 {
    if style.explicit_width {
        return style.explicit_width(width).unwrap_or(width);
    }
    (text_width(&node_text(children), style)
        + style.padding_left
        + style.padding_right
        + style.border_left_width()
        + style.border_right_width())
    .min(width)
}

pub(super) fn button_style(style: &CssStyle) -> CssStyle {
    let mut style = ua_control_style(style);
    if !style.explicit_background {
        style.background = Some("#efefef".to_string());
    }
    let has_author_border = style.explicit_border;
    style.border = Some(
        style
            .border
            .clone()
            .unwrap_or_else(|| "#6c757d".to_string()),
    );
    if !has_author_border {
        style.border_style = CssBorderStyle::Solid;
        style.border_width = BUTTON_UA_BORDER_WIDTH;
    }
    if !style.explicit_padding {
        style.padding_left = BUTTON_UA_HORIZONTAL_PADDING;
        style.padding_right = BUTTON_UA_HORIZONTAL_PADDING;
    }
    style
}

#[path = "control_style_select.rs"]
mod select;
pub(super) use select::{
    apply_disabled_select_color, apply_disabled_select_opacity, select_style,
    select_uses_native_arrow,
};
#[cfg(test)]
#[path = "control_style_select_tests.rs"]
mod select_tests;

pub(super) fn input_style(style: &CssStyle, focused: bool) -> CssStyle {
    let mut style = style.clone();
    apply_input_focus_outline(&mut style, focused);
    style.background = Some(
        style
            .background
            .clone()
            .unwrap_or_else(|| "#ffffff".to_string()),
    );
    if focused && style.outline.is_none() && !style.explicit_border {
        style.border = Some("#0969da".to_string());
    } else if style.border.is_none() {
        style.border = Some("#767676".to_string());
    }
    if !style.explicit_border {
        style.border_style = CssBorderStyle::Solid;
    }
    if style.border_width == 0.0 {
        style.border_width = 2.0;
    }
    style
}

fn apply_input_focus_outline(style: &mut CssStyle, focused: bool) {
    if focused && style.input_author_frame_override && style.outline.is_none() {
        style.outline = Some(CssOutline {
            width: 1.0,
            style: CssBorderStyle::Solid,
            style_explicit: true,
            color: Some("#005fcc".to_string()),
            color_explicit: true,
        });
    }
    if focused
        && let Some(outline) = &mut style.outline
        && !outline.style_explicit
    {
        outline.style = CssBorderStyle::Solid;
        if !outline.color_explicit {
            outline.color = Some("#0969da".to_string());
        }
    }
}

pub(super) fn visible_details_children(
    attributes: &[(String, String)],
    children: &[HtmlDocumentNode],
) -> Vec<HtmlDocumentNode> {
    let open = details_is_open(attributes);
    children
        .iter()
        .filter(|child| is_summary(child) || open)
        .cloned()
        .collect()
}

pub(super) fn details_is_open(attributes: &[(String, String)]) -> bool {
    attribute(attributes, "open").is_some()
}

pub(super) fn summary_height(style: &CssStyle) -> f32 {
    (style.height.unwrap_or(style.line_height) + style.padding_top + style.padding_bottom)
        .max(style.min_height)
}

fn is_summary(node: &&HtmlDocumentNode) -> bool {
    matches!(node, HtmlDocumentNode::Element { tag, .. } if tag == "summary")
}

#[cfg(test)]
mod tests {
    use super::{
        CssBorderStyle, CssStyle, apply_control_typography, apply_disabled_select_color,
        apply_disabled_select_opacity, button_style, button_width, select_style,
        select_uses_native_arrow, ua_control_style,
    };
    use crate::renderer::backends::html_document::HtmlDocumentNode;

    const UA_BORDER_WIDTH: f32 = 1.0;
    const NO_BORDER_WIDTH: f32 = 0.0;
    const AUTHORED_BORDER_WIDTH: f32 = 3.0;
    const DISABLED_SELECT_OPACITY: f32 = 0.7;
    const AUTHORED_DISABLED_SELECT_OPACITY: f32 = 0.4;

    #[test]
    fn focused_input_respects_author_border_and_outline() {
        for (value, expected) in [("none", "#767676"), ("3px solid invalid-color", "#0969da")] {
            let mut style = CssStyle::browser_default();
            style.apply("outline", value);
            let result = super::input_style(&style, true);
            assert_eq!(result.border.as_deref(), Some(expected));
            assert_eq!(style.outline.is_some(), value == "none");
        }
        let mut style = CssStyle::browser_default();
        style.apply("border", "2px solid red");
        assert_eq!(
            super::input_style(&style, true).border.as_deref(),
            Some("red")
        );
    }

    #[test]
    fn button_style_keeps_an_explicit_background() {
        let style = CssStyle {
            background: Some("#123456".to_string()),
            explicit_background: true,
            ..CssStyle::browser_default()
        };

        assert_eq!(button_style(&style).background.as_deref(), Some("#123456"));
    }

    #[test]
    fn ua_control_typography_is_used_only_without_author_typography() {
        let inherited = CssStyle::browser_default();
        let ua_input = CssStyle::from_element("input", &[], &inherited);
        let ua_input = ua_control_style(&ua_input);
        assert_eq!(
            ua_input.font_family,
            super::SvgRasterizeOps::html_control_arial_family()
        );
        assert!((ua_input.font_size - 13.3333).abs() < 0.001);

        let authored = CssStyle::from_element(
            "input",
            &[("style".to_string(), "font: 20px Inter".to_string())],
            &inherited,
        );
        let authored = ua_control_style(&authored);
        assert_eq!(authored.font_family, "Inter");
        assert_eq!(authored.font_size, 20.0);
    }

    #[test]
    fn arial_compatible_controls_preserve_the_authored_font_size() {
        let mut authored = CssStyle::from_element(
            "input",
            &[("style".into(), "font: 20px 'Arial'".into())],
            &CssStyle::browser_default(),
        );
        apply_control_typography(&mut authored, "Arial, sans-serif");
        assert_eq!(authored.font_family, "Arial, sans-serif");
        assert_eq!(authored.font_size, 20.0);
    }

    #[test]
    fn button_ua_box_metrics_include_padding_and_border() {
        let style = button_style(&CssStyle::browser_default());
        assert_eq!(style.padding_left, 6.0);
        assert_eq!(style.padding_right, 6.0);
        assert_eq!(style.border_width, 2.0);
        assert_eq!(style.border_left_width(), 2.0);
        assert_eq!(style.border_right_width(), 2.0);

        let children = [HtmlDocumentNode::Text("保存".to_string())];
        let width = button_width(&children, 1_000.0, &style);
        #[cfg(target_os = "linux")]
        let expected_width = 42.65625;
        #[cfg(not(target_os = "linux"))]
        let expected_width = 42.6666;
        assert!(
            (width - expected_width).abs() < 0.01,
            "unexpected UA button width: {width}"
        );
    }

    #[test]
    fn button_author_zero_padding_is_preserved() {
        let inherited = CssStyle::browser_default();
        let authored = CssStyle::from_element(
            "button",
            &[("style".to_string(), "padding:0;border:0".to_string())],
            &inherited,
        );
        let style = button_style(&authored);
        assert_eq!(style.padding_left, 0.0);
        assert_eq!(style.padding_right, 0.0);
        assert_eq!(style.border_width, 0.0);
    }

    #[test]
    fn select_style_uses_native_frame_defaults() {
        let native = select_style(&CssStyle::browser_default());
        assert_eq!(native.background.as_deref(), Some("#ffffff"));
        assert_eq!(native.border.as_deref(), Some("#767676"));
        assert_eq!(native.border_style, CssBorderStyle::Solid);
        assert_eq!(native.border_width, UA_BORDER_WIDTH);
        assert_eq!(
            (native.padding_left, native.padding_right),
            (NO_BORDER_WIDTH, NO_BORDER_WIDTH)
        );
        assert!(!select_uses_native_arrow(&styled_select("appearance:none")));
    }

    #[test]
    fn select_style_preserves_paintable_backgrounds() {
        assert_eq!(
            styled_select("background:#123456").background.as_deref(),
            Some("#123456")
        );
        assert_eq!(
            styled_select("background:linear-gradient(red, blue)")
                .background
                .as_deref(),
            Some("linear-gradient(red, blue)")
        );
        assert_eq!(
            styled_select("background:url(image.png)")
                .background
                .as_deref(),
            None
        );
        assert_eq!(
            styled_select("background:invalid").background.as_deref(),
            Some("#ffffff")
        );
    }

    #[test]
    fn select_style_distinguishes_none_from_invalid_border_shorthand() {
        let none = styled_select("border:none");
        assert_eq!(none.border_style, CssBorderStyle::None);
        assert_eq!(none.border_width, NO_BORDER_WIDTH);

        let invalid = styled_select("border:invalid");
        assert_eq!(invalid.background.as_deref(), Some("#ffffff"));
        assert_eq!(invalid.border.as_deref(), Some("#767676"));
        assert_eq!(invalid.border_style, CssBorderStyle::Solid);
        assert_eq!(invalid.border_width, UA_BORDER_WIDTH);
    }

    #[test]
    fn select_style_overlays_valid_border_components() {
        let shorthand = styled_select("border:3px solid #abcdef");
        assert_eq!(shorthand.border.as_deref(), Some("#abcdef"));
        assert_eq!(shorthand.border_width, AUTHORED_BORDER_WIDTH);

        let color = styled_select("border-color:#123456");
        assert_eq!(color.border.as_deref(), Some("#123456"));
        assert_eq!(color.border_style, CssBorderStyle::Solid);

        let style = styled_select("border-style:dashed");
        assert_eq!(style.border.as_deref(), Some("#767676"));
        assert_eq!(style.border_style, CssBorderStyle::Dashed);
    }

    #[test]
    fn select_disabled_state_applies_the_ua_text_color() {
        let mut default = select_style(&CssStyle::browser_default());
        apply_disabled_select_color(&mut default, true);
        apply_disabled_select_opacity(&mut default, true);
        assert_eq!(default.color, "#808080");
        assert_eq!(default.opacity, DISABLED_SELECT_OPACITY);

        let mut authored = styled_select("color:#123456;opacity:.4");
        apply_disabled_select_color(&mut authored, true);
        apply_disabled_select_opacity(&mut authored, true);
        assert_eq!(authored.color, "#123456");
        assert_eq!(authored.opacity, AUTHORED_DISABLED_SELECT_OPACITY);
    }

    fn styled_select(declaration: &str) -> CssStyle {
        let style = CssStyle::from_element(
            "select",
            &[("style".to_string(), declaration.to_string())],
            &CssStyle::browser_default(),
        );
        select_style(&style)
    }
}
