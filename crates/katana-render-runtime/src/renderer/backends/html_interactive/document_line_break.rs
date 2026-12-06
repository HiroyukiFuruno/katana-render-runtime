use icu_segmenter::LineSegmenter;
use unicode_linebreak::{BreakClass, break_property, linebreaks};

pub(in super::super) fn css_auto_linebreak_ends(text: &str) -> Vec<usize> {
    if !text.chars().any(is_conditional_japanese_starter) {
        return css_break_opportunities(text, line_break_ends(text));
    }
    /* WHY: Chromeのauto改行ではCJをIDとして扱い、他の禁則・結合制御は維持する。 */
    let mut normalized = String::with_capacity(text.len());
    let mut offsets = Vec::new();
    for (start, character) in text.char_indices() {
        normalized.push(if is_conditional_japanese_starter(character) {
            '一'
        } else {
            character
        });
        offsets.push((normalized.len(), start + character.len_utf8()));
    }
    let ends = line_break_ends(&normalized)
        .into_iter()
        .filter_map(|end| {
            offsets
                .binary_search_by_key(&end, |(offset, _)| *offset)
                .ok()
                .map(|index| offsets[index].1)
        })
        .collect();
    css_break_opportunities(text, ends)
}

fn line_break_ends(text: &str) -> Vec<usize> {
    if text
        .chars()
        .any(|character| break_property(character as u32) == BreakClass::ComplexContext)
    {
        /* WHY: UAX14のSA文字は辞書による単語境界判定が必要。既存のICU4X系列を使う。 */
        return LineSegmenter::new_dictionary(Default::default())
            .segment_str(text)
            .filter(|end| *end != 0)
            .collect();
    }
    linebreaks(text).map(|(end, _)| end).collect()
}

fn css_break_opportunities(text: &str, ends: Vec<usize>) -> Vec<usize> {
    let mut ends = suppress_slash_letter_breaks(text, ends);
    /* WHY: Chromeは数字に挟まれたASCIIハイフンの直後で折り返せる。 */
    const HYPHEN_CONTEXT_BYTES: usize = 3;
    for (index, neighbors) in text.as_bytes().windows(HYPHEN_CONTEXT_BYTES).enumerate() {
        if let [left, b'-', right] = neighbors
            && left.is_ascii_digit()
            && right.is_ascii_digit()
        {
            let end = index + 2;
            if let Err(position) = ends.binary_search(&end) {
                ends.insert(position, end);
            }
        }
    }
    ends
}

pub(super) fn suppress_slash_letter_breaks(text: &str, ends: Vec<usize>) -> Vec<usize> {
    ends.into_iter()
        .filter(|&end| {
            let Some('/') = text[..end].chars().next_back() else {
                return true;
            };
            !text[end..].chars().next().is_some_and(is_css_letter)
        })
        .collect()
}

/* CSS Textのslash/letter規則はGeneral Category Lを対象にする。直接の
 * category table依存がないため、現状はASCII letterを保守的に扱う。 */
pub(super) fn is_css_letter(character: char) -> bool {
    character.is_ascii_alphabetic()
}

fn is_conditional_japanese_starter(character: char) -> bool {
    break_property(character as u32) == BreakClass::ConditionalJapaneseStarter
}

#[cfg(test)]
mod tests {
    use super::{css_auto_linebreak_ends, css_break_opportunities};

    #[test]
    fn thai_dictionary_finds_breaks_inside_space_separated_phrases() {
        let prefix = "เป็นมนุษย์สุดประเสริฐเลิศคุณค่า กว่าบรรดาฝูง";
        let text = format!("{prefix}สัตว์เดรัจฉาน จงฝ่าฟันพัฒนาวิชาการ");
        let ends = css_auto_linebreak_ends(&text);
        assert!(ends.contains(&prefix.len()));
        assert!(ends.len() > text.split_whitespace().count());
        assert!(ends.iter().all(|&end| text.is_char_boundary(end)));
    }

    #[test]
    fn numeric_hyphen_inserts_a_single_sorted_break() {
        let text = "12-34";
        let expected = vec![3, text.len()];
        assert_eq!(css_break_opportunities(text, vec![text.len()]), expected);
        assert_eq!(css_break_opportunities(text, expected.clone()), expected);
        assert_eq!(css_break_opportunities("a-b", vec![3]), vec![3]);
    }
}
