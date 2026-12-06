use super::{CssBorderStyle, CssStyle, select_style};

const UA_BORDER_WIDTH: f32 = 1.0;
const PARENT_COLOR: &str = "#cc0000";

#[test]
fn select_honors_author_border_width_longhand() {
    assert_eq!(styled_select("border-width:4px").border_width, 4.0);
}

#[test]
fn select_keeps_untouched_ua_edges_for_a_single_side_width() {
    let style = styled_select("border-top-width:4px");

    assert_eq!(style.border_top_width, Some(4.0));
    assert_eq!(style.border_right_width, None);
    assert_eq!(style.border_bottom_width, None);
    assert_eq!(style.border_left_width, None);
    assert_eq!(style.border_width, UA_BORDER_WIDTH);
    assert_eq!(style.border_style, CssBorderStyle::Solid);
}

#[test]
fn select_keeps_the_prior_background_after_an_invalid_declaration() {
    assert_eq!(
        styled_select("background:#123456;background:invalid")
            .background
            .as_deref(),
        Some("#123456")
    );
}

#[test]
fn select_uses_a_url_background_color_fallback_without_painting_the_image() {
    assert_eq!(
        styled_select("background:url(missing.png) #234567")
            .background
            .as_deref(),
        Some("#234567")
    );
    assert_eq!(
        styled_select("background:url(missing.png)").background,
        None
    );
    assert_eq!(
        styled_select("background:url(missing.png) center").background,
        None
    );
}

#[test]
fn select_color_inherit_and_unset_preserve_the_parent_used_color() {
    let mut parent = CssStyle::browser_default();
    parent.color = PARENT_COLOR.to_string();
    for value in ["inherit", "unset", "currentColor"] {
        let author = CssStyle::from_element(
            "select",
            &[("style".to_string(), format!("color:{value}"))],
            &parent,
        );

        let style = select_style(&author);
        assert_eq!(style.color, PARENT_COLOR, "{value}");
        assert!(style.explicit_color, "{value}");
    }
}

#[test]
fn select_color_initial_uses_explicit_black_instead_of_the_parent_color() {
    let mut parent = CssStyle::browser_default();
    parent.color = PARENT_COLOR.to_string();
    let author = CssStyle::from_element(
        "select",
        &[("style".to_string(), "color:initial".to_string())],
        &parent,
    );

    let style = select_style(&author);
    assert_eq!(style.color, "#000000");
    assert!(style.explicit_color);
}

fn styled_select(declaration: &str) -> CssStyle {
    let inherited = CssStyle::browser_default();
    let author = CssStyle::from_element(
        "select",
        &[("style".to_string(), declaration.to_string())],
        &inherited,
    );
    select_style(&author)
}

#[test]
fn select_background_provenance_does_not_change_the_generic_style_value() {
    let inherited = CssStyle::browser_default();
    let style = CssStyle::from_element(
        "div",
        &[(
            "style".to_string(),
            "background:url(missing.png) #234567".to_string(),
        )],
        &inherited,
    );

    assert_eq!(
        style.background.as_deref(),
        Some("url(missing.png) #234567")
    );
}
