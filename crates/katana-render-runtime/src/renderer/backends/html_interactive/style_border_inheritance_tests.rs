use super::{CssBorderStyle, CssStyle};

#[test]
fn border_inherit_copies_parent_computed_border_after_an_earlier_declaration() {
    let parent = CssStyle::from_attributes(
        &[("style".to_string(), "border:3px solid #abcdef".to_string())],
        &CssStyle::browser_default(),
    );
    let child = CssStyle::from_attributes(
        &[(
            "style".to_string(),
            "border:1px dashed red;border:inherit".to_string(),
        )],
        &parent,
    );

    assert_eq!(child.border.as_deref(), Some("#abcdef"));
    assert_eq!(child.border_style, CssBorderStyle::Solid);
    assert_eq!(child.border_width, 3.0);
}

#[test]
fn border_side_inherit_uses_the_parent_side_without_changing_other_child_sides() {
    let parent = CssStyle::from_attributes(
        &[(
            "style".to_string(),
            "border:1px solid red;border-top:4px dotted blue".to_string(),
        )],
        &CssStyle::browser_default(),
    );
    let child = CssStyle::from_attributes(
        &[(
            "style".to_string(),
            "border:2px dashed green;border-top:inherit".to_string(),
        )],
        &parent,
    );

    assert_eq!(child.border_top_width, Some(4.0));
    assert_eq!(child.border_top_style, Some(CssBorderStyle::Dotted));
    assert_eq!(child.border_top_color.as_deref(), Some("blue"));
    assert_eq!(child.border_style, CssBorderStyle::Dashed);
    assert_eq!(child.border_width, 2.0);
}
