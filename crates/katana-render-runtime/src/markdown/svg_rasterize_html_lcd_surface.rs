use resvg::usvg;
use skia_safe::{AlphaType, ColorType, ImageInfo, PixelGeometry, SurfaceProps, SurfacePropsFlags};
use tiny_skia::{PixmapMut, Transform};

const GLYPH_EDGE_PADDING: f32 = 2.0;
const RGBA_CHANNELS: usize = 4;

pub(super) struct OpaqueBounds {
    x: usize,
    y: usize,
    width: usize,
    height: usize,
}

pub(super) fn paint_opaque_text(
    pixmap: &mut PixmapMut<'_>,
    bounds: OpaqueBounds,
    paint: impl FnOnce(&skia_safe::Canvas),
) -> Result<(), String> {
    let dimensions = (bounds.width as i32, bounds.height as i32);
    let input = ImageInfo::new(dimensions, ColorType::RGBA8888, AlphaType::Opaque, None);
    /* WHY: SkiaのCPU描画はネイティブN32以外のバッファでは文字のLCDマスクを使わない。 */
    let native = ImageInfo::new_n32(dimensions, AlphaType::Opaque, None);
    let props = SurfaceProps::new(SurfacePropsFlags::empty(), PixelGeometry::RGBH);
    let mut surface =
        skia_safe::surfaces::raster(&native, None, Some(&props)).ok_or("LCD surface allocation")?;
    let pitch = pixmap.width() as usize * RGBA_CHANNELS;
    let offset = bounds.y * pitch + bounds.x * RGBA_CHANNELS;
    let pixels = pixmap.data_mut().get_mut(offset..).ok_or("LCD pixels")?;
    surface
        .canvas()
        .write_pixels(&input, pixels, pitch, (0, 0))
        .then_some(())
        .ok_or("LCD background copy failed")?;
    surface
        .canvas()
        .translate((-(bounds.x as f32), -(bounds.y as f32)));
    paint(surface.canvas());
    surface
        .read_pixels(&input, pixels, pitch, (0, 0))
        .then_some(())
        .ok_or("LCD text copy failed")
        .map_err(String::from)
}

pub(super) fn opaque_bounds(
    text: &usvg::Text,
    map: Transform,
    pixmap: &PixmapMut<'_>,
) -> Option<OpaqueBounds> {
    let bounds = text_bounds(text, map, pixmap)?;
    let pitch = pixmap.width() as usize;
    let pixels = pixmap.as_ref().pixels();
    (bounds.y..bounds.y + bounds.height)
        .all(|y| {
            let start = y * pitch + bounds.x;
            pixels
                .get(start..start + bounds.width)
                .is_some_and(|row| row.iter().all(|pixel| pixel.alpha() == u8::MAX))
        })
        .then_some(bounds)
}

fn text_bounds(text: &usvg::Text, map: Transform, pixmap: &PixmapMut<'_>) -> Option<OpaqueBounds> {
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
    if x0 >= x1 || y0 >= y1 {
        return None;
    }
    Some(OpaqueBounds {
        x: x0,
        y: y0,
        width: x1 - x0,
        height: y1 - y0,
    })
}
