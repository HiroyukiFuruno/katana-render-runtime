use super::{
    FontShape, cached_shaped_run_with_trim, html_font_db_for_measured_text, matching_font_face,
    resolved_font_runs, usvg,
};
use crate::markdown::svg_rasterize::font::platform::{PlatformFontStrategy, font_platform};

type ResolvedHtmlRuns = (
    std::sync::Arc<usvg::fontdb::Database>,
    Vec<(usvg::fontdb::ID, String)>,
);

pub(super) fn advance_runs(
    database: &std::sync::Arc<usvg::fontdb::Database>,
    runs: Vec<(usvg::fontdb::ID, String)>,
    shape: FontShape,
    settings: Option<&str>,
) -> Option<f32> {
    let run_count = runs.len();
    runs.into_iter()
        .enumerate()
        .try_fold(0.0, |advance, (index, (face_id, run))| {
            let shape = if index + 1 == run_count {
                shape
            } else {
                shape.without_following_context()
            };
            cached_shaped_run_with_trim(database, face_id, &run, shape, settings)
                .map(|width| advance + width)
        })
}

#[cfg(test)]
pub(in crate::markdown::svg_rasterize) fn html_text_font_runs(
    text: &str,
    font_family: &str,
    font_weight: u16,
    italic: bool,
) -> Option<Vec<(String, String)>> {
    let (database, runs) = resolve_html_runs(text, font_family, font_weight, italic)?;
    runs.into_iter()
        .map(|(face_id, run)| {
            let face = database.face(face_id)?;
            let family = face.families.first()?.0.clone();
            Some((family, run))
        })
        .collect()
}

pub(in crate::markdown::svg_rasterize) fn html_text_paint_runs(
    text: &str,
    font_family: &str,
    font_weight: u16,
    italic: bool,
) -> Option<Vec<crate::markdown::svg_rasterize::HtmlPaintFontRun>> {
    let (database, runs) = resolve_html_runs(text, font_family, font_weight, italic)?;
    runs.into_iter()
        .map(|(id, run)| {
            let family = font_platform().paint_family(database.face(id)?)?;
            Some(crate::markdown::svg_rasterize::HtmlPaintFontRun::plain(
                family, run,
            ))
        })
        .collect()
}

fn resolve_html_runs(
    text: &str,
    family: &str,
    weight: u16,
    italic: bool,
) -> Option<ResolvedHtmlRuns> {
    let database = html_font_db_for_measured_text(family, text, weight, italic);
    let base = matching_font_face(&database, family, weight, italic)?;
    let runs = resolved_font_runs(&database, base, family, text, weight, italic);
    Some((database, runs))
}
