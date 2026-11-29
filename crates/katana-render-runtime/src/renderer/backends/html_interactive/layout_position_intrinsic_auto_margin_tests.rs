const TARGET_X: f32 = 50.0;
const TARGET_WIDTH: f32 = 100.0;
const TARGET_HEIGHT: f32 = 20.0;
const ABSOLUTE_TARGET_Y: f32 = 20.0;
const FIXED_TARGET_Y: f32 = 170.0;

const ABSOLUTE_AUTO_MARGIN_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; height: 100px; }
#target { position: absolute; left: 10%; right: 10%; top: 10%; width: 100px; height: 20px; margin: 5% auto; background: #123456; }
</style><div id=parent><div id=target></div></div>"#;

const FIXED_AUTO_MARGIN_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#spacer { height: 150px; }
#translated { transform: translateX(0); width: 200px; height: 100px; }
#target { position: fixed; left: 10%; right: 10%; top: 10%; width: 100px; height: 20px; margin: 5% auto; background: #123456; }
#tail { height: 300px; }
</style><div id=spacer></div><div id=translated><div id=target></div></div><div id=tail></div>"#;

#[test]
fn absolute_percentage_shorthand_auto_margin_uses_positioned_geometry() -> Result<(), String> {
    let mut session = super::start(ABSOLUTE_AUTO_MARGIN_DOCUMENT)?;
    let target = super::target_box(&mut session)?;

    assert_geometry(&target, TARGET_X, ABSOLUTE_TARGET_Y);
    super::assert_target_pixel(&session, target.x + 1.0, target.y + target.height - 2.0)
}

#[test]
fn transformed_fixed_percentage_shorthand_auto_margin_survives_scroll() -> Result<(), String> {
    let mut session = super::start(FIXED_AUTO_MARGIN_DOCUMENT)?;
    let target = super::target_box(&mut session)?;

    assert_geometry(&target, TARGET_X, FIXED_TARGET_Y);
    super::assert_target_after_scroll(&mut session, &target)
}

fn assert_geometry(target: &super::ElementBox, expected_x: f32, expected_y: f32) {
    super::assert_close(target.x, expected_x, "target x");
    super::assert_close(target.y, expected_y, "target y");
    super::assert_close(target.width, TARGET_WIDTH, "target width");
    super::assert_close(target.height, TARGET_HEIGHT, "target height");
}
