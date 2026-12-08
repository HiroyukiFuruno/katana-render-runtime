use super::*;

#[test]
fn manifest_rejects_missing_duplicate_and_modified_cases() -> Result<(), String> {
    let root = root();
    let mut value = manifest(&root)?;
    value.cases.pop();
    assert!(validate_manifest(&root, &value).is_err());
    let mut value = manifest(&root)?;
    let duplicate = value.cases[1].source.clone();
    value.cases[0].source = duplicate;
    assert!(validate_manifest(&root, &value).is_err());
    let mut value = manifest(&root)?;
    value.cases[0].browser_sha256 = "0".repeat(64);
    assert!(validate_manifest(&root, &value).is_err());
    let mut value = manifest(&root)?;
    value.device_scale_factor = 2;
    assert!(validate_manifest(&root, &value).is_err());
    Ok(())
}

#[test]
fn transparent_and_semitransparent_channels_are_premultiplied() -> Result<(), String> {
    let mut pixel = [255, 100, 200, 0];
    premultiply_pixel(&mut pixel)?;
    assert_eq!(pixel, [0, 0, 0, 0]);
    let mut pixel = [255, 100, 200, 128];
    premultiply_pixel(&mut pixel)?;
    assert_eq!(pixel, [128, 50, 100, 128]);
    Ok(())
}

#[test]
fn metric_uses_one_step_tolerance_and_rejects_regressions() -> Result<(), String> {
    assert_eq!(error_sum(&[0, 2, 255, 4], &[0, 1, 253, 4], 0)?, 3);
    assert_eq!(error_sum(&[0, 2, 255, 4], &[0, 1, 253, 4], 1)?, 1);
    assert!(error_sum(&[0], &[0, 1], 0).is_err());
    assert!(error_sum(&[], &[], 0).is_err());
    assert!(passes(255, 100, 4, 4));
    assert!(!passes(256, 100, 4, 4));
    assert!(!passes(255, 100, 5, 4));
    assert!(!passes(0, 0, 0, 0));
    Ok(())
}
