#[test]
fn empty_layout_does_not_admit_middle_baseline_correction() {
    assert!(super::supported_layout_first_glyph(&[], 14.0).is_none());
}
