use crate::renderer::backends::html_browser::{HtmlBrowserSource, HtmlBrowserViewport};
use crate::renderer::backends::html_interactive::HtmlInteractiveSession;
use crate::renderer::backends::html_interactive::tests::support::element_box;

const VIEWPORT_WIDTH: u32 = 320;
const VIEWPORT_HEIGHT: u32 = 240;

const INLINE_SPAN_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { width: 200px; font: 10px/10px sans-serif; }
#target { margin: 0 5%; }
</style><div id=parent><span id=target>A</span></div>"#;

const INLINE_BLOCK_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { width: 200px; font-size: 0; line-height: 0; }
#target { display: inline-block; width: 20px; height: 10px; margin: 5% 12px; background: #123456; }
</style><div id=parent><span id=target></span></div>"#;

const FLOAT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: flow-root; width: 200px; }
#target { float: left; width: 20px; height: 10px; margin: 5% 12px; background: #123456; }
#clear { clear: both; height: 1px; }
</style><div id=parent><div id=target></div><div id=clear></div></div>"#;

const RESIZABLE_INLINE_BLOCK_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { width: 50%; font-size: 0; line-height: 0; }
#target { display: inline-block; width: 20px; height: 10px; margin: 5% 12px; background: #123456; }
</style><div id=parent><span id=target></span></div>"#;

const FLOAT_CLEAR_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: flow-root; width: 200px; }
#first, #second { float: left; width: 20px; height: 10px; background: #123456; }
#second { clear: left; }
#after { clear: both; height: 1px; }
</style><div id=parent><div id=first></div><div id=second></div><div id=after></div></div>"#;

const NON_FLOW_CLEAR_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: flow-root; width: 200px; }
#float { float: left; width: 20px; height: 10px; background: #123456; }
#hidden { display: none; clear: both; }
#absolute { position: absolute; clear: both; height: 5px; }
#after { clear: both; height: 1px; }
</style><div id=parent><div id=float></div><div id=hidden></div><div id=absolute></div><div id=after></div></div>"#;

const REVERT_CLEAR_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: flow-root; width: 200px; }
#float { float: left; width: 20px; height: 10px; background: #123456; }
#stylesheet { clear: both; clear: revert; height: 1px; }
#after { clear: both; height: 1px; }
</style><div id=parent><div id=float></div><div id=stylesheet></div><div id=inline style="clear:both;clear:revert-layer;height:1px"></div><div id=after></div></div>"#;

const FLOAT_CLEAR_TEXT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: flow-root; width: 200px; }
#first { float: left; width: 20px; height: 40px; background: #123456; }
#second { float: left; clear: left; width: 20px; height: 10px; background: #123456; }
</style><div id=parent><div id=first></div><span id=a>A</span><div id=second></div><span id=b>B</span></div>"#;

const FLOW_ROOT_FLOAT_HEIGHT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
#parent { display: flow-root; width: 200px; }
#first { float: left; width: 20px; height: 40px; background: #123456; }
#second { float: left; clear: left; width: 20px; height: 10px; background: #123456; }
#after { height: 1px; background: #654321; }
</style><div id=parent><div id=first></div><div id=second></div></div><div id=after></div>"#;

#[test]
fn inline_span_percentage_margin_uses_parent_inline_width() -> Result<(), String> {
    let mut session = start(INLINE_SPAN_DOCUMENT)?;
    let target = element_box(&mut session, "target")?;

    /* WHY: Chrome resolves 5% inline-start margin against the 200px parent width. */
    assert_close(target.x, 10.0, "span x");
    Ok(())
}

#[test]
fn inline_block_percentage_margins_use_parent_inline_width() -> Result<(), String> {
    let mut session = start(INLINE_BLOCK_DOCUMENT)?;
    let target = element_box(&mut session, "target")?;

    /* WHY: Chrome places the 20x10 border box after 12px inline and 5% block margins. */
    assert_geometry(&target, (12.0, 10.0, 20.0, 10.0), "inline-block");
    Ok(())
}

#[test]
fn float_percentage_margins_and_clear_use_parent_inline_width() -> Result<(), String> {
    let mut session = start(FLOAT_DOCUMENT)?;
    let target = element_box(&mut session, "target")?;
    let clear = element_box(&mut session, "clear")?;

    /* WHY: Chrome uses 200px for all percentage margins, leaving the clear block at y=30. */
    assert_geometry(&target, (12.0, 10.0, 20.0, 10.0), "float");
    assert_close(clear.y, 30.0, "clear y");
    Ok(())
}

#[test]
fn inline_block_percentage_margin_recomputes_after_resize() -> Result<(), String> {
    let mut session = start(RESIZABLE_INLINE_BLOCK_DOCUMENT)?;
    let initial = element_box(&mut session, "target")?;
    assert_geometry(&initial, (12.0, 8.0, 20.0, 10.0), "initial inline-block");

    let viewport =
        HtmlBrowserViewport::new(400, VIEWPORT_HEIGHT, 1.0).map_err(|error| error.to_string())?;
    session
        .resize(viewport)
        .map_err(|error| error.to_string())?;
    let resized = element_box(&mut session, "target")?;
    assert_geometry(&resized, (12.0, 10.0, 20.0, 10.0), "resized inline-block");
    Ok(())
}

#[test]
fn float_with_clear_moves_below_the_matching_prior_float() -> Result<(), String> {
    let mut session = start(FLOAT_CLEAR_DOCUMENT)?;
    let second = element_box(&mut session, "second")?;
    let after = element_box(&mut session, "after")?;

    assert_close(second.y, 10.0, "cleared float y");
    assert_close(after.y, 20.0, "following clear y");
    Ok(())
}

#[test]
fn clear_does_not_move_hidden_or_out_of_flow_elements() -> Result<(), String> {
    let mut session = start(NON_FLOW_CLEAR_DOCUMENT)?;
    let after = element_box(&mut session, "after")?;

    assert_close(after.y, 10.0, "clear after hidden and absolute nodes");
    Ok(())
}

#[test]
fn clear_revert_values_reset_to_none_without_origin_or_layer_support() -> Result<(), String> {
    let mut session = start(REVERT_CLEAR_DOCUMENT)?;
    let stylesheet = element_box(&mut session, "stylesheet")?;
    let inline = element_box(&mut session, "inline")?;
    let after = element_box(&mut session, "after")?;

    /* WHY: このrendererにはUA clear宣言・user origin・cascade layerがないため、revert系はnoneへ戻す。 */
    assert_close(stylesheet.y, 0.0, "stylesheet revert y");
    assert_close(inline.y, 1.0, "inline revert-layer y");
    assert_close(after.y, 10.0, "following clear y");
    Ok(())
}

#[test]
fn float_clearance_does_not_move_the_active_inline_line() -> Result<(), String> {
    let mut session = start(FLOAT_CLEAR_TEXT_DOCUMENT)?;
    let first = element_box(&mut session, "first")?;
    let a = element_box(&mut session, "a")?;
    let second = element_box(&mut session, "second")?;
    let b = element_box(&mut session, "b")?;

    /* WHY: Chrome keeps A/B on the active line while only the cleared float moves below first.
    KRRのunboxed inline ElementBox原点はChromeの-1pxと既存差があるため、line共有を相対座標で固定する。 */
    assert_close(first.y, 0.0, "first float y");
    assert_close(second.y, 40.0, "cleared float y");
    assert_close(b.y, a.y, "text remains on the active inline line");
    Ok(())
}

#[test]
fn flow_root_auto_height_contains_cleared_float_bottom() -> Result<(), String> {
    let mut session = start(FLOW_ROOT_FLOAT_HEIGHT_DOCUMENT)?;
    let parent = element_box(&mut session, "parent")?;
    let second = element_box(&mut session, "second")?;
    let after = element_box(&mut session, "after")?;

    /* WHY: flow-root establishes a BFC, so its auto height contains the cleared float to y=50. */
    assert_close(second.y, 40.0, "cleared float y");
    assert_close(parent.height, 50.0, "flow-root height");
    assert_close(after.y, 50.0, "following sibling y");
    Ok(())
}

fn start(html: &str) -> Result<HtmlInteractiveSession, String> {
    let source = HtmlBrowserSource::new(html, "https://example.test/inline-margin.html")
        .map_err(|error| error.to_string())?;
    let viewport = HtmlBrowserViewport::new(VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0)
        .map_err(|error| error.to_string())?;
    HtmlInteractiveSession::start(source, viewport).map_err(|error| error.to_string())
}

fn assert_geometry(
    actual: &crate::renderer::backends::html_interactive::types::ElementBox,
    expected: (f32, f32, f32, f32),
    label: &str,
) {
    assert_close(actual.x, expected.0, &format!("{label} x"));
    assert_close(actual.y, expected.1, &format!("{label} y"));
    assert_close(actual.width, expected.2, &format!("{label} width"));
    assert_close(actual.height, expected.3, &format!("{label} height"));
}

fn assert_close(actual: f32, expected: f32, label: &str) {
    assert!(
        (actual - expected).abs() < 0.01,
        "{label}: expected {expected}, got {actual}"
    );
}
