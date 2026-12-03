use super::CssTextOrientation;
use unicode_vo::{Orientation, char_orientation};
use unicode_width::UnicodeWidthChar;

fn sideways(character: char, orientation: CssTextOrientation) -> bool {
    match orientation {
        CssTextOrientation::Upright => false,
        CssTextOrientation::Sideways => true,
        CssTextOrientation::Mixed => matches!(
            char_orientation(character),
            Orientation::Rotated | Orientation::TransformedOrRotated
        ),
    }
}

pub(super) fn oriented_runs(text: &str, orientation: CssTextOrientation) -> Vec<(&str, bool)> {
    let mut runs = Vec::new();
    let mut indices = text.char_indices();
    let Some((mut start, first)) = indices.next() else {
        return runs;
    };
    let mut rotated = sideways(first, orientation);
    for (index, character) in indices {
        let next = sideways(character, orientation);
        if character.width() != Some(0) && !(rotated && next) {
            runs.push((&text[start..index], rotated));
            start = index;
            rotated = next;
        }
    }
    runs.push((&text[start..], rotated));
    runs
}
