use super::super::geometry::{Bounds, bounded_shadow_crop};
use super::{
    BACKGROUND_GRAY, CROP_TARGET_SIZE, OUTSIDE_SAMPLE, Pixmap, SHADOW_RED, SOURCE_BLUE, SRGB_SVG,
    Transform, pixel, render_shadow_fixture,
};

#[test]
fn shadow_crop_keeps_edge_halo_with_a_negative_origin() -> Result<(), String> {
    let mut target = Pixmap::new(CROP_TARGET_SIZE, CROP_TARGET_SIZE)
        .ok_or_else(|| "test target allocation".to_owned())?;
    let crop = bounded_shadow_crop(
        Bounds {
            left: -2.0,
            top: 0.0,
            right: 6.0,
            bottom: 4.0,
        },
        &target.as_mut(),
    )
    .ok_or_else(|| "edge shadow crop rejected".to_owned())?;
    assert_eq!(
        (crop.left, crop.top, crop.right, crop.bottom),
        (-2, 0, 6, 4)
    );
    Ok(())
}

#[test]
fn edge_source_renders_the_visible_shadow_instead_of_falling_back() -> Result<(), String> {
    let (target, calls) = render_shadow_fixture(SRGB_SVG, Transform::from_translate(-22.0, 0.0))?;
    assert_eq!(calls, 1);
    assert_eq!(pixel(&target, 2, 25)?, SOURCE_BLUE);
    assert_eq!(pixel(&target, 10, 25)?, SHADOW_RED);
    assert_eq!(
        pixel(&target, OUTSIDE_SAMPLE, OUTSIDE_SAMPLE)?,
        BACKGROUND_GRAY
    );
    Ok(())
}
