use std::{path::PathBuf, sync::Arc};

use resvg::usvg::GlyphId;

use super::{
    MAX_FACES, RegisteredFace, Scope, apply, canonical_system_face, glyph_outline,
    portable_font_family, register, registered_face, source_path,
};

fn system_face() -> Result<resvg::usvg::fontdb::FaceInfo, String> {
    let mut database = resvg::usvg::fontdb::Database::new();
    let face_id = *database
        .load_font_source(resvg::usvg::fontdb::Source::File(PathBuf::from(
            "/System/Library/Fonts/Times.ttc",
        )))
        .first()
        .ok_or("Times has no face".to_owned())?;
    let face = database
        .face(face_id)
        .cloned()
        .ok_or("Times face was not loaded".to_owned())?;
    canonical_system_face(&face)
        .ok_or("Times face is not a canonical macOS system face".to_owned())?;
    Ok(face)
}

#[test]
fn registered_faces_stop_at_the_native_alias_limit() -> Result<(), String> {
    let face = system_face()?;
    let mut faces = Vec::<RegisteredFace>::new();
    for index in 0..MAX_FACES {
        let mut distinct = face.clone();
        distinct.post_script_name = format!("coverage-{index}");
        assert!(registered_face(&mut faces, &distinct).is_some());
    }
    assert!(registered_face(&mut faces, &face).is_none());
    Ok(())
}

#[test]
fn binary_font_sources_cannot_be_registered_as_system_faces() -> Result<(), String> {
    let mut face = system_face()?;
    face.source = resvg::usvg::fontdb::Source::Binary(Arc::new(Vec::<u8>::new()));

    assert!(canonical_system_face(&face).is_none());
    assert!(source_path(&face).is_none());
    Ok(())
}

#[test]
fn portable_font_family_rejects_an_unknown_alias_with_an_active_registry() -> Result<(), String> {
    let face = system_face()?;
    let scope = Scope::enter();
    let alias = register(&face, None).ok_or("system face was not registered")?;
    let unknown = format!("{alias}-missing");
    let expected = format!("unregistered native SVG font alias: {unknown}");
    assert_eq!(
        portable_font_family(&format!("\"{unknown}\""))
            .err()
            .as_deref(),
        Some(expected.as_str())
    );
    drop(scope);
    Ok(())
}

#[test]
fn glyph_outline_ignores_an_alias_after_its_native_scope_ends() -> Result<(), String> {
    let database = Arc::new(crate::markdown::svg_rasterize::font::html_font_db_for_text(
        "Helvetica",
        "A",
    ));
    let face = system_face()?;
    let scope = Scope::enter();
    let alias = register(&face, None).ok_or("system face was not registered")?;
    let aliased_database = apply(
        &format!("<text font-family=\"&quot;{alias}&quot;\">A</text>"),
        &database,
    );
    let aliased_id = aliased_database
        .faces()
        .find(|candidate| {
            candidate
                .families
                .iter()
                .any(|(family, _)| family == &alias)
        })
        .map(|candidate| candidate.id)
        .ok_or("registered alias was not added to the database")?;
    assert_no_saved_outline(&aliased_database, aliased_id);
    drop(scope);
    assert_no_saved_outline(&aliased_database, aliased_id);
    Ok(())
}

fn assert_no_saved_outline(database: &resvg::usvg::fontdb::Database, id: resvg::usvg::fontdb::ID) {
    assert_eq!(glyph_outline(database, id, GlyphId(0), &[]), None);
}
