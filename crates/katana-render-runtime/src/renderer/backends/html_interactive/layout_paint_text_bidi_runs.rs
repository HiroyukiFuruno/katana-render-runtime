use crate::markdown::svg_rasterize::HtmlPaintFontRun;
use std::ops::Range;
use unicode_bidi::{BidiInfo, Level};

pub(super) fn visual_font_runs(runs: Vec<HtmlPaintFontRun>) -> Vec<HtmlPaintFontRun> {
    let text: String = runs.iter().map(|run| run.text.as_str()).collect();
    if text.is_ascii() {
        return runs;
    }
    let bidi = BidiInfo::new(&text, Some(Level::ltr()));
    if !bidi.has_rtl() {
        return runs;
    }
    let ranges = font_run_ranges(&runs);
    let mut output = Vec::new();
    for paragraph in &bidi.paragraphs {
        let (levels, visual) = bidi.visual_runs(paragraph, paragraph.range.clone());
        for range in visual {
            let mut fragments = intersecting_runs(&runs, &ranges, &range);
            if levels[range.start].is_rtl() {
                fragments.reverse();
            }
            output.extend(fragments);
        }
    }
    output
}

fn font_run_ranges(runs: &[HtmlPaintFontRun]) -> Vec<Range<usize>> {
    let mut start = 0;
    runs.iter()
        .map(|run| {
            let end = start + run.text.len();
            let range = start..end;
            start = end;
            range
        })
        .collect()
}

fn intersecting_runs(
    runs: &[HtmlPaintFontRun],
    ranges: &[Range<usize>],
    visual: &Range<usize>,
) -> Vec<HtmlPaintFontRun> {
    runs.iter()
        .zip(ranges)
        .filter_map(|(run, range)| {
            let start = visual.start.max(range.start);
            let end = visual.end.min(range.end);
            if start >= end {
                return None;
            }
            Some(HtmlPaintFontRun {
                family: run.family.clone(),
                text: run.text[start - range.start..end - range.start].to_owned(),
                variations: run.variations.clone(),
            })
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn arabic_fallback_runs_follow_visual_order_with_logical_word_text() {
        let input = [("Arabic", "لكن"), ("Latin", " "), ("Arabic", "أوضح")];
        let runs = input
            .into_iter()
            .map(|(family, text)| HtmlPaintFontRun::plain(family.into(), text.into()))
            .collect();
        let visual = visual_font_runs(runs);
        assert_eq!(
            visual
                .iter()
                .map(|run| run.text.as_str())
                .collect::<Vec<_>>(),
            ["أوضح", " ", "لكن"]
        );
        assert_eq!(visual[1].family, "Latin");
    }
}
