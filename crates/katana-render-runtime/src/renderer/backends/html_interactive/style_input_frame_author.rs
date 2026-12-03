use super::super::style_declaration_cache;
use super::CssStyle;
use cssparser::Parser;
use cssparser_color::Color;

impl CssStyle {
    pub(in crate::renderer::backends::html_interactive) fn apply_input_frame_author_override(
        &mut self,
        source: Option<&str>,
    ) {
        let Some(source) = source else {
            return;
        };
        let mut candidate =
            Self::browser_default_for_viewport(self.viewport_width, self.viewport_height);
        candidate.apply_element_declarations(source, self, Some("input"));
        self.input_author_frame_override = candidate.appearance_none
            || (candidate.explicit_background && input_background_overrides_native_frame(source))
            || candidate.explicit_border
            || candidate.explicit_border_radius
            || candidate.explicit_padding;
    }
}

fn input_background_overrides_native_frame(source: &str) -> bool {
    style_declaration_cache::get_or_parse(source)
        .iter()
        .filter(|declaration| declaration.name.starts_with("background"))
        .any(|declaration| {
            !declaration.name.eq_ignore_ascii_case("background-color")
                || !is_proven_invalid_background_color(&declaration.value)
        })
}

fn is_proven_invalid_background_color(value: &str) -> bool {
    let value = value.trim();
    !css_color_parses(value)
        && (is_non_color_identifier(value) || is_supported_color_function(value))
}

fn css_color_parses(value: &str) -> bool {
    let mut parser = Parser::new(value);
    Color::parse(&mut parser).is_ok() && parser.expect_exhausted().is_ok()
}

fn is_non_color_identifier(value: &str) -> bool {
    !is_css_wide_keyword(value)
        && value
            .chars()
            .all(|character| character.is_ascii_alphanumeric() || matches!(character, '-' | '_'))
}

fn is_css_wide_keyword(value: &str) -> bool {
    matches!(
        value.to_ascii_lowercase().as_str(),
        "inherit" | "initial" | "unset" | "revert" | "revert-layer"
    )
}

fn is_supported_color_function(value: &str) -> bool {
    let Some((name, arguments)) = value.split_once('(') else {
        return false;
    };
    arguments.ends_with(')')
        && matches!(
            name.trim().to_ascii_lowercase().as_str(),
            "rgb" | "rgba" | "hsl" | "hsla" | "hwb" | "lab" | "lch" | "oklab" | "oklch" | "color"
        )
}

#[cfg(test)]
mod tests {
    use super::CssStyle;

    #[test]
    fn input_color_guard_distinguishes_css_wide_keywords_and_functions() {
        for keyword in ["inherit", "INITIAL", "unset", "revert", "revert-layer"] {
            assert!(super::is_css_wide_keyword(keyword));
        }
        assert!(!super::is_supported_color_function("invalid"));
        assert!(super::is_supported_color_function("rgb(invalid)"));
        assert!(!super::is_supported_color_function("unknown(invalid)"));
    }

    fn input_style(source: &str) -> CssStyle {
        let mut style = CssStyle::browser_default();
        style.apply_input_frame_author_override(Some(source));
        style
    }

    #[test]
    fn invalid_known_background_color_keeps_the_native_input_frame() {
        for source in ["background-color:bogus", "background-color:hwb(bogus)"] {
            assert!(!input_style(source).input_author_frame_override, "{source}");
        }
    }

    #[test]
    fn background_color_functions_outside_the_validator_keep_generic_handling() {
        for source in [
            "background-color:color-mix(in srgb, red, blue)",
            "background-color:light-dark(white, black)",
        ] {
            assert!(input_style(source).input_author_frame_override, "{source}");
        }
    }

    #[test]
    fn background_shorthand_keeps_generic_handling() {
        assert!(input_style("background:bogus").input_author_frame_override);
    }
}
