use super::{LinuxLcdText, TextRasterizer};
use crate::markdown::svg_rasterize::font_file_fixture::FONT_BYTES;
use resvg::usvg::{self, fontdb};
use std::sync::Arc;
use tiny_skia::{Color, Pixmap, Transform};

#[test]
fn html_lcd_text_requires_opaque_pixels() -> Result<(), String> {
    let mut database = fontdb::Database::new();
    database.load_font_data(FONT_BYTES.to_vec());
    let options = usvg::Options {
        fontdb: Arc::new(database),
        ..Default::default()
    };
    let svg = r#"<svg xmlns="http://www.w3.org/2000/svg" width="64" height="32"><text font-family="Noto Sans" x="5" y="20" font-size="16">AV</text></svg>"#;
    let tree = usvg::Tree::from_str(svg, &options).map_err(|error| error.to_string())?;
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
