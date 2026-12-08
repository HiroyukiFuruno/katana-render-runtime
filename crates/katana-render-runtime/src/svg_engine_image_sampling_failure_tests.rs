use super::{finish_resample, premultiplied_info, render_scaled_image};

#[test]
fn scaled_sampling_declines_when_provider_returns_none() -> Result<(), String> {
    let mut destination = tiny_skia::Pixmap::new(4, 4).ok_or("small destination allocation")?;
    assert!(!render_scaled_image(
        tiny_skia::Transform::from_scale(0.25, 0.25),
        &mut destination.as_mut(),
        None,
    ));
    Ok(())
}

#[test]
fn resampling_declines_when_scale_provider_returns_false() {
    let target_info = premultiplied_info(1, 1);
    let pixels = vec![0; target_info.compute_byte_size(target_info.min_row_bytes())];
    assert!(finish_resample(target_info, pixels, false).is_none());
}
