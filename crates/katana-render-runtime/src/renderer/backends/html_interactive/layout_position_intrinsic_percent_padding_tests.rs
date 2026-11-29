use super::*;

const OUT_OF_FLOW_PARENT_AUTO_HEIGHT: f32 = 98.0;
const OUT_OF_FLOW_SIBLING_X: f32 = 14.0;
const OUT_OF_FLOW_SIBLING_Y: f32 = 14.0;
const OUT_OF_FLOW_SIBLING_HEIGHT: f32 = 70.0;
const OUT_OF_FLOW_TARGET_CB_X: f32 = 4.0;
const OUT_OF_FLOW_TARGET_CB_Y: f32 = 4.0;
const OUT_OF_FLOW_TARGET_HEIGHT: f32 = 200.0;
const FLEX_CONTENT_BOX: (f32, f32, f32, f32) = (0.0, 0.0, 124.0, 69.0);
const FLEX_BORDER_BOX: (f32, f32, f32, f32) = (124.0, 0.0, 100.0, 49.0);
const GRID_CONTENT_BOX: (f32, f32, f32, f32) = (0.0, 69.0, 124.0, 46.5);
const GRID_BORDER_BOX: (f32, f32, f32, f32) = (150.0, 69.0, 100.0, 26.5);

fn flow_document(display: &str, padding: &str, target_height: &str, overflow: &str) -> String {
    format!(
        r#"<style>
html, body {{ margin: 0; }}
#parent {{ position: relative; display: {display}; width: 200px; padding: {padding}; border: 4px solid #000; {overflow} }}
#target {{ position: absolute; left: 0; right: 200px; top: 50%; height: {target_height}; background: #123456; }}
#flow {{ height: 70px; }}
</style><div id=parent><div id=target></div><div id=flow></div>"#
    )
}

fn transformed_fixed_document() -> &'static str {
    r#"<style>
html, body { margin: 0; }
#spacer { height: 100px; }
#parent { transform: translateX(0); width: 200px; padding: 10% 5%; border: 4px solid #000; }
#target { position: fixed; right: 0; top: 0; height: 20px; background: #123456; }
#flow { height: 70px; }
#after { height: 300px; }
</style><div id=spacer></div><div id=parent><div id=target>long word</div><div id=flow></div></div><div id=after></div>"#
}

fn flow_item_document(display: &str) -> String {
    let tracks = if display == "grid" {
        "grid-template-columns: 150px 150px;"
    } else {
        ""
    };
    format!(
        r#"<style>
html, body {{ margin: 0; }}
#parent {{ display: {display}; width: 300px; {tracks} }}
#target {{ position: relative; width: 100px; height: 20px; padding: 10%; background: #123456; }}
#inner {{ height: 10px; background: #fff; }}
</style><div id=parent><div id=target><div id=inner></div></div></div>"#
    )
}

fn out_of_flow_document(display: &str) -> String {
    format!(
        r#"<style>
html, body {{ margin: 0; }}
#parent {{ position: relative; display: {display}; width: 200px; padding: 10px; border: 4px solid #000; }}
#target {{ position: absolute; left: 0; top: 0; width: 40px; height: 200px; background: #123456; }}
#flow {{ height: 70px; background: #fff; }}
</style><div id=parent><div id=target></div><div id=flow></div>"#
    )
}

fn mixed_padding_box_sizing_document() -> &'static str {
    r#"<style>
html, body { margin: 0; }
.flex { display: flex; width: 300px; }
.grid { display: grid; width: 300px; grid-template-columns: 150px 150px; }
.content, .border {
  width: 100px; height: 20px; padding: 10% 8px 5% 6px;
  padding-left: 12px; padding: invalid; border: 2px solid #000;
}
.content { box-sizing: content-box; }
.border { box-sizing: border-box; }
</style><div class=flex><div class=content id=flex-content></div><div class=border id=flex-border></div></div><div class=grid><div class=content id=grid-content></div><div class=border id=grid-border></div></div>"#
}

fn assert_flow_target(
    document: &str,
    width: u32,
    expected: (f32, f32, f32, f32),
) -> Result<(), String> {
    let mut session = start_at_width(document, width)?;
    let target = target_box(&mut session)?;

    assert_close(target.x, expected.0, "target x");
    assert_close(target.y, expected.1, "target y");
    assert_close(target.width, expected.2, "target width");
    assert_close(target.height, expected.3, "target height");
    assert_target_pixel(&session, target.x + 1.0, target.y + target.height - 2.0)
}

fn start_at_width(html: &str, width: u32) -> Result<HtmlInteractiveSession, String> {
    let source = HtmlBrowserSource::new(html, "https://example.test/percent-padding.html")
        .map_err(|error| error.to_string())?;
    let viewport =
        HtmlBrowserViewport::new(width, VIEWPORT_HEIGHT, 1.0).map_err(|error| error.to_string())?;
    HtmlInteractiveSession::start(source, viewport).map_err(|error| error.to_string())
}

fn assert_out_of_flow_child_does_not_contribute_to_flow(display: &str) -> Result<(), String> {
    let mut session = start(&out_of_flow_document(display))?;
    let parent = element_box(&mut session, "parent")?;
    let flow = element_box(&mut session, "flow")?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeでは200pxのabsolute子はflex/grid itemでも親auto高さへ寄与しない。 */
    assert_close(
        parent.height,
        OUT_OF_FLOW_PARENT_AUTO_HEIGHT,
        "parent auto height",
    );
    assert_close(flow.x, OUT_OF_FLOW_SIBLING_X, "flow x");
    assert_close(flow.y, OUT_OF_FLOW_SIBLING_Y, "flow y");
    assert_close(flow.height, OUT_OF_FLOW_SIBLING_HEIGHT, "flow height");
    assert_close(target.x, OUT_OF_FLOW_TARGET_CB_X, "absolute target CB x");
    assert_close(target.y, OUT_OF_FLOW_TARGET_CB_Y, "absolute target CB y");
    assert_close(
        target.height,
        OUT_OF_FLOW_TARGET_HEIGHT,
        "absolute target height",
    );
    Ok(())
}

#[test]
fn block_percentage_padding_uses_the_parent_content_width_for_layout_and_absolute_cb()
-> Result<(), String> {
    let document = flow_document("block", "10% 5%", "50%", "");

    /* WHY: Chromeのparent border boxは240×142、padding box基準のabsolute子は(4,71,32,67)。 */
    assert_flow_target(&document, VIEWPORT_WIDTH, (4.0, 71.0, 32.0, 67.0))
}

#[test]
fn flex_percentage_padding_uses_the_shared_resolved_geometry() -> Result<(), String> {
    let document = flow_document("flex", "10% 5%", "50%", "");

    assert_flow_target(&document, VIEWPORT_WIDTH, (4.0, 71.0, 32.0, 67.0))
}

#[test]
fn grid_percentage_padding_uses_the_shared_resolved_geometry() -> Result<(), String> {
    let document = flow_document("grid", "10% 5%", "50%", "");

    assert_flow_target(&document, VIEWPORT_WIDTH, (4.0, 71.0, 32.0, 67.0))
}

#[test]
fn flex_absolute_child_is_excluded_from_taffy_flow_and_parent_auto_height() -> Result<(), String> {
    assert_out_of_flow_child_does_not_contribute_to_flow("flex")
}

#[test]
fn grid_absolute_child_is_excluded_from_taffy_flow_and_parent_auto_height() -> Result<(), String> {
    assert_out_of_flow_child_does_not_contribute_to_flow("grid")
}

#[test]
fn flex_mixed_padding_preserves_longhand_before_an_invalid_shorthand() -> Result<(), String> {
    let mut session = start_at_width(mixed_padding_box_sizing_document(), 360)?;
    assert_element_geometry(&mut session, "flex-content", FLEX_CONTENT_BOX)?;
    assert_element_geometry(&mut session, "flex-border", FLEX_BORDER_BOX)
}

#[test]
fn grid_mixed_padding_uses_grid_area_and_preserves_box_sizing() -> Result<(), String> {
    let mut session = start_at_width(mixed_padding_box_sizing_document(), 360)?;
    assert_element_geometry(&mut session, "grid-content", GRID_CONTENT_BOX)?;
    assert_element_geometry(&mut session, "grid-border", GRID_BORDER_BOX)
}

#[test]
fn percentage_padding_tracks_the_containing_inline_size_at_a_different_viewport()
-> Result<(), String> {
    let document = flow_document("block", "10% 5%", "50%", "");

    /* WHY: 400px viewportではpaddingが40px/20pxとなり、Chromeの子矩形は(4,79,40,75)。 */
    assert_flow_target(&document, 400, (4.0, 79.0, 40.0, 75.0))
}

#[test]
fn percentage_padding_drives_overflow_clip_with_the_same_resolved_box() -> Result<(), String> {
    let document = flow_document("block", "10% 5%", "100%", "overflow: hidden;");
    let mut session = start(&document)?;
    let target = target_box(&mut session)?;

    assert_close(target.y, 71.0, "target y");
    assert_close(target.height, 134.0, "target height");
    assert_target_pixel(&session, 5.0, 100.0)?;
    assert_pixel_color(&session, 5.0, 160.0, BACKGROUND_WHITE)
}

#[test]
fn transformed_fixed_percentage_padding_uses_the_padding_box_before_and_after_scroll()
-> Result<(), String> {
    let mut session = start(transformed_fixed_document())?;
    let target = target_box(&mut session)?;

    assert_close(target.x, 170.671_875, "target x");
    assert_close(target.y, 104.0, "target y");
    assert_close(target.width, 65.328_125, "target width");
    assert_close(target.height, 20.0, "target height");
    assert_target_after_scroll(&mut session, &target)
}

#[test]
fn px_padding_overrides_percentage_and_an_invalid_declaration_keeps_px() -> Result<(), String> {
    let document = flow_document("block", "10%; padding: 12px; padding: invalid", "50%", "");

    /* WHY: Chromeは最後のinvalidを捨て、12px paddingから(4,51,24,47)を得る。 */
    assert_flow_target(&document, VIEWPORT_WIDTH, (4.0, 51.0, 24.0, 47.0))
}

#[test]
fn block_item_percentage_padding_uses_the_parent_content_width() -> Result<(), String> {
    let mut session = start_at_width(&flow_item_document("block"), 360)?;
    let target = target_box(&mut session)?;

    assert_close(target.width, 160.0, "block target width");
    assert_close(target.height, 80.0, "block target height");
    assert_target_pixel(&session, 1.0, 1.0)
}

#[test]
fn flex_item_percentage_padding_uses_taffy_parent_width_once() -> Result<(), String> {
    let mut session = start_at_width(&flow_item_document("flex"), 360)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeは300px flex content boxを基準に30px edge、targetを160×80へ解決する。 */
    assert_close(target.width, 160.0, "flex target width");
    assert_close(target.height, 80.0, "flex target height");
    assert_target_pixel(&session, 1.0, 1.0)
}

#[test]
fn grid_item_percentage_padding_keeps_taffy_grid_area_used_edges() -> Result<(), String> {
    let mut session = start_at_width(&flow_item_document("grid"), 360)?;
    let target = target_box(&mut session)?;

    /* WHY: Chromeは150px grid areaを基準に15px edge、targetを130×50へ解決する。 */
    assert_close(target.width, 130.0, "grid target width");
    assert_close(target.height, 50.0, "grid target height");
    assert_target_pixel(&session, 1.0, 1.0)
}
