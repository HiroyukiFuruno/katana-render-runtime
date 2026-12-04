use resvg::usvg;
use skia_safe::{AlphaType, ColorType, ImageInfo, PixelGeometry, SurfaceProps, SurfacePropsFlags};
use tiny_skia::{PixmapMut, Transform};

const GLYPH_EDGE_PADDING: f32 = 2.0;

pub(super) fn lcd_surface<'a>(
    pixmap: &'a mut PixmapMut<'_>,
) -> Result<skia_safe::Borrows<'a, skia_safe::Surface>, String> {
    let info = ImageInfo::new(
        (pixmap.width() as i32, pixmap.height() as i32),
        ColorType::RGBA8888,
        AlphaType::Premul,
        None,
    );
    let props = SurfaceProps::new(SurfacePropsFlags::empty(), PixelGeometry::RGBH);
    skia_safe::surfaces::wrap_pixels(&info, pixmap.data_mut(), info.min_row_bytes(), Some(&props))
        .ok_or_else(|| "LCD text surface creation failed".to_owned())
}

pub(super) fn opaque_bounds(text: &usvg::Text, map: Transform, pixmap: &PixmapMut<'_>) -> bool {
    let bounds = text.bounding_box();
    let x0 = (bounds.x() * map.sx + map.tx - GLYPH_EDGE_PADDING)
        .floor()
        .max(0.0) as usize;
    let y0 = (bounds.y() * map.sy + map.ty - GLYPH_EDGE_PADDING)
        .floor()
        .max(0.0) as usize;
    let width = pixmap.width() as usize;
    let x1 = (bounds.right() * map.sx + map.tx + GLYPH_EDGE_PADDING)
        .ceil()
        .min(width as f32) as usize;
    let y1 = (bounds.bottom() * map.sy + map.ty + GLYPH_EDGE_PADDING)
        .ceil()
        .min(pixmap.height() as f32) as usize;
    let pixels = pixmap.as_ref().pixels();
    x0 < x1
        && y0 < y1
        && (y0..y1).all(|y| {
            pixels
                .get(y * width + x0..y * width + x1)
                .is_some_and(|row| row.iter().all(|pixel| pixel.alpha() == u8::MAX))
        })
}
