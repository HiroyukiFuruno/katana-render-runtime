use super::super::super::style::{CssBoxSizing, CssStyle};
use super::super::cell::table_row_styles;
use super::super::content::MeasuredTableRow;

const BROWSER_LAYOUT_UNITS_PER_PIXEL: f32 = 64.0;

pub(super) fn all_rows_unconstrained(rows: &[MeasuredTableRow<'_>], style: &CssStyle) -> bool {
    rows.iter().all(|row| {
        row.height > 0.0
            && row.cells.first().is_some_and(|first| {
                table_row_styles(first.cell, style)
                    .1
                    .children_height()
                    .is_none()
            })
            && row.cells.iter().all(|cell| {
                cell.placement.rowspan == 1 && cell.measurement.minimum_row_height <= 0.0
            })
    })
}

pub(super) fn distribute_explicit_table_height(
    heights: &mut [f32],
    style: &CssStyle,
    proportional: bool,
) {
    let Some(target) = explicit_row_track_height(style) else {
        return;
    };
    let spacing =
        super::super::table_border_spacing(style) * heights.len().saturating_sub(1) as f32;
    let current = heights.iter().sum::<f32>() + spacing;
    let extra = target - current;
    if extra <= 0.0 || heights.is_empty() {
        return;
    }
    if !proportional {
        let per_row = extra / heights.len() as f32;
        for height in heights {
            *height += per_row;
        }
        return;
    }
    distribute_proportional(heights, extra);
}

fn explicit_row_track_height(style: &CssStyle) -> Option<f32> {
    let target = style.children_height()?;
    let shared_border = if style.border_collapse && style.box_sizing == CssBoxSizing::BorderBox {
        (style.border_top_width() + style.border_bottom_width())
            * super::super::COLLAPSED_BORDER_SHARE
    } else {
        0.0
    };
    Some(target + shared_border)
}

fn distribute_proportional(heights: &mut [f32], extra: f32) {
    /* WHY: proportionalは全rowの高さが正でrowspanがない場合のみ選択される。 */
    let total = heights.iter().sum::<f32>();
    let mut distributed = 0.0;
    for index in 0..heights.len().saturating_sub(1) {
        let share = extra * heights[index] / total;
        let rounded =
            (share * BROWSER_LAYOUT_UNITS_PER_PIXEL).floor() / BROWSER_LAYOUT_UNITS_PER_PIXEL;
        heights[index] += rounded;
        distributed += rounded;
    }
    if let Some(last) = heights.last_mut() {
        *last += extra - distributed;
    }
}

#[cfg(test)]
mod tests {
    use super::distribute_explicit_table_height;
    use crate::renderer::backends::html_interactive::style::CssStyle;

    #[test]
    fn proportional_auto_rows_keep_one_sixty_fourth_remainder_in_last_row() {
        let mut style = CssStyle::browser_default();
        style.apply("height", "100px");
        let mut heights = [10.0, 20.0, 30.0];
        distribute_explicit_table_height(&mut heights, &style, true);
        assert_eq!(heights.iter().sum::<f32>() + 4.0, 100.0);
        assert!((heights[0] - 16.0).abs() < 0.001);
        assert!((heights[1] - 32.0).abs() < 0.001);
        assert!((heights[2] - 48.0).abs() < 0.001);
    }

    #[test]
    fn collapsed_border_box_reserves_only_shared_outer_border() {
        let mut style = CssStyle::browser_default();
        style.apply("height", "60px");
        style.apply("box-sizing", "border-box");
        style.apply("border-collapse", "collapse");
        style.apply("border", "1px solid black");
        let mut heights = [14.0, 14.0, 14.0];
        distribute_explicit_table_height(&mut heights, &style, true);
        assert_eq!(heights.iter().sum::<f32>(), 59.0);
        assert_eq!(heights[0], 19.65625);
    }

    #[test]
    fn explicit_or_spanned_rows_keep_legacy_equal_distribution() {
        let mut style = CssStyle::browser_default();
        style.apply("height", "100px");
        let mut heights = [10.0, 20.0, 30.0];
        distribute_explicit_table_height(&mut heights, &style, false);
        assert_eq!(heights, [22.0, 32.0, 42.0]);
    }

    #[test]
    fn explicit_height_does_not_shrink_content_or_create_rows() {
        let mut style = CssStyle::browser_default();
        style.apply("height", "10px");
        let mut heights = [20.0, 30.0];
        distribute_explicit_table_height(&mut heights, &style, true);
        assert_eq!(heights, [20.0, 30.0]);
        let mut empty = [];
        distribute_explicit_table_height(&mut empty, &style, true);
        assert!(empty.is_empty());
    }

    #[test]
    fn automatic_table_height_leaves_row_tracks_unchanged() {
        let style = CssStyle::browser_default();
        let mut heights = [12.0, 18.0];
        distribute_explicit_table_height(&mut heights, &style, true);
        assert_eq!(heights, [12.0, 18.0]);
    }
}
