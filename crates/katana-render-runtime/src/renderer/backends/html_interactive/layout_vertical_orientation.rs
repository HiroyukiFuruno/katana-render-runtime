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

#[cfg(test)]
mod tests {
    use super::{CssTextOrientation, oriented_runs};

    #[test]
    fn vertical_orientation_preserves_combining_marks_and_mixed_scripts() {
        let text = "A\u{0301}B漢字C";
        assert_eq!(
            oriented_runs(text, CssTextOrientation::Mixed),
            vec![
                ("A\u{0301}B", true),
                ("漢", false),
                ("字", false),
                ("C", true)
            ]
        );
        assert_eq!(
            oriented_runs(text, CssTextOrientation::Sideways),
            vec![(text, true)]
        );
        assert_eq!(
            oriented_runs("A\u{0301}漢", CssTextOrientation::Upright),
            vec![("A\u{0301}", false), ("漢", false)]
        );
        assert!(oriented_runs("", CssTextOrientation::Mixed).is_empty());
    }
}
