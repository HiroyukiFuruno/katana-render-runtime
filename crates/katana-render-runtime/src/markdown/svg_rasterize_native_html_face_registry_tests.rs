use std::{path::PathBuf, sync::Arc};

use objc2_core_foundation::CFString;
use objc2_core_text::CTFont;
use resvg::usvg::{FontVariation, GlyphId};

use super::{
    MAX_FACES, OutlineInstance, Scope, apply, canonical_system_face, glyph_outline,
    portable_font_family, register, source_path,
};

const OUTLINE_TEST_POINT_SIZE: f64 = 12.0;
const EXPECTED_OUTLINE_CAPACITY: u16 = 32;
const OUTLINE_KEY_WEIGHT_START: u16 = 400;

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
    let _scope = Scope::enter();
    for index in 0..MAX_FACES {
        let mut distinct = face.clone();
        distinct.post_script_name = format!("coverage-{index}");
        assert!(register(&distinct, None).is_some());
    }
    assert!(register(&face, None).is_none());
    Ok(())
}

#[test]
fn register_requires_an_active_scope() -> Result<(), String> {
    assert!(register(&system_face()?, None).is_none());
    Ok(())
}

#[test]
fn binary_font_sources_cannot_be_registered_as_system_faces() -> Result<(), String> {
    let mut face = system_face()?;
    face.source = resvg::usvg::fontdb::Source::Binary(Arc::new(Vec::<u8>::new()));

    assert!(canonical_system_face(&face).is_none());
    assert!(source_path(&face).is_none());
    let _scope = Scope::enter();
    assert!(register(&face, None).is_none());
    Ok(())
}

#[test]
fn register_rejects_an_unavailable_system_path() -> Result<(), String> {
    let mut face = system_face()?;
    face.source = resvg::usvg::fontdb::Source::File(PathBuf::from(
        "/System/Library/Fonts/__krr_missing_native_face.ttf",
    ));
    let _scope = Scope::enter();
    assert!(register(&face, None).is_none());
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
    let database = crate::markdown::svg_rasterize::font::html_font_db_for_text("Helvetica", "A");
    let face = system_face()?;
    let scope = Scope::enter();
    let alias = register(&face, None).ok_or("system face was not registered")?;
    let (aliased_database, aliased_id) = aliased_face(&database, &alias)?;
    assert_no_saved_outline(&aliased_database, aliased_id);
    let (instance, glyph) = real_outline_instance(&face)?;
    assert_eq!(register(&face, Some(instance)), Some(alias));
    let outline = glyph_outline(&aliased_database, aliased_id, glyph, &[])
        .ok_or("registered native glyph outline missing")?;
    assert!(!outline.is_empty());
    drop(scope);
    assert_eq!(
        glyph_outline(&aliased_database, aliased_id, glyph, &[]),
        None
    );
    Ok(())
}

#[test]
fn glyph_outline_rejects_missing_and_nonalias_faces() -> Result<(), String> {
    let database = crate::markdown::svg_rasterize::font::html_font_db_for_text("Helvetica", "A");
    assert_eq!(
        glyph_outline(&database, resvg::usvg::fontdb::ID::dummy(), GlyphId(0), &[]),
        None
    );
    let id = database
        .faces()
        .next()
        .ok_or("font database has no ordinary face")?
        .id;
    assert_eq!(glyph_outline(&database, id, GlyphId(0), &[]), None);
    Ok(())
}

#[test]
fn glyph_outline_rejects_an_alias_with_a_different_source() -> Result<(), String> {
    let database = crate::markdown::svg_rasterize::font::html_font_db_for_text("Helvetica", "A");
    let face = system_face()?;
    let _scope = Scope::enter();
    let alias = register(&face, None).ok_or("system face was not registered")?;
    let (aliased_database, aliased_id) = aliased_face(&database, &alias)?;
    let mut mismatched = aliased_database
        .face(aliased_id)
        .cloned()
        .ok_or("aliased face disappeared")?;
    mismatched.post_script_name.push_str("-mismatch");
    let mut database = resvg::usvg::fontdb::Database::new();
    let id = database.push_face_info(mismatched);
    assert_eq!(glyph_outline(&database, id, GlyphId(0), &[]), None);
    Ok(())
}

#[test]
fn glyph_outline_rejects_an_unrepresentable_glyph_id() -> Result<(), String> {
    let database = crate::markdown::svg_rasterize::font::html_font_db_for_text("Helvetica", "A");
    let face = system_face()?;
    let _scope = Scope::enter();
    let alias = register(&face, None).ok_or("system face was not registered")?;
    let (aliased_database, aliased_id) = aliased_face(&database, &alias)?;
    assert_eq!(
        glyph_outline(
            &aliased_database,
            aliased_id,
            GlyphId(u32::from(u16::MAX) + 1),
            &[],
        ),
        None
    );
    Ok(())
}

#[test]
fn native_registry_rejects_new_outline_keys_at_capacity() -> Result<(), String> {
    let face = system_face()?;
    let (instance, _) = real_outline_instance(&face)?;
    let _scope = Scope::enter();
    let alias = register(&face, None).ok_or("system face was not registered")?;
    for key in 0..EXPECTED_OUTLINE_CAPACITY {
        assert_eq!(
            register(&face, Some(outline_with_key(&instance, key))),
            Some(alias.clone())
        );
    }
    assert!(
        register(
            &face,
            Some(outline_with_key(&instance, EXPECTED_OUTLINE_CAPACITY))
        )
        .is_none()
    );
    assert_eq!(
        register(&face, Some(outline_with_key(&instance, 0))),
        Some(alias)
    );
    Ok(())
}

fn outline_with_key(instance: &OutlineInstance, key: u16) -> OutlineInstance {
    /* WHY: 描画結果ではなく、独立したvariation keyの容量と再利用を検証する。 */
    OutlineInstance {
        font: instance.font.clone(),
        variations: vec![FontVariation::new(
            *b"wght",
            f32::from(OUTLINE_KEY_WEIGHT_START + key),
        )],
        units_per_em: instance.units_per_em,
    }
}

fn aliased_face(
    database: &Arc<resvg::usvg::fontdb::Database>,
    alias: &str,
) -> Result<(Arc<resvg::usvg::fontdb::Database>, resvg::usvg::fontdb::ID), String> {
    let aliased_database = apply(
        &format!("<text font-family=\"&quot;{alias}&quot;\">A</text>"),
        database,
    );
    let aliased_id = aliased_database
        .faces()
        .find(|candidate| candidate.families.iter().any(|(family, _)| family == alias))
        .map(|candidate| candidate.id)
        .ok_or("registered alias was not added to the database")?;
    Ok((aliased_database, aliased_id))
}

fn real_outline_instance(
    face: &resvg::usvg::fontdb::FaceInfo,
) -> Result<(OutlineInstance, GlyphId), String> {
    let name = CFString::from_str(&face.post_script_name);
    /* WHY: CoreText の null transform は文書化された identity 指定。 */
    let font = unsafe { CTFont::with_name(&name, OUTLINE_TEST_POINT_SIZE, std::ptr::null()) };
    /* WHY: 有効な font と glyph 名から実書体の識別子・単位を取得する。 */
    let (postscript, glyph, units) = unsafe {
        (
            font.post_script_name(),
            font.glyph_with_name(&CFString::from_str("A")),
            font.units_per_em(),
        )
    };
    assert_eq!(postscript.to_string(), face.post_script_name);
    assert_ne!(glyph, 0);
    let units_per_em = u16::try_from(units).map_err(|error| error.to_string())?;
    Ok((
        OutlineInstance {
            font,
            variations: Vec::new(),
            units_per_em,
        },
        GlyphId(u32::from(glyph)),
    ))
}

fn assert_no_saved_outline(database: &resvg::usvg::fontdb::Database, id: resvg::usvg::fontdb::ID) {
    assert_eq!(glyph_outline(database, id, GlyphId(0), &[]), None);
}
