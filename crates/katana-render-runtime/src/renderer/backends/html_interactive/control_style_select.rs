use super::super::style::CssSelectBackground;
use super::{CssBorderStyle, CssStyle, ua_control_style};

const SELECT_UA_BORDER_COLOR: &str = "#767676";
const SELECT_UA_BACKGROUND: &str = "#ffffff";
const SELECT_UA_BORDER_WIDTH: f32 = 1.0;
const SELECT_UA_TEXT_COLOR: &str = "#000000";
const SELECT_DISABLED_COLOR: &str = "#808080";
const SELECT_DISABLED_OPACITY: f32 = 0.7;

pub(in crate::renderer::backends::html_interactive) fn select_style(author: &CssStyle) -> CssStyle {
    let mut style = ua_control_style(author);
    if !style.explicit_color {
        style.color = SELECT_UA_TEXT_COLOR.to_string();
    }
    apply_select_background(author, &mut style);
    apply_select_ua_border(&mut style);
    overlay_select_author_border(author, &mut style);
    if !style.explicit_padding {
        style.padding_left = 0.0;
        style.padding_right = 0.0;
    }
    style
}

pub(in crate::renderer::backends::html_interactive) fn select_uses_native_arrow(
    style: &CssStyle,
) -> bool {
    !style.appearance_none
}

pub(in crate::renderer::backends::html_interactive) fn apply_disabled_select_color(
    style: &mut CssStyle,
    disabled: bool,
) {
    if disabled {
        if !style.explicit_color {
            style.color = SELECT_DISABLED_COLOR.to_string();
        }
    }
}

pub(in crate::renderer::backends::html_interactive) fn apply_disabled_select_opacity(
    style: &mut CssStyle,
    disabled: bool,
) {
    if disabled {
        if !style.explicit_opacity {
            style.opacity = SELECT_DISABLED_OPACITY;
        }
    }
}

fn apply_select_background(author: &CssStyle, style: &mut CssStyle) {
    match &author.select_background {
        CssSelectBackground::Unspecified => {
            style.background = Some(SELECT_UA_BACKGROUND.to_string());
        }
        CssSelectBackground::Paintable(background) => style.background = Some(background.clone()),
        CssSelectBackground::Transparent => style.background = None,
    }
}

fn apply_select_ua_border(style: &mut CssStyle) {
    style.border = Some(SELECT_UA_BORDER_COLOR.to_string());
    style.border_style = CssBorderStyle::Solid;
    style.border_width = SELECT_UA_BORDER_WIDTH;
    clear_select_border_edges(style);
}

fn clear_select_border_edges(style: &mut CssStyle) {
    style.border_top_style = None;
    style.border_right_style = None;
    style.border_bottom_style = None;
    style.border_left_style = None;
    style.border_top_width = None;
    style.border_right_width = None;
    style.border_bottom_width = None;
    style.border_left_width = None;
    style.border_top_color = None;
    style.border_right_color = None;
    style.border_bottom_color = None;
    style.border_left_color = None;
}

fn overlay_select_author_border(author: &CssStyle, style: &mut CssStyle) {
    if author.border_shorthand_explicit {
        copy_select_border(author, style);
        return;
    }
    if author.border.is_some() {
        style.border = author.border.clone();
    }
    if author.border_style_explicit {
        style.border_style = author.border_style;
    }
    if author.border_width_explicit {
        style.border_width = author.border_width;
    }
    copy_select_border_edges(author, style);
}

fn copy_select_border(author: &CssStyle, style: &mut CssStyle) {
    style.border = author.border.clone();
    style.border_style = author.border_style;
    style.border_width = author.border_width;
    copy_select_border_edges(author, style);
}

fn copy_select_border_edges(author: &CssStyle, style: &mut CssStyle) {
    copy_select_border_edge(&author.border_top_style, &mut style.border_top_style);
    copy_select_border_edge(&author.border_right_style, &mut style.border_right_style);
    copy_select_border_edge(&author.border_bottom_style, &mut style.border_bottom_style);
    copy_select_border_edge(&author.border_left_style, &mut style.border_left_style);
    copy_select_border_edge(&author.border_top_width, &mut style.border_top_width);
    copy_select_border_edge(&author.border_right_width, &mut style.border_right_width);
    copy_select_border_edge(&author.border_bottom_width, &mut style.border_bottom_width);
    copy_select_border_edge(&author.border_left_width, &mut style.border_left_width);
    copy_select_border_edge(&author.border_top_color, &mut style.border_top_color);
    copy_select_border_edge(&author.border_right_color, &mut style.border_right_color);
    copy_select_border_edge(&author.border_bottom_color, &mut style.border_bottom_color);
    copy_select_border_edge(&author.border_left_color, &mut style.border_left_color);
}

fn copy_select_border_edge<T: Clone>(author: &Option<T>, style: &mut Option<T>) {
    if let Some(author) = author {
        *style = Some(author.clone());
    }
}
