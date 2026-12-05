use super::{LinuxLcdText, TextRasterizer};
use crate::markdown::svg_rasterize::font_file_fixture::FONT_BYTES;
use resvg::usvg::{self, fontdb};
use std::sync::Arc;
use tiny_skia::{Color, Pixmap, Transform};

#[test]
fn html_lcd_text_requires_opaque_pixels() -> Result<(), String> {
    let tree = text_tree("")?;
    let Some(usvg::Node::Text(text)) = tree.root().children().first() else {
        return Err("missing test text".into());
    };
    let render = LinuxLcdText::new(tree.fontdb());
    let mut canvas = Pixmap::new(64, 32).ok_or("missing test canvas")?;
    assert!(!render.render(text, Transform::identity(), &mut canvas.as_mut())?);
    canvas.fill(Color::WHITE);
    assert_supported_text(&render, text, &mut canvas);
    assert!(render.render(text, Transform::identity(), &mut canvas.as_mut())?);
    assert!(canvas.pixels().iter().any(|pixel| pixel.red() < 200));
    assert!(canvas.pixels().iter().all(|pixel| pixel.alpha() == 255));
    #[cfg(target_os = "linux")]
    assert!(
        canvas
            .pixels()
            .iter()
            .any(|pixel| pixel.red() != pixel.blue())
    );
    Ok(())
}

#[test]
fn html_lcd_text_preserves_nonuniform_glyph_scaling() -> Result<(), String> {
    let tree = text_tree(r#"textLength="48" lengthAdjust="spacingAndGlyphs""#)?;
    let Some(usvg::Node::Text(text)) = tree.root().children().first() else {
        return Err("missing test text".into());
    };
    assert!(
        text.layouted()
            .iter()
            .flat_map(|span| &span.positioned_glyphs)
            .map(|glyph| glyph.transform())
            .any(|transform| transform.sx != transform.sy)
    );

    let mut canvas = Pixmap::new(64, 32).ok_or("missing test canvas")?;
    canvas.fill(Color::WHITE);
    let renderer = LinuxLcdText::new(tree.fontdb());
    assert!(renderer.render(text, Transform::identity(), &mut canvas.as_mut())?);
    assert!(canvas.pixels().iter().any(|pixel| pixel.red() < 200));
    Ok(())
}

#[test]
fn html_lcd_text_rejects_unrepresentable_glyph_scaling() {
    for transform in [
        Transform::from_scale(f32::MAX, f32::MIN_POSITIVE),
        Transform::from_scale(f32::MIN_POSITIVE, f32::MAX),
    ] {
        assert!(super::glyph_horizontal_scale(transform).is_none());
    }
}

#[test]
fn html_lcd_text_leaves_unsupported_or_offscreen_text_to_resvg() -> Result<(), String> {
    let mut canvas = Pixmap::new(64, 32).ok_or("missing test canvas")?;
    canvas.fill(Color::WHITE);
    for (attributes, transform) in [
        ("", Transform::from_translate(64.0, 0.0)),
        ("", Transform::from_scale(1.0, 2.0)),
        (r#"rotate="10""#, Transform::identity()),
        (r#"fill="url(#shade)""#, Transform::identity()),
        (r#"fill-opacity="0.5""#, Transform::identity()),
        (r#"stroke="black""#, Transform::identity()),
    ] {
        let tree = text_tree(attributes)?;
        let Some(usvg::Node::Text(text)) = tree.root().children().first() else {
            return Err("missing test text".into());
        };
        let render = LinuxLcdText::new(tree.fontdb());
        assert!(!render.render(text, transform, &mut canvas.as_mut())?);
    }
    assert!(canvas.pixels().iter().all(|pixel| pixel.red() == 255));
    Ok(())
}

#[test]
fn html_lcd_text_loads_the_selected_font_file() -> Result<(), String> {
    let font_file =
        tempfile::NamedTempFile::with_suffix(".ttf").map_err(|error| error.to_string())?;
    std::fs::write(font_file.path(), FONT_BYTES).map_err(|error| error.to_string())?;
    let mut database = fontdb::Database::new();
    database
        .load_font_file(font_file.path())
        .map_err(|error| error.to_string())?;
    let face = database.faces().next().ok_or("missing test font face")?;
    assert!(matches!(face.source, fontdb::Source::File(_)));
    assert!(LinuxLcdText::new(&database).face(face.id).is_some());
    Ok(())
}

fn text_tree(attributes: &str) -> Result<usvg::Tree, String> {
    let mut database = fontdb::Database::new();
    database.load_font_data(FONT_BYTES.to_vec());
    let options = usvg::Options {
        fontdb: Arc::new(database),
        ..Default::default()
    };
    let svg = format!(
        r##"<svg xmlns="http://www.w3.org/2000/svg" width="64" height="32">
        <defs><linearGradient id="shade"><stop stop-color="black"/><stop offset="1" stop-color="white"/></linearGradient></defs>
        <text font-family="Noto Sans" x="5" y="20" font-size="16" {attributes}>AV</text></svg>"##
    );
    usvg::Tree::from_str(&svg, &options).map_err(|error| error.to_string())
}

fn assert_supported_text(render: &LinuxLcdText<'_>, text: &usvg::Text, canvas: &mut Pixmap) {
    let map = text.flattened().transform();
    assert!(super::axis_aligned(map), "text transform {map:?}");
    assert!(super::surface::opaque_bounds(text, map, &canvas.as_mut()).is_some());
    for span in text.layouted() {
        assert!(super::span_paint(span).is_some(), "span paint {span:?}");
        for glyph in &span.positioned_glyphs {
            assert!(super::axis_aligned(glyph.transform()), "glyph {glyph:?}");
            assert!(render.face(glyph.font).is_some(), "face {:?}", glyph.font);
        }
    }
}
