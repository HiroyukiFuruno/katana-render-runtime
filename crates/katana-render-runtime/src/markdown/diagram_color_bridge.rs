use cssparser::Parser;
use cssparser_color::Color;

use super::DiagramTryCatchScope;
use super::diagram_bridge_registration::install_callback;
use crate::private_v8 as v8;

const COLOR_ARG: i32 = 0;

pub(super) fn install(scope: &mut DiagramTryCatchScope<'_, '_, '_, '_>) -> Result<(), String> {
    let context = scope.get_current_context();
    let global = context.global(scope);
    install_callback(
        scope,
        global,
        "__katanaIsValidCssColor",
        is_valid_color_callback,
        "CSS color validation",
    )
}

fn is_valid_color_callback(
    scope: &mut v8::PinScope,
    args: v8::FunctionCallbackArguments,
    mut return_value: v8::ReturnValue<v8::Value>,
) {
    let value = args.get(COLOR_ARG).to_rust_string_lossy(scope);
    return_value.set(v8::Boolean::new(scope, is_valid_canvas_color(&value)).into());
}

fn is_valid_canvas_color(value: &str) -> bool {
    let value = value.trim();
    if value.is_empty() {
        return false;
    }
    if is_canvas_system_color(value) || value.eq_ignore_ascii_case("currentColor") {
        return true;
    }
    let mut parser = Parser::new(value);
    Color::parse(&mut parser).is_ok() && parser.expect_exhausted().is_ok()
}

fn is_canvas_system_color(value: &str) -> bool {
    [
        "AccentColor",
        "AccentColorText",
        "ActiveText",
        "ButtonBorder",
        "ButtonFace",
        "ButtonText",
        "Canvas",
        "CanvasText",
        "Field",
        "FieldText",
        "GrayText",
        "Highlight",
        "HighlightText",
        "LinkText",
        "Mark",
        "MarkText",
        "SelectedItem",
        "SelectedItemText",
        "VisitedText",
    ]
    .iter()
    .any(|name| name.eq_ignore_ascii_case(value))
}

#[cfg(test)]
mod tests {
    use super::is_valid_canvas_color;

    #[test]
    fn canvas_color_validation_rejects_non_colors_without_rewriting_them() {
        for value in [
            "",
            " \t",
            "7px",
            "panelcolor",
            "light-dark(red, blue)",
            "inherit",
        ] {
            assert!(!is_valid_canvas_color(value), "{value}");
        }
        for value in [
            "gray",
            "AccentColor",
            "CanvasText",
            "transparent",
            "currentColor",
        ] {
            assert!(is_valid_canvas_color(value), "{value}");
        }
    }
}
