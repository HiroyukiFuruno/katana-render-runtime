use super::super::HtmlInteractiveSession;
use crate::renderer::backends::html_browser::{
    HtmlBrowserInput, HtmlBrowserSource, HtmlBrowserViewport,
};
use crate::renderer::backends::html_interactive::types::ElementBox;

const VIEWPORT_WIDTH: u32 = 320;
const VIEWPORT_HEIGHT: u32 = 240;
const RGBA_CHANNEL_COUNT: usize = 4;
const TARGET_BACKGROUND: [u8; RGBA_CHANNEL_COUNT] = [18, 52, 86, 255];
const BACKGROUND_WHITE: [u8; RGBA_CHANNEL_COUNT] = [255; RGBA_CHANNEL_COUNT];

#[path = "layout_position_intrinsic_limits_tests.rs"]
mod limit_tests;
#[path = "layout_position_intrinsic_percent_height_tests.rs"]
mod percent_height_tests;
#[path = "layout_position_intrinsic_percent_padding_tests.rs"]
mod percent_padding_tests;
#[path = "layout_position_intrinsic_positioned_flow_tests.rs"]
mod positioned_flow_tests;

#[test]
fn positioned_auto_width_uses_chrome_measured_width_x_and_bottom() -> Result<(), String> {
    let mut session = start(PADDED_ABSOLUTE_DOCUMENT)?;
    let target = target_box(&mut session)?;

    assert_close(target.x, 144.671_88, "target x");
    assert_close(target.width, 65.328_125, "target width");
    assert_close(target.y, 94.0, "target y");
    assert_close(target.height, 16.0, "target height");
    assert_close(target.y + target.height, 110.0, "target bottom");
    assert_target_pixel(&session, target.x + 1.0, target.y + target.height - 2.0)
}

#[test]
fn transformed_fixed_auto_width_uses_its_containing_block_after_scroll() -> Result<(), String> {
    let mut session = start(TRANSFORMED_FIXED_DOCUMENT)?;
    let target = target_box(&mut session)?;

    assert_close(target.x, 124.671_875, "transformed fixed x");
    assert_close(target.y, 220.0, "transformed fixed y");
    assert_close(target.height, 20.0, "transformed fixed height");
    assert_close(target.width, 65.328_125, "transformed fixed width");
    session
        .dispatch_input(HtmlBrowserInput::Scroll {
            delta_x: 0.0,
            delta_y: 100.0,
        })
        .map_err(|error| error.to_string())?;
    assert_close(
        session
            .latest_frame()
            .ok_or("missing scrolled frame")?
            .scroll_y,
        100.0,
        "scroll y",
    );
    assert_target_pixel(
        &session,
        target.x + 1.0,
        target.y - 100.0 + target.height - 2.0,
    )
}

#[test]
fn positioned_percent_edges_project_through_used_border_box() -> Result<(), String> {
    let mut session = start(PERCENT_ABSOLUTE_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeは(33, 23, 87.328125, 40)であり、既存のKRR本文行高だけが2px短い。 */
    assert_close(target.x, 33.0, "target x");
    assert_close(target.y, 23.0, "target y");
    assert_close(target.width, 87.328_125, "target width");
    assert_close(target.height, 38.0, "target height");
    assert_close(target.y + target.height, 61.0, "target bottom");
    assert_target_pixel(&session, target.x + 1.0, target.y + target.height - 2.0)
}

#[test]
fn border_box_auto_height_uses_resolved_percentage_edges() -> Result<(), String> {
    let mut session = start(BORDER_BOX_PERCENT_ABSOLUTE_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeは(91.671875, 49, 95.328125, 48)であり、本文行高の差だけを許容する。 */
    assert_close(target.x, 91.671_875, "target x");
    assert_close(target.y, 51.0, "target y");
    assert_close(target.width, 95.328_125, "target width");
    assert_close(target.height, 46.0, "target height");
    assert_close(target.y + target.height, 97.0, "target bottom");
    assert_target_pixel(&session, target.x + 5.0, target.y + target.height - 5.0)
}

#[test]
fn positioned_opposing_percentage_insets_keep_taffy_stretch_size() -> Result<(), String> {
    let mut session = start(OPPOSING_PERCENT_ABSOLUTE_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeの両辺% inset stretch矩形は(22, 12, 154, 84)である。 */
    assert_close(target.x, 22.0, "target x");
    assert_close(target.y, 12.0, "target y");
    assert_close(target.width, 154.0, "target width");
    assert_close(target.height, 84.0, "target height");
    assert_close(target.y + target.height, 96.0, "target bottom");
    assert_target_pixel(&session, target.x + 1.0, target.y + target.height - 2.0)
}

#[test]
fn transformed_fixed_opposing_insets_stretch_after_scroll() -> Result<(), String> {
    let mut session = start(OPPOSING_INSET_TRANSFORMED_FIXED_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeのpx/%混在stretch矩形は(20, 160, 160, 70)である。 */
    assert_close(target.x, 20.0, "target x");
    assert_close(target.y, 160.0, "target y");
    assert_close(target.width, 160.0, "target width");
    assert_close(target.height, 70.0, "target height");
    assert_close(target.y + target.height, 230.0, "target bottom");
    assert_target_after_scroll(&mut session, &target)
}

#[test]
fn transformed_fixed_percent_edges_keep_the_taffy_position_after_scroll() -> Result<(), String> {
    let mut session = start(PERCENT_TRANSFORMED_FIXED_DOCUMENT)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeの矩形は(84.671875, 190, 85.328125, 40)である。 */
    assert_close(target.x, 84.671_875, "target x");
    assert_close(target.y, 190.0, "target y");
    assert_close(target.width, 85.328_125, "target width");
    assert_close(target.height, 40.0, "target height");
    assert_close(target.y + target.height, 230.0, "target bottom");
    assert_target_after_scroll(&mut session, &target)
}

fn assert_target_after_scroll(
    session: &mut HtmlInteractiveSession,
    target: &ElementBox,
) -> Result<(), String> {
    session
        .dispatch_input(HtmlBrowserInput::Scroll {
            delta_x: 0.0,
            delta_y: 100.0,
        })
        .map_err(|error| error.to_string())?;
    assert_target_pixel(
        session,
        target.x + 1.0,
        target.y - 100.0 + target.height - 2.0,
    )
}

fn start(html: &str) -> Result<HtmlInteractiveSession, String> {
    let source = HtmlBrowserSource::new(html, "https://example.test/positioned.html")
        .map_err(|error| error.to_string())?;
    let viewport = HtmlBrowserViewport::new(VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0)
        .map_err(|error| error.to_string())?;
    HtmlInteractiveSession::start(source, viewport).map_err(|error| error.to_string())
}

fn target_box(session: &mut HtmlInteractiveSession) -> Result<ElementBox, String> {
    element_box(session, "target")
}

fn element_box(session: &mut HtmlInteractiveSession, id: &str) -> Result<ElementBox, String> {
    let node_id = session
        .runtime
        .node_for_element_id(id)
        .ok_or_else(|| format!("missing {id} node"))?
        .0;
    session
        .layout()
        .map_err(|error| error.to_string())?
        .element_boxes
        .into_iter()
        .find(|element| element.node_id == node_id)
        .ok_or_else(|| format!("missing {id} box"))
}

fn assert_element_geometry(
    session: &mut HtmlInteractiveSession,
    id: &str,
    expected: (f32, f32, f32, f32),
) -> Result<(), String> {
    let element = element_box(session, id)?;
    assert_close(element.x, expected.0, &format!("{id} x"));
    assert_close(element.y, expected.1, &format!("{id} y"));
    assert_close(element.width, expected.2, &format!("{id} width"));
    assert_close(element.height, expected.3, &format!("{id} height"));
    Ok(())
}

fn assert_target_pixel(session: &HtmlInteractiveSession, x: f32, y: f32) -> Result<(), String> {
    assert_pixel_color(session, x, y, TARGET_BACKGROUND)
}

fn assert_pixel_color(
    session: &HtmlInteractiveSession,
    x: f32,
    y: f32,
    expected: [u8; RGBA_CHANNEL_COUNT],
) -> Result<(), String> {
    let frame = session.latest_frame().ok_or("missing target frame")?;
    let index = (y as usize * frame.viewport.width as usize + x as usize) * TARGET_BACKGROUND.len();
    let pixel = frame
        .pixels
        .get(index..index + TARGET_BACKGROUND.len())
        .ok_or("target pixel is outside frame")?;
    if pixel == expected {
        Ok(())
    } else {
        Err(format!("target pixel {pixel:?} != {expected:?}"))
    }
}

fn assert_close(actual: f32, expected: f32, name: &str) {
    assert!(
        (actual - expected).abs() < 0.01,
        "{name}: expected {expected}, got {actual}"
    );
}

const PADDED_ABSOLUTE_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; height: 100px; padding: 10px; }
#target { position: absolute; right: 10px; bottom: 10px; background: #123456; }
</style><div id=parent><div id=target>long word</div></div>"#;

const TRANSFORMED_FIXED_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#spacer { height: 150px; }
#translated { transform: translateX(0); width: 200px; height: 100px; }
#target { position: fixed; right: 10px; bottom: 10px; height: 20px; background: #123456; }
#tail { height: 300px; }
</style><div id=spacer></div><div id=translated><div id=target>long word</div></div><div id=tail></div>"#;

const PERCENT_ABSOLUTE_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; height: 100px; padding: 10px; }
#target { position: absolute; left: 10%; top: 10%; margin: 5%; padding: 5%; background: #123456; }
</style><div id=parent><div id=target>long word</div></div>"#;

const PERCENT_TRANSFORMED_FIXED_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#spacer { height: 150px; }
#translated { transform: translateX(0); width: 200px; height: 100px; }
#target { position: fixed; right: 10%; bottom: 10%; height: 20px; margin: 5%; padding: 5%; background: #123456; }
#tail { height: 300px; }
</style><div id=spacer></div><div id=translated><div id=target>long word</div></div><div id=tail></div>"#;

const BORDER_BOX_PERCENT_ABSOLUTE_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; height: 100px; padding: 10px; }
#target { position: absolute; right: 10%; bottom: 10%; box-sizing: border-box; margin: 5%; padding: 5%; border: 4px solid #123456; background: #123456; }
</style><div id=parent><div id=target>long word</div></div>"#;

const OPPOSING_PERCENT_ABSOLUTE_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; height: 100px; padding: 10px; }
#target { position: absolute; left: 10%; right: 20%; top: 10%; bottom: 20%; padding: 5%; background: #123456; }
</style><div id=parent><div id=target>long word</div></div>"#;

const OPPOSING_INSET_TRANSFORMED_FIXED_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#spacer { height: 150px; }
#translated { transform: translateX(0); width: 200px; height: 100px; }
#target { position: fixed; left: 20px; right: 10%; top: 10px; bottom: 20%; padding: 5%; background: #123456; }
#tail { height: 300px; }
</style><div id=spacer></div><div id=translated><div id=target>long word</div></div><div id=tail></div>"#;

const CONTENT_BOX_MIN_HEIGHT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; height: 100px; padding: 10px; }
#target { position: absolute; left: 10px; right: 10px; top: 10px; bottom: 10px; padding: 5%; min-height: 100px; overflow: hidden; background: #123456; }
#child { height: 180px; background: #abcdef; }
</style><div id=parent><div id=target><div id=child></div></div></div>"#;

const BORDER_BOX_MAX_HEIGHT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; height: 100px; padding: 10px; }
#target { position: absolute; left: 10px; right: 10px; top: 10px; bottom: 10px; box-sizing: border-box; padding: 5%; max-height: 60px; overflow: hidden; background: #123456; }
#child { height: 180px; background: #abcdef; }
</style><div id=parent><div id=target><div id=child></div></div></div>"#;

const MAX_HEIGHT_NONE_PERCENT_INSET_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; height: 100px; padding: 10px; }
#target { position: absolute; left: 10%; right: 20%; top: 10px; bottom: 10px; padding: 5%; max-height: 50%; max-height: none; background: #123456; }
</style><div id=parent><div id=target>long word</div></div>"#;

const AUTO_HEIGHT_BLOCK_LIMIT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { position: relative; width: 200px; height: 140px; }
#target { position: absolute; right: 10px; top: 10px; padding: 5%; min-height: 80px; max-height: 80px; overflow: hidden; background: #123456; }
</style><div id=parent><div id=target>long word</div></div>"#;
