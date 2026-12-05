use crate::markdown::svg_rasterize::native_html_faces;
use resvg::usvg::fontdb::FaceInfo;

#[cfg(test)]
#[path = "svg_rasterize_text_native_html_preserved_face_tests.rs"]
mod tests;

pub(super) fn paint_family(face: &FaceInfo) -> Option<String> {
    let family = &face.families.first()?.0;
    if face.post_script_name.starts_with("HiraginoSans-W")
        && face
            .families
            .iter()
            .any(|(name, _)| name.eq_ignore_ascii_case("Hiragino Sans"))
        && let Some(alias) = native_html_faces::register(face, None)
    {
        return Some(alias);
    }
    Some(family.clone())
}
