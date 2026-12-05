use crate::renderer::backends::html_interactive::{
    document::border_color,
    style::{CssSelectBackground, CssStyle},
    svg::background_is_paintable,
};
use crate::renderer::backends::html_interactive::{
    document::{attribute, single_border_color},
    style_declaration_cache,
};
use taffy::style::Display;

impl CssStyle {
    pub(crate) fn apply_display(&mut self, value: &str) {
        let Some((display, inline)) = display_value(value) else {
            return;
        };
        self.display = display;
        self.inline_block = inline.is_some();
        self.inline_atomic = inline.unwrap_or(false);
    }

    pub(in crate::renderer::backends::html_interactive) fn element_has_display_none(
        attributes: &[(String, String)],
    ) -> bool {
        let display = attribute(attributes, "style").and_then(|source| {
            style_declaration_cache::get_or_parse(source)
                .iter()
                .rev()
                .filter(|declaration| declaration.name.eq_ignore_ascii_case("display"))
                .find_map(|declaration| display_value(&declaration.value))
        });
        display.map_or_else(
            || attribute(attributes, "hidden").is_some(),
            |(display, _)| display == Display::None,
        )
    }

    pub(crate) fn apply_color(&mut self, value: &str) {
        if value.trim().eq_ignore_ascii_case("initial") {
            self.color = "#000000".to_string();
            self.explicit_color = true;
            return;
        }
        if let Some(color) = single_border_color(value) {
            self.color = color;
            self.explicit_color = true;
        }
    }

    pub(crate) fn apply_background(&mut self, value: &str) {
        self.background = Some(value.to_string());
        self.explicit_background = true;
        if let Some(background) = select_background(value) {
            self.select_background = background;
        }
    }
}

fn select_background(value: &str) -> Option<CssSelectBackground> {
    if background_is_paintable(value) {
        return Some(CssSelectBackground::Paintable(value.to_string()));
    }
    let value = value.trim();
    if value.starts_with("url(") {
        return Some(
            border_color(value)
                .map(CssSelectBackground::Paintable)
                .unwrap_or(CssSelectBackground::Transparent),
        );
    }
    if value.contains('(') || value.contains(char::is_whitespace) {
        return Some(CssSelectBackground::Transparent);
    }
    None
}

fn display_value(value: &str) -> Option<(Display, Option<bool>)> {
    match value.trim().to_ascii_lowercase().as_str() {
        "inline" => Some((Display::Block, Some(false))),
        "inline-block" => Some((Display::Block, Some(true))),
        "inline-flex" => Some((Display::Flex, Some(true))),
        "inline-grid" => Some((Display::Grid, Some(true))),
        _ => value.parse().ok().map(|display| (display, None)),
    }
}
