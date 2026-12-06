use super::super::HtmlInteractiveSession;
use super::super::tests::support::element_box;
use crate::renderer::backends::html_browser::{HtmlBrowserSource, HtmlBrowserViewport};

const VIEWPORT_WIDTH: u32 = 320;
const VIEWPORT_HEIGHT: u32 = 240;
const TARGET_X: f32 = 12.0;
const TARGET_Y: f32 = 10.0;
const TARGET_WIDTH: f32 = 100.0;
const TARGET_HEIGHT: f32 = 20.0;
const COLLAPSING_PARENT_Y: f32 = 10.0;
const COLLAPSING_PARENT_HEIGHT: f32 = 38.0;
const RESIZE_VIEWPORT_WIDTH: u32 = 400;
const RESIZED_VIEWPORT_WIDTH: u32 = 600;

const MIXED_MARGIN_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: flow-root; width: 200px; }
#target { width: 100px; height: 20px; margin: 5% 12px; background: #123456; }
#after { height: 8px; }
</style><div id=parent><div id=target></div><div id=after></div></div>"#;

const COLLAPSING_MIXED_MARGIN_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: block; width: 200px; }
#target { width: 100px; height: 20px; margin: 5% 12px; background: #123456; }
#after { height: 8px; }
</style><div id=parent><div id=target></div><div id=after></div></div>"#;

const TRAILING_COLLAPSE_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: block; width: 200px; }
#target { width: 100px; height: 20px; margin: 5% 12px; background: #123456; }
#outside { height: 8px; }
</style><div id=parent><div id=target></div></div><div id=outside></div>"#;

const AUTO_AND_CASCADE_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { width: 200px; }
#auto { width: 100px; height: 20px; margin: 5% auto; }
#cascade { width: 100px; height: 20px; margin-left: auto; margin: 5% 12px; }
</style><div id=parent><div id=auto></div><div id=cascade></div></div>"#;

const RESIZABLE_SIBLING_COLLAPSE_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { width: 50%; }
#first { height: 20px; margin: 0 0 5%; }
#second { height: 8px; margin: 4px 0 0; }
</style><div id=parent><div id=first></div><div id=second></div></div>"#;

const FLEX_MIXED_MARGIN_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: flex; flex-direction: column; width: 200px; }
#target { width: 100px; height: 20px; margin: 5% 12px; }
#after { height: 8px; }
</style><div id=parent><div id=target></div><div id=after></div></div>"#;

const GRID_MIXED_MARGIN_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: grid; grid-template-columns: 1fr; width: 200px; }
#target { width: 100px; height: 20px; margin: 5% 12px; }
#after { height: 8px; }
</style><div id=parent><div id=target></div><div id=after></div></div>"#;

#[test]
fn normal_flow_mixed_percentage_and_pixel_margins_use_parent_inline_width() -> Result<(), String> {
    let mut session = start(MIXED_MARGIN_DOCUMENT)?;
    let target = target_box(&mut session)?;
    let after = element_box(&mut session, "after")?;

    /* WHY: Chromeは5%を200px parent inline-sizeから10pxへ解決し、targetを(12,10,100,20)に置く。 */
    assert_close(target.x, TARGET_X, "target x");
    assert_close(target.y, TARGET_Y, "target y");
    assert_close(target.width, TARGET_WIDTH, "target width");
    assert_close(target.height, TARGET_HEIGHT, "target height");
    assert_close(after.y, 40.0, "following flow y");
    Ok(())
}

#[test]
fn collapsing_parent_uses_the_same_mixed_margin_used_values() -> Result<(), String> {
    let mut session = start(COLLAPSING_MIXED_MARGIN_DOCUMENT)?;
    let parent = element_box(&mut session, "parent")?;
    let target = target_box(&mut session)?;
    let after = element_box(&mut session, "after")?;

    /* WHY: Chromeはfirst childの10px top marginをparentとcollapseし、parentを(0,10,200,38)にする。 */
    assert_close(parent.y, COLLAPSING_PARENT_Y, "parent y");
    assert_close(parent.height, COLLAPSING_PARENT_HEIGHT, "parent height");
    assert_close(target.x, TARGET_X, "target x");
    assert_close(target.y, TARGET_Y, "target y");
    assert_close(after.y, 40.0, "following flow y");
    Ok(())
}

#[test]
fn trailing_collapse_uses_the_same_mixed_margin_used_values() -> Result<(), String> {
    let mut session = start(TRAILING_COLLAPSE_DOCUMENT)?;
    let target = target_box(&mut session)?;
    let outside = element_box(&mut session, "outside")?;

    /* WHY: Chromeではtargetの10px bottom marginがparent外へcollapseし、次のblockはy=40になる。 */
    assert_close(target.y, TARGET_Y, "target y");
    assert_close(outside.y, 40.0, "outside sibling y");
    Ok(())
}

#[test]
fn percentage_margin_shorthand_sets_and_clears_auto_sides() -> Result<(), String> {
    let mut session = start(AUTO_AND_CASCADE_DOCUMENT)?;
    let auto = element_box(&mut session, "auto")?;
    let cascade = element_box(&mut session, "cascade")?;

    /* WHY: Chrome centers `5% auto`, then later shorthand clears preceding margin-left:auto. */
    assert_close(auto.x, 50.0, "auto x");
    assert_close(auto.y, 10.0, "auto y");
    assert_close(cascade.x, TARGET_X, "cascade x");
    assert_close(cascade.y, 40.0, "cascade y");
    Ok(())
}

#[test]
fn sibling_collapse_resolves_bottom_percentage_after_resize() -> Result<(), String> {
    let mut session =
        start_with_viewport(RESIZABLE_SIBLING_COLLAPSE_DOCUMENT, RESIZE_VIEWPORT_WIDTH)?;
    assert_sibling_collapse(&mut session, 200.0, 30.0)?;
    let viewport = HtmlBrowserViewport::new(RESIZED_VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0)
        .map_err(|error| error.to_string())?;
    session
        .resize(viewport)
        .map_err(|error| error.to_string())?;
    assert_sibling_collapse(&mut session, 300.0, 35.0)
}

#[test]
fn flex_item_mixed_percentage_and_pixel_margin_matches_chrome() -> Result<(), String> {
    let mut session = start(FLEX_MIXED_MARGIN_DOCUMENT)?;
    let target = target_box(&mut session)?;
    let after = element_box(&mut session, "after")?;

    assert_close(target.x, TARGET_X, "flex target x");
    assert_close(target.y, TARGET_Y, "flex target y");
    assert_close(after.y, 40.0, "flex after y");
    Ok(())
}

#[test]
fn grid_item_mixed_percentage_and_pixel_margin_matches_chrome() -> Result<(), String> {
    let mut session = start(GRID_MIXED_MARGIN_DOCUMENT)?;
    let target = target_box(&mut session)?;
    let after = element_box(&mut session, "after")?;

    assert_close(target.x, TARGET_X, "grid target x");
    assert_close(target.y, TARGET_Y, "grid target y");
    assert_close(after.y, 40.0, "grid after y");
    Ok(())
}

fn start(html: &str) -> Result<HtmlInteractiveSession, String> {
    start_with_viewport(html, VIEWPORT_WIDTH)
}

fn start_with_viewport(html: &str, width: u32) -> Result<HtmlInteractiveSession, String> {
    let source = HtmlBrowserSource::new(html, "https://example.test/mixed-margin.html")
        .map_err(|error| error.to_string())?;
    let viewport =
        HtmlBrowserViewport::new(width, VIEWPORT_HEIGHT, 1.0).map_err(|error| error.to_string())?;
    HtmlInteractiveSession::start(source, viewport).map_err(|error| error.to_string())
}

fn assert_sibling_collapse(
    session: &mut HtmlInteractiveSession,
    parent_width: f32,
    second_y: f32,
) -> Result<(), String> {
    let parent = element_box(session, "parent")?;
    let second = element_box(session, "second")?;
    assert_close(parent.width, parent_width, "parent width");
    assert_close(second.y, second_y, "second y");
    Ok(())
}

fn target_box(
    session: &mut HtmlInteractiveSession,
) -> Result<super::super::types::ElementBox, String> {
    element_box(session, "target")
}

fn assert_close(actual: f32, expected: f32, name: &str) {
    assert!(
        (actual - expected).abs() < 0.01,
        "{name}: expected {expected}, got {actual}"
    );
}
