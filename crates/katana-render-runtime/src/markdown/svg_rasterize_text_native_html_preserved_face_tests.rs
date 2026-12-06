use super::{native_html_faces, paint_family};
use crate::markdown::svg_rasterize::font;
use std::sync::Arc;

#[test]
fn hiragino_paint_family_preserves_the_selected_physical_face() -> Result<(), String> {
    let _scope = native_html_faces::Scope::enter();
    let database = font::html_font_db_for_text("Arial", "日本");
    let face = database
        .faces()
        .find(|face| face.post_script_name == "HiraginoSans-W3")
        .ok_or("Hiragino W3 not found")?;
    let alias = paint_family(face).ok_or("face family not found")?;
    assert_ne!(alias, "Hiragino Sans");
    let markup = format!("<text font-family=\"&quot;{alias}&quot;\">日本</text>");
    assert!(native_html_faces::is_used_alias(&markup, &alias));
    let target = native_html_faces::apply(&markup, &Arc::new(resvg::usvg::fontdb::Database::new()));
    let actual = target
        .faces()
        .find(|face| face.families.iter().any(|(name, _)| name == &alias))
        .ok_or("registered face missing")?;
    assert_eq!(actual.post_script_name, face.post_script_name);
    assert_eq!(actual.index, face.index);
    assert_eq!(source_path(actual), source_path(face));
    Ok(())
}

fn source_path(face: &resvg::usvg::fontdb::FaceInfo) -> Option<&std::path::Path> {
    match &face.source {
        resvg::usvg::fontdb::Source::File(path)
        | resvg::usvg::fontdb::Source::SharedFile(path, _) => Some(path),
        resvg::usvg::fontdb::Source::Binary(_) => None,
    }
}
