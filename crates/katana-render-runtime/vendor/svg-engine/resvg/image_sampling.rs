use crate::svg_engine::usvg::ImageRendering;
use skia_safe::{AlphaType, ColorType, Image, ImageInfo, M44, Matrix, SamplingOptions};

const MINIFICATION_THRESHOLD: f32 = 0.5;

pub(super) fn render_raster(
    raster: &tiny_skia::Pixmap,
    transform: tiny_skia::Transform,
    rendering_mode: ImageRendering,
    is_bitmap_glyph: bool,
    pixmap: &mut tiny_skia::PixmapMut,
) -> Option<()> {
    if !is_bitmap_glyph && render_with_skia_sampling(raster, transform, rendering_mode, pixmap) {
        return Some(());
    }
    let rect = tiny_skia::Size::from_wh(raster.width() as f32, raster.height() as f32)?
        .to_rect(0.0, 0.0)?;
    let pattern = tiny_skia::Pattern::new(
        raster.as_ref(),
        tiny_skia::SpreadMode::Pad,
        filter_quality(rendering_mode),
        1.0,
        tiny_skia::Transform::default(),
    );
    let mut paint = tiny_skia::Paint::default();
    paint.shader = pattern;
    pixmap.fill_rect(rect, &paint, transform, None);
    Some(())
}

fn filter_quality(rendering_mode: ImageRendering) -> tiny_skia::FilterQuality {
    match rendering_mode {
        ImageRendering::OptimizeQuality | ImageRendering::HighQuality => {
            tiny_skia::FilterQuality::Bicubic
        }
        ImageRendering::OptimizeSpeed | ImageRendering::CrispEdges | ImageRendering::Pixelated => {
            tiny_skia::FilterQuality::Nearest
        }
        ImageRendering::Smooth => tiny_skia::FilterQuality::Bilinear,
    }
}

fn render_with_skia_sampling(
    raster: &tiny_skia::Pixmap,
    transform: tiny_skia::Transform,
    rendering_mode: ImageRendering,
    destination: &mut tiny_skia::PixmapMut,
) -> bool {
    if !uses_skia_minification(transform, rendering_mode) {
        return false;
    }
    render_scaled_image(
        transform,
        destination,
        scaled_raster(raster, transform),
    )
}

fn render_scaled_image(
    transform: tiny_skia::Transform,
    destination: &mut tiny_skia::PixmapMut,
    scaled: Option<(Image, f32, f32)>,
) -> bool {
    let Some((image, scale_x, scale_y)) = scaled else {
        return false;
    };
    paint_scaled_image(&image, transform, scale_x, scale_y, destination).is_some()
}

fn uses_skia_minification(transform: tiny_skia::Transform, rendering_mode: ImageRendering) -> bool {
    if !matches!(
        rendering_mode,
        ImageRendering::OptimizeQuality | ImageRendering::HighQuality
    ) {
        return false;
    }
    let (scale_x, scale_y) = transform.get_scale();
    scale_x < MINIFICATION_THRESHOLD || scale_y < MINIFICATION_THRESHOLD
}

fn scaled_raster(
    raster: &tiny_skia::Pixmap,
    transform: tiny_skia::Transform,
) -> Option<(Image, f32, f32)> {
    let info = premultiplied_info(raster.width(), raster.height());
    let original = skia_safe::images::raster_from_data(
        &info,
        skia_safe::Data::new_copy(raster.data()),
        info.min_row_bytes(),
    )?;
    let (sx, sy) = transform.get_scale();
    let target_width = ((raster.width() as f32 * sx).round() as u32).max(1);
    let target_height = ((raster.height() as f32 * sy).round() as u32).max(1);
    let (width, height) = cache_size(raster.width(), raster.height(), target_width, target_height);
    if width == raster.width() && height == raster.height() {
        return Some((original, 1.0, 1.0));
    }
    let image = resample_image(&original, width, height)?;
    Some((
        image,
        raster.width() as f32 / width as f32,
        raster.height() as f32 / height as f32,
    ))
}

fn resample_image(original: &Image, width: u32, height: u32) -> Option<Image> {
    let target_info = premultiplied_info(width, height);
    let mut pixels = vec![0; target_info.compute_byte_size(target_info.min_row_bytes())];
    let scale_succeeded = {
        let mut target =
            skia_safe::Pixmap::new(&target_info, &mut pixels, target_info.min_row_bytes())?;
        let sampling = SamplingOptions::new(
            skia_safe::FilterMode::Linear,
            skia_safe::MipmapMode::Nearest,
        );
        original.peek_pixels()?.scale_pixels(&mut target, sampling)
    };
    finish_resample(target_info, pixels, scale_succeeded)
}

fn finish_resample(
    target_info: ImageInfo,
    pixels: Vec<u8>,
    scale_succeeded: bool,
) -> Option<Image> {
    if !scale_succeeded {
        return None;
    }
    skia_safe::images::raster_from_data(
        &target_info,
        skia_safe::Data::new_copy(&pixels),
        target_info.min_row_bytes(),
    )
}

fn cache_size(
    mut width: u32,
    mut height: u32,
    target_width: u32,
    target_height: u32,
) -> (u32, u32) {
    loop {
        let next_width = width.div_ceil(2);
        let next_height = height.div_ceil(2);
        if next_width < target_width
            || next_height < target_height
            || (next_width == width && next_height == height)
        {
            break;
        }
        (width, height) = (next_width, next_height);
    }
    (width, height)
}

fn paint_scaled_image(
    image: &Image,
    transform: tiny_skia::Transform,
    scale_x: f32,
    scale_y: f32,
    destination: &mut tiny_skia::PixmapMut,
) -> Option<()> {
    let info = premultiplied_info(destination.width(), destination.height());
    let mut surface = skia_safe::surfaces::wrap_pixels(
        &info,
        destination.data_mut(),
        info.min_row_bytes(),
        None,
    )?;
    let matrix = Matrix::new_all(
        transform.sx * scale_x,
        transform.kx * scale_y,
        transform.tx,
        transform.ky * scale_x,
        transform.sy * scale_y,
        transform.ty,
        0.0,
        0.0,
        1.0,
    );
    let sampling = SamplingOptions::new(skia_safe::FilterMode::Linear, skia_safe::MipmapMode::None);
    let canvas = surface.canvas();
    canvas.set_matrix(&M44::from(&matrix));
    canvas.draw_image_with_sampling_options(image, (0.0, 0.0), sampling, None);
    Some(())
}

fn premultiplied_info(width: u32, height: u32) -> ImageInfo {
    ImageInfo::new(
        (width as i32, height as i32),
        ColorType::RGBA8888,
        AlphaType::Premul,
        None,
    )
}

#[cfg(test)]
mod tests {
    use super::{
        ImageRendering, cache_size, render_raster, render_with_skia_sampling, scaled_raster,
    };

    #[test]
    fn anisotropic_shrink_keeps_original_when_other_axis_cannot_shrink() -> Result<(), String> {
        let source = tiny_skia::Pixmap::new(100, 20).ok_or("source allocation failed")?;
        let transform = tiny_skia::Transform::from_scale(0.1, 1.0);
        let (image, scale_x, scale_y) =
            scaled_raster(&source, transform).ok_or("scaling failed")?;
        assert_eq!((image.width(), image.height()), (100, 20));
        assert_eq!((scale_x, scale_y), (1.0, 1.0));
        Ok(())
    }

    #[test]
    fn bitmap_glyph_uses_bicubic_while_authored_image_uses_skia() -> Result<(), String> {
        let source = sampling_test_source()?;
        let glyph = sampling_test_render(&source, true)?;
        let image = sampling_test_render(&source, false)?;
        let mut skia = tiny_skia::Pixmap::new(4, 4).ok_or("skia allocation failed")?;
        assert!(render_with_skia_sampling(
            &source,
            tiny_skia::Transform::from_scale(0.25, 0.25),
            ImageRendering::OptimizeQuality,
            &mut skia.as_mut()
        ));
        assert_eq!(image.data(), skia.data());
        assert_ne!(glyph.data(), skia.data());
        Ok(())
    }

    fn sampling_test_source() -> Result<tiny_skia::Pixmap, String> {
        let mut source = tiny_skia::Pixmap::new(16, 16).ok_or("source allocation failed")?;
        for (index, pixel) in source
            .data_mut()
            .as_chunks_mut::<4>()
            .0
            .iter_mut()
            .enumerate()
        {
            *pixel = if index % 3 == 0 {
                [255; 4]
            } else {
                [0, 0, 0, 255]
            };
        }
        Ok(source)
    }

    fn sampling_test_render(
        source: &tiny_skia::Pixmap,
        glyph: bool,
    ) -> Result<tiny_skia::Pixmap, String> {
        let mut image = tiny_skia::Pixmap::new(4, 4).ok_or("image allocation failed")?;
        render_raster(
            source,
            tiny_skia::Transform::from_scale(0.25, 0.25),
            ImageRendering::OptimizeQuality,
            glyph,
            &mut image.as_mut(),
        )
        .ok_or("image render failed")?;
        Ok(image)
    }

    #[test]
    fn cache_level_remains_at_least_as_large_as_both_target_axes() {
        assert_eq!(cache_size(101, 51, 20, 10), (26, 13));
        assert_eq!(cache_size(101, 51, 20, 30), (101, 51));
        assert_eq!(cache_size(101, 51, 1, 1), (1, 1));
    }

    #[test]
    fn explicit_nearest_modes_are_not_replaced() -> Result<(), String> {
        let source = tiny_skia::Pixmap::new(100, 20).ok_or("source allocation failed")?;
        let mut target = tiny_skia::Pixmap::new(100, 20).ok_or("target allocation failed")?;
        let transform = tiny_skia::Transform::from_scale(0.1, 0.25);
        assert!(!render_with_skia_sampling(
            &source,
            transform,
            ImageRendering::CrispEdges,
            &mut target.as_mut(),
        ));
        Ok(())
    }

    #[test]
    fn general_transform_and_transparent_alpha_are_supported() -> Result<(), String> {
        let mut source = tiny_skia::Pixmap::new(16, 16).ok_or("source allocation failed")?;
        let pixels = source.data_mut().as_chunks_mut::<4>().0;
        for pixel in pixels.iter_mut().take(8 * 16) {
            pixel.copy_from_slice(&[0, 0, 0, 0]);
        }
        for pixel in pixels.iter_mut().skip(8 * 16) {
            pixel.copy_from_slice(&[0, 0, 255, 255]);
        }
        let mut target = tiny_skia::Pixmap::new(32, 32).ok_or("target allocation failed")?;
        let transform = tiny_skia::Transform::from_row(0.2, 0.1, -0.1, 0.2, 0.2, 2.0);
        assert!(render_with_skia_sampling(
            &source,
            transform,
            ImageRendering::OptimizeQuality,
            &mut target.as_mut(),
        ));
        let pixels = target.data().as_chunks::<4>().0;
        assert!(pixels.iter().any(|pixel| pixel[3] == 0));
        assert!(pixels.iter().any(|pixel| pixel[3] > 0));
        assert!(
            pixels
                .iter()
                .all(|pixel| pixel[0] == 0 && pixel[2] == pixel[3])
        );
        Ok(())
    }
}

#[cfg(test)]
crate::svg_engine::owned_svg_model_tests!("../../../src/svg_engine_image_sampling_failure_tests.rs");
