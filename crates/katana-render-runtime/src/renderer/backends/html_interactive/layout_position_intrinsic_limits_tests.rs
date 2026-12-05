use super::*;

#[test]
fn content_box_min_height_limits_opposing_inset_stretch_and_clips_overflow() -> Result<(), String> {
    let mut session = start(CONTENT_BOX_MIN_HEIGHT_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeのcontent-box min-height矩形は(10, 10, 200, 122)である。 */
    assert_close(target.x, 10.0, "target x");
    assert_close(target.y, 10.0, "target y");
    assert_close(target.width, 200.0, "target width");
    assert_close(target.height, 122.0, "target height");
    assert_close(target.y + target.height, 132.0, "target bottom");
    assert_target_pixel(&session, target.x + 1.0, target.y + target.height - 2.0)?;
    assert_pixel_color(
        &session,
        target.x + 15.0,
        target.y + target.height + 5.0,
        BACKGROUND_WHITE,
    )
}

#[test]
fn border_box_max_height_limits_opposing_inset_stretch_and_clips_overflow() -> Result<(), String> {
    let mut session = start(BORDER_BOX_MAX_HEIGHT_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeのborder-box max-height矩形は(10, 10, 200, 60)である。 */
    assert_close(target.x, 10.0, "target x");
    assert_close(target.y, 10.0, "target y");
    assert_close(target.width, 200.0, "target width");
    assert_close(target.height, 60.0, "target height");
    assert_close(target.y + target.height, 70.0, "target bottom");
    assert_target_pixel(&session, target.x + 1.0, target.y + target.height - 2.0)?;
    assert_pixel_color(
        &session,
        target.x + 15.0,
        target.y + target.height + 5.0,
        BACKGROUND_WHITE,
    )
}

#[test]
fn max_height_none_reenables_percentage_inset_stretch() -> Result<(), String> {
    let mut session = start(MAX_HEIGHT_NONE_PERCENT_INSET_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeはmax-height:noneで前の%制約を解除し、(22, 10, 154, 100)へstretchする。 */
    assert_close(target.x, 22.0, "target x");
    assert_close(target.y, 10.0, "target y");
    assert_close(target.width, 154.0, "target width");
    assert_close(target.height, 100.0, "target height");
    assert_close(target.y + target.height, 110.0, "target bottom");
    assert_target_pixel(&session, target.x + 1.0, target.y + target.height - 2.0)
}

#[test]
fn auto_height_uses_resolved_padding_before_px_block_limits() -> Result<(), String> {
    let mut session = start(AUTO_HEIGHT_BLOCK_LIMIT_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeはcontent-box 80pxと5% paddingを外高100pxとして制約する。 */
    assert_close(target.x, 104.671_875, "target x");
    assert_close(target.y, 10.0, "target y");
    assert_close(target.width, 85.328_125, "target width");
    assert_close(target.height, 100.0, "target height");
    assert_close(target.y + target.height, 110.0, "target bottom");
    assert_target_pixel(&session, target.x + 1.0, target.y + target.height - 2.0)
}
