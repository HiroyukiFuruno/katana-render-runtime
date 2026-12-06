use super::CssDeclaration;

const BOX_SHORTHAND_VALUE_COUNT: usize = 4;

pub(super) fn expand_box_shorthand(
    name: &str,
    value: &str,
    important: bool,
) -> Option<Vec<CssDeclaration>> {
    let sides = match name {
        "padding" => return expand_padding_shorthand(value, important),
        "padding-top" | "padding-right" | "padding-bottom" | "padding-left" => {
            return (!is_supported_padding_component(value)).then(Vec::new);
        }
        "margin" => parse_box_sides(value)?,
        _ => return None,
    };

    Some(box_declarations(name, sides, important))
}

fn expand_padding_shorthand(value: &str, important: bool) -> Option<Vec<CssDeclaration>> {
    let Some(sides) = parse_box_sides(value) else {
        return Some(Vec::new());
    };
    sides
        .iter()
        .all(|side| is_supported_padding_component(side))
        .then(|| box_declarations("padding", sides, important))
        .or(Some(Vec::new()))
}

fn box_declarations(
    name: &str,
    sides: [String; BOX_SHORTHAND_VALUE_COUNT],
    important: bool,
) -> Vec<CssDeclaration> {
    ["top", "right", "bottom", "left"]
        .into_iter()
        .zip(sides)
        .map(|(direction, value)| CssDeclaration {
            name: format!("{name}-{direction}"),
            value,
            important,
        })
        .collect()
}

pub(super) fn is_supported_padding_component(value: &str) -> bool {
    let value = value.trim();
    if value.starts_with("var(")
        || ["min(", "max(", "clamp("]
            .iter()
            .any(|prefix| value.starts_with(prefix))
    {
        return true;
    }
    ["vmin", "vmax", "rem", "px", "em", "vw", "vh", "%", ""]
        .into_iter()
        .find_map(|unit| value.strip_suffix(unit))
        .is_some_and(is_non_negative_scalar)
}

fn is_non_negative_scalar(value: &str) -> bool {
    value
        .trim()
        .parse::<f64>()
        .is_ok_and(|number| number.is_finite() && number >= 0.0)
}

fn parse_box_sides(value: &str) -> Option<[String; BOX_SHORTHAND_VALUE_COUNT]> {
    let values = value
        .split_whitespace()
        .map(ToString::to_string)
        .collect::<Vec<_>>();
    match values.as_slice() {
        [all] => Some([all.clone(), all.clone(), all.clone(), all.clone()]),
        [vertical, horizontal] => Some([
            vertical.clone(),
            horizontal.clone(),
            vertical.clone(),
            horizontal.clone(),
        ]),
        [top, horizontal, bottom] => Some([
            top.clone(),
            horizontal.clone(),
            bottom.clone(),
            horizontal.clone(),
        ]),
        [top, right, bottom, left] => {
            Some([top.clone(), right.clone(), bottom.clone(), left.clone()])
        }
        _ => None,
    }
}
