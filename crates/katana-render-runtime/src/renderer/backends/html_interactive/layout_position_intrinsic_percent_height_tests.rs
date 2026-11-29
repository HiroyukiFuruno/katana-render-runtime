use super::*;

const AUTO_PARENT_PERCENT_HEIGHT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; padding: 10px; border: 4px solid #000; }
#target { position: absolute; left: 0; right: 200px; top: 50%; height: 50%; background: #123456; }
#first { height: 30px; }
#tail { height: 70px; }
</style><div id=parent><div id=target></div><div id=first></div><div id=tail></div>"#;

const AUTO_PARENT_PERCENT_LIMIT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; padding: 10px; border: 4px solid #000; }
#target { position: absolute; left: 0; right: 200px; top: 0; height: 75%; min-height: 50%; max-height: 60%; background: #123456; }
#first { height: 30px; }
#tail { height: 70px; }
</style><div id=parent><div id=target></div><div id=first></div><div id=tail></div>"#;

const TRANSFORMED_FIXED_BORDER_PADDING_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#spacer { height: 100px; }
#parent { transform: translateX(0); width: 200px; padding: 10px 20px 6px 12px; border: 4px solid #000; border-right-width: 5px; border-bottom-width: 8px; }
#target { position: fixed; right: 0; top: 0; height: 20px; background: #123456; }
#first { height: 30px; }
#tail, #after { height: 70px; }
#after { height: 300px; }
</style><div id=spacer></div><div id=parent><div id=target>long word</div><div id=first></div><div id=tail></div></div><div id=after></div>"#;

const AUTO_PARENT_MINIMUM_HEIGHT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; padding: 10px; border: 4px solid #000; min-height: 140px; max-height: 80px; }
#target { position: absolute; left: 0; right: 200px; top: 50%; height: 50%; background: #123456; }
#first { height: 30px; }
#tail { height: 70px; }
</style><div id=parent><div id=target></div><div id=first></div><div id=tail></div>"#;

const NORMAL_FLOW_MINIMUM_HEIGHT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#target { width: 200px; padding: 10px; border: 4px solid #000; min-height: 140px; max-height: 80px; background: #123456; }
</style><div id=target></div>"#;

#[test]
fn auto_parent_resolves_absolute_percentage_height_against_final_padding_box() -> Result<(), String> {
    let mut session = start(AUTO_PARENT_PERCENT_HEIGHT_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeは親border box(0,0,228,128)のpadding box(4,4,220,120)から(4,64,20,60)を得る。 */
    assert_close(target.x, 4.0, "target x");
    assert_close(target.y, 64.0, "target y");
    assert_close(target.width, 20.0, "target width");
    assert_close(target.height, 60.0, "target height");
    assert_close(target.y + target.height, 124.0, "target bottom");
    assert_target_pixel(&session, target.x + 5.0, target.y + target.height - 5.0)
}

#[test]
fn auto_parent_applies_percentage_minimum_and_maximum_after_final_padding_box() -> Result<(), String> {
    let mut session = start(AUTO_PARENT_PERCENT_LIMIT_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeは120pxのpadding-box基準で75%をmax-height:60%により72pxへ制約する。 */
    assert_close(target.x, 4.0, "target x");
    assert_close(target.y, 4.0, "target y");
    assert_close(target.width, 20.0, "target width");
    assert_close(target.height, 72.0, "target height");
    assert_close(target.y + target.height, 76.0, "target bottom");
    assert_target_pixel(&session, target.x + 1.0, target.y + target.height - 2.0)
}

#[test]
fn transformed_fixed_right_edge_uses_border_adjusted_padding_box_after_scroll() -> Result<(), String> {
    let mut session = start(TRANSFORMED_FIXED_BORDER_PADDING_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeのtransform CBはborder box(0,100,241,128)からpadding box(4,104,232,116)を使う。 */
    assert_close(target.x, 170.671_875, "target x");
    assert_close(target.y, 104.0, "target y");
    assert_close(target.width, 65.328_125, "target width");
    assert_close(target.height, 20.0, "target height");
    assert_close(target.y + target.height, 124.0, "target bottom");
    assert_target_after_scroll(&mut session, &target)
}

#[test]
fn auto_parent_percentage_height_uses_minimum_when_maximum_is_smaller() -> Result<(), String> {
    let mut session = start(AUTO_PARENT_MINIMUM_HEIGHT_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeはmax-heightを無視し、親padding boxの160px基準から(4,84,20,80)を得る。 */
    assert_close(target.x, 4.0, "target x");
    assert_close(target.y, 84.0, "target y");
    assert_close(target.width, 20.0, "target width");
    assert_close(target.height, 80.0, "target height");
    assert_close(target.y + target.height, 164.0, "target bottom");
    assert_target_pixel(&session, target.x + 1.0, target.y + target.height - 2.0)
}

#[test]
fn normal_flow_minimum_height_wins_over_a_smaller_maximum() -> Result<(), String> {
    let mut session = start(NORMAL_FLOW_MINIMUM_HEIGHT_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeの通常flow border boxはmin-height 140pxとedge 28pxで168pxになる。 */
    assert_close(target.x, 0.0, "target x");
    assert_close(target.y, 0.0, "target y");
    assert_close(target.width, 228.0, "target width");
    assert_close(target.height, 168.0, "target height");
    assert_target_pixel(&session, target.x + 5.0, target.y + target.height - 5.0)
}
