use super::super::tests::support::{element_box, start_with_viewport};
use crate::renderer::backends::html_browser::HtmlBrowserViewport;

const INITIAL_VIEWPORT_WIDTH: u32 = 400;
const RESIZED_VIEWPORT_WIDTH: u32 = 600;
const VIEWPORT_HEIGHT: u32 = 240;
const TARGET_X: f32 = 12.0;

const FLEX_AUTO_MARGIN_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: flex; flex-direction: column; width: 200px; }
#target { width: 100px; height: 20px; margin: 5% auto; }
</style><div id=parent><div id=target></div></div>"#;

const FLEX_RESIZE_MARGIN_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: flex; flex-direction: column; width: 50%; }
#target { width: 100px; height: 20px; margin: 5% 12px; }
</style><div id=parent><div id=target></div></div>"#;

const GRID_AUTO_MARGIN_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: grid; width: 200px; }
#target { width: 100px; height: 20px; margin: 5% auto; }
</style><div id=parent><div id=target></div></div>"#;

#[test]
fn flex_item_percentage_auto_margin_uses_taffy_border_box_position() -> Result<(), String> {
    let mut session = start_with_viewport(
        FLEX_AUTO_MARGIN_DOCUMENT,
        INITIAL_VIEWPORT_WIDTH,
        VIEWPORT_HEIGHT,
    )?;
    let target = element_box(&mut session, "target")?;

    assert_close(target.x, 50.0, "target x");
    assert_close(target.y, 10.0, "target y");
    Ok(())
}

#[test]
fn flex_item_percentage_margin_recomputes_used_border_box_after_resize() -> Result<(), String> {
    let mut session = start_with_viewport(
        FLEX_RESIZE_MARGIN_DOCUMENT,
        INITIAL_VIEWPORT_WIDTH,
        VIEWPORT_HEIGHT,
    )?;
    assert_target_position(&mut session, 200.0, 10.0)?;
    let viewport = HtmlBrowserViewport::new(RESIZED_VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0)
        .map_err(|error| error.to_string())?;
    session
        .resize(viewport)
        .map_err(|error| error.to_string())?;
    assert_target_position(&mut session, 300.0, 15.0)
}

#[test]
fn grid_item_percentage_auto_margin_uses_grid_area_inline_size() -> Result<(), String> {
    let mut session = start_with_viewport(
        GRID_AUTO_MARGIN_DOCUMENT,
        INITIAL_VIEWPORT_WIDTH,
        VIEWPORT_HEIGHT,
    )?;
    let target = element_box(&mut session, "target")?;

    assert_close(target.x, 50.0, "target x");
    assert_close(target.y, 10.0, "target y");
    assert_close(target.width, 100.0, "target width");
    assert_close(target.height, 20.0, "target height");
    Ok(())
}

fn assert_target_position(
    session: &mut super::super::HtmlInteractiveSession,
    parent_width: f32,
    target_y: f32,
) -> Result<(), String> {
    let parent = element_box(session, "parent")?;
    let target = element_box(session, "target")?;
    assert_close(parent.width, parent_width, "parent width");
    assert_close(target.x, TARGET_X, "target x");
    assert_close(target.y, target_y, "target y");
    Ok(())
}

fn assert_close(actual: f32, expected: f32, name: &str) {
    assert!(
        (actual - expected).abs() < 0.01,
        "{name}: expected {expected}, got {actual}"
    );
}
