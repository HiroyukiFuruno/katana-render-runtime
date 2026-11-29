use crate::renderer::backends::html_browser::{HtmlBrowserSource, HtmlBrowserViewport};
use crate::renderer::backends::html_interactive::HtmlInteractiveSession;
use crate::renderer::backends::html_interactive::tests::support::element_box;

const VIEWPORT_WIDTH: u32 = 320;
const VIEWPORT_HEIGHT: u32 = 240;
const RESIZED_VIEWPORT_WIDTH: u32 = 400;
const FLOAT_HEIGHT: f32 = 40.0;
const EXPLICIT_HEIGHT: f32 = 20.0;
const INITIAL_PERCENT_WIDTH: f32 = 160.0;
const RESIZED_PERCENT_WIDTH: f32 = 200.0;
const POSITION_EPSILON: f32 = 0.01;

const BFC_FLOAT_HEIGHT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
.subject { width: 100px; }
.child { float: left; width: 20px; height: 40px; }
#overflow-parent { overflow: hidden; }
#inline-wrapper { font-size: 0; line-height: 0; }
#inline-parent { display: inline-block; }
#float-parent { float: left; }
.after { clear: both; height: 1px; }
</style><div id=overflow-parent class=subject><div class=child></div></div>
<div id=overflow-after class=after></div>
<div id=inline-wrapper><span id=inline-parent class=subject><span class=child></span></span></div>
<div id=inline-after class=after></div>
<div id=float-parent class=subject><div class=child></div></div>
<div id=float-after class=after></div>"#;

const POSITIONED_FLOAT_HEIGHT_DOCUMENT: &str = r#"<style>
html, body { margin: 0; }
.parent { left: 0; width: 100px; }
#absolute-parent { position: absolute; top: 0; }
#fixed-parent { position: fixed; top: 60px; }
.child { float: left; width: 20px; height: 40px; }
</style><div id=absolute-parent class=parent><div id=absolute-child class=child></div></div>
<div id=fixed-parent class=parent><div id=fixed-child class=child></div></div>"#;

#[test]
fn overflow_hidden_auto_height_contains_float() -> Result<(), String> {
    let mut session = start(BFC_FLOAT_HEIGHT_DOCUMENT)?;
    assert_containing_geometry(
        &mut session,
        "overflow-parent",
        "overflow-after",
        0.0,
        FLOAT_HEIGHT,
    )?;
    Ok(())
}

#[test]
fn inline_block_auto_height_contains_float() -> Result<(), String> {
    let mut session = start(BFC_FLOAT_HEIGHT_DOCUMENT)?;
    assert_containing_geometry(
        &mut session,
        "inline-parent",
        "inline-after",
        41.0,
        FLOAT_HEIGHT,
    )?;
    Ok(())
}

#[test]
fn float_auto_height_contains_nested_float() -> Result<(), String> {
    let mut session = start(BFC_FLOAT_HEIGHT_DOCUMENT)?;
    assert_containing_geometry(
        &mut session,
        "float-parent",
        "float-after",
        82.0,
        FLOAT_HEIGHT,
    )?;
    Ok(())
}

#[test]
fn overflow_modes_include_floats_except_clip() -> Result<(), String> {
    for (style, expected_height) in [
        ("overflow:hidden", FLOAT_HEIGHT),
        ("overflow:auto", FLOAT_HEIGHT),
        ("overflow:scroll", FLOAT_HEIGHT),
        ("overflow:clip", 0.0),
    ] {
        let document = isolated_document(style);
        let mut session = start(&document)?;
        assert_containing_geometry(&mut session, "parent", "after", 0.0, expected_height)?;
    }
    Ok(())
}

#[test]
fn normal_block_auto_height_does_not_contain_float() -> Result<(), String> {
    let document = isolated_document("");
    let mut session = start(&document)?;

    assert_containing_geometry(&mut session, "parent", "after", 0.0, 0.0)
}

#[test]
fn explicit_height_overrides_bfc_float_bottom() -> Result<(), String> {
    let document = isolated_document("overflow:hidden;height:20px");
    let mut session = start(&document)?;

    assert_containing_geometry(&mut session, "parent", "after", 0.0, EXPLICIT_HEIGHT)
}

#[test]
fn bfc_float_height_survives_percentage_width_resize() -> Result<(), String> {
    let document = isolated_document("overflow:hidden;width:50%");
    let mut session = start(&document)?;
    assert_resized_geometry(&mut session, INITIAL_PERCENT_WIDTH)?;

    let viewport = HtmlBrowserViewport::new(RESIZED_VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0)
        .map_err(|error| error.to_string())?;
    session
        .resize(viewport)
        .map_err(|error| error.to_string())?;
    assert_resized_geometry(&mut session, RESIZED_PERCENT_WIDTH)
}

#[test]
fn absolute_and_fixed_auto_heights_contain_float_only_children() -> Result<(), String> {
    let mut session = start(POSITIONED_FLOAT_HEIGHT_DOCUMENT)?;

    /* WHY: Chrome makes positioned elements BFCs, so their auto height contains floated children. */
    let results = [
        assert_positioned_geometry(&mut session, "absolute-parent", "absolute-child", 0.0),
        assert_positioned_geometry(&mut session, "fixed-parent", "fixed-child", 60.0),
    ];
    let failures = results
        .into_iter()
        .filter_map(Result::err)
        .collect::<Vec<_>>();
    if failures.is_empty() {
        Ok(())
    } else {
        Err(failures.join("; "))
    }
}

fn isolated_document(parent_style: &str) -> String {
    format!(
        "<style>html,body{{margin:0}}#parent{{width:100px;{parent_style}}}\
         #child{{float:left;width:20px;height:40px}}#after{{height:1px}}</style>\
         <div id=parent><div id=child></div></div><div id=after></div>"
    )
}

fn start(html: &str) -> Result<HtmlInteractiveSession, String> {
    let source = HtmlBrowserSource::new(html, "https://example.test/bfc.html")
        .map_err(|error| error.to_string())?;
    let viewport = HtmlBrowserViewport::new(VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0)
        .map_err(|error| error.to_string())?;
    HtmlInteractiveSession::start(source, viewport).map_err(|error| error.to_string())
}

fn assert_containing_geometry(
    session: &mut HtmlInteractiveSession,
    parent_id: &str,
    after_id: &str,
    expected_y: f32,
    expected_height: f32,
) -> Result<(), String> {
    let parent = element_box(session, parent_id)?;
    let after = element_box(session, after_id)?;

    let expected_after_y = expected_y + expected_height;
    if close(parent.y, expected_y)
        && close(parent.height, expected_height)
        && close(after.y, expected_after_y)
    {
        Ok(())
    } else {
        Err(format!(
            "{parent_id}: expected y={expected_y}, height={expected_height}; got y={}, height={}; \
             {after_id}: expected y={expected_after_y}, got y={}",
            parent.y, parent.height, after.y
        ))
    }
}

fn assert_resized_geometry(
    session: &mut HtmlInteractiveSession,
    expected_width: f32,
) -> Result<(), String> {
    let parent = element_box(session, "parent")?;
    let after = element_box(session, "after")?;
    if close(parent.width, expected_width)
        && close(parent.height, FLOAT_HEIGHT)
        && close(after.y, FLOAT_HEIGHT)
    {
        Ok(())
    } else {
        Err(format!(
            "resize: expected parent width={expected_width}, height={FLOAT_HEIGHT}, after y={FLOAT_HEIGHT}; \
             got parent width={}, height={}, after y={}",
            parent.width, parent.height, after.y
        ))
    }
}

fn assert_positioned_geometry(
    session: &mut HtmlInteractiveSession,
    parent_id: &str,
    child_id: &str,
    expected_y: f32,
) -> Result<(), String> {
    let parent = element_box(session, parent_id)?;
    let child = element_box(session, child_id)?;
    if close(parent.y, expected_y)
        && close(parent.width, 100.0)
        && close(parent.height, FLOAT_HEIGHT)
        && close(child.y, expected_y)
        && close(child.height, FLOAT_HEIGHT)
    {
        Ok(())
    } else {
        Err(format!(
            "{parent_id}: expected (y={expected_y}, width=100, height={FLOAT_HEIGHT}); got \
             (y={}, width={}, height={}); {child_id}: expected (y={expected_y}, height={FLOAT_HEIGHT}); \
             got (y={}, height={})",
            parent.y, parent.width, parent.height, child.y, child.height
        ))
    }
}

fn close(actual: f32, expected: f32) -> bool {
    (actual - expected).abs() < POSITION_EPSILON
}
