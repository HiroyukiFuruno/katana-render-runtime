use super::*;

const STATIC_POSITION_FLEX: (f32, f32, f32, f32) = (90.0, 40.0, 20.0, 20.0);
const STATIC_POSITION_GRID: (f32, f32, f32, f32) = (0.0, 140.0, 20.0, 20.0);
const POSITIONED_LIST_ABSOLUTE: (f32, f32, f32, f32) = (180.0, 80.0, 20.0, 20.0);
const POSITIONED_LIST_FIXED: (f32, f32, f32, f32) = (180.0, 180.0, 20.0, 20.0);
const POSITIONED_LIST_SHRINK_TO_FIT_X: f32 = 134.671_88;
const POSITIONED_LIST_SHRINK_TO_FIT_WIDTH: f32 = 65.328_125;
const POSITIONED_LIST_SHRINK_TO_FIT_RIGHT: f32 = 200.0;
const POSITIONED_LIST_SHRINK_TO_FIT_BOTTOM: f32 = 100.0;
const MARKER_GUTTER: f32 = 32.0;
const MARKER_FONT_SIZE: f32 = 16.0;

fn static_position_document() -> &'static str {
    r#"<style>
html, body { margin: 0; }
.flex, .grid { position: relative; width: 200px; height: 100px; }
.flex { display: flex; justify-content: center; align-items: center; }
.grid { display: grid; align-items: center; }
.target { position: absolute; width: 20px; height: 20px; background: #123456; }
</style><div class=flex><div class=target id=static-flex></div></div><div class=grid><div class=target id=static-grid></div></div>"#
}

fn positioned_ordered_list_document() -> &'static str {
    r#"<style>
html, body { margin: 0; }
ol { display: flex; position: relative; width: 200px; height: 100px; margin: 0; padding: 0; }
ol.fixed { transform: translateX(0); }
li { position: absolute; right: 0; bottom: 0; width: 20px; height: 20px; background: #123456; color: #f00; }
</style><ol><li id=list-absolute></li></ol><ol class=fixed><li id=list-fixed></li></ol>"#
}

fn positioned_ordered_list_shrink_to_fit_document() -> &'static str {
    r#"<style>
html, body { margin: 0; }
ol { display: flex; position: relative; width: 200px; height: 100px; margin: 0; padding: 0; }
li { position: absolute; right: 0; bottom: 0; background: #123456; color: #f00; }
</style><ol><li id=list-shrink>long word</li></ol>"#
}

fn assert_marker(session: &mut HtmlInteractiveSession, id: &str) -> Result<(), String> {
    let item = element_box(session, id)?;
    let layout = session.layout().map_err(|error| error.to_string())?;
    let marker = marker_position(&layout.svg, &item)?
        .ok_or_else(|| format!("{id}: missing red marker at item position"))?;
    let frame = session.latest_frame().ok_or("missing frame")?;
    marker_has_pixels(frame, item.x, marker)
        .then_some(())
        .ok_or_else(|| format!("{id}: no red pixels in marker region"))
}

fn marker_position(svg: &str, item: &ElementBox) -> Result<Option<(f32, f32)>, String> {
    let document = roxmltree::Document::parse(svg).map_err(|error| error.to_string())?;
    Ok(document.descendants().find_map(|node| {
        if !node.has_tag_name("text")
            || node.text() != Some("1.")
            || node.attribute("fill") != Some("#f00")
        {
            return None;
        }
        let x = node.attribute("x")?.parse::<f32>().ok()?;
        let y = node.attribute("y")?.parse::<f32>().ok()?;
        (x >= item.x - MARKER_GUTTER && x < item.x && y >= item.y && y <= item.y + item.height)
            .then_some((x, y))
    }))
}

fn marker_has_pixels(
    frame: &crate::renderer::backends::html_browser::HtmlBrowserFrame,
    item_x: f32,
    (marker_x, marker_baseline): (f32, f32),
) -> bool {
    let width = frame.viewport.width as usize;
    let height = frame.viewport.height as usize;
    let pixels = frame.pixels.as_chunks::<RGBA_CHANNEL_COUNT>().0;
    let x_start = marker_x.floor().max(0.0) as usize;
    let x_end = (item_x.ceil().max(0.0) as usize).min(width);
    let y_start = (marker_baseline - MARKER_FONT_SIZE).floor().max(0.0) as usize;
    let y_end = (marker_baseline.ceil().max(0.0) as usize).min(height);
    (y_start..y_end).any(|y| {
        (x_start..x_end).any(|x| {
            pixels
                .get(y * width + x)
                .is_some_and(|[red, green, blue, alpha]| *alpha > 0 && red > green && red > blue)
        })
    })
}

#[test]
fn flex_absolute_auto_insets_use_the_taffy_static_position() -> Result<(), String> {
    let mut session = start(static_position_document())?;
    assert_element_geometry(&mut session, "static-flex", STATIC_POSITION_FLEX)
}

#[test]
fn grid_absolute_auto_insets_use_the_taffy_static_position() -> Result<(), String> {
    let mut session = start(static_position_document())?;
    assert_element_geometry(&mut session, "static-grid", STATIC_POSITION_GRID)
}

#[test]
fn positioned_ordered_list_items_keep_markers_with_absolute_and_fixed_insets() -> Result<(), String>
{
    let mut session = start(positioned_ordered_list_document())?;
    assert_element_geometry(&mut session, "list-absolute", POSITIONED_LIST_ABSOLUTE)?;
    assert_element_geometry(&mut session, "list-fixed", POSITIONED_LIST_FIXED)?;
    assert_marker(&mut session, "list-absolute")?;
    assert_marker(&mut session, "list-fixed")
}

#[test]
fn positioned_ordered_list_item_preserves_intrinsic_shrink_to_fit_width() -> Result<(), String> {
    let mut session = start(positioned_ordered_list_shrink_to_fit_document())?;
    let item = element_box(&mut session, "list-shrink")?;

    /* WHY: Chromeのright:0;width:auto list itemは幅65.328125、右端200、下端100になる。 */
    assert_close(item.x, POSITIONED_LIST_SHRINK_TO_FIT_X, "shrink-to-fit x");
    assert_close(
        item.width,
        POSITIONED_LIST_SHRINK_TO_FIT_WIDTH,
        "shrink-to-fit width",
    );
    assert_close(
        item.x + item.width,
        POSITIONED_LIST_SHRINK_TO_FIT_RIGHT,
        "shrink-to-fit right",
    );
    assert_close(
        item.y + item.height,
        POSITIONED_LIST_SHRINK_TO_FIT_BOTTOM,
        "shrink-to-fit bottom",
    );
    assert_marker(&mut session, "list-shrink")
}

#[test]
fn positioned_list_item_retains_marker_when_inline_insets_are_auto() -> Result<(), String> {
    let html = positioned_ordered_list_document()
        .replace("right: 0; bottom: 0;", "top: 0;")
        .replace("margin: 0; padding: 0;", "margin: 0 0 0 40px; padding: 0;");
    let mut session = start(&html)?;
    let item = element_box(&mut session, "list-absolute")?;
    assert_close(item.x, 40.0, "auto-inline inset list start");
    assert_close(item.y, 0.0, "auto-inline inset list top");
    assert_close(
        item.width,
        POSITIONED_LIST_ABSOLUTE.2,
        "auto-inline inset list width",
    );
    assert_marker(&mut session, "list-absolute")?;
    assert_marker(&mut session, "list-fixed")
}
