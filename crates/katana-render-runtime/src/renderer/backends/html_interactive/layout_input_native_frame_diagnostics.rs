use super::super::super::HtmlInteractiveSession;
use super::super::super::types::ElementBox;
use super::{box_for, test_error};
use crate::renderer::backends::html_browser::HtmlBrowserFrame;

const NATIVE_FRAME_FILL: &str = r##"fill="#767676"/>"##;
const DYNAMIC_OUTER_FRAME: &str = r##"rx="10.5" ry="10.5" fill="#ffffff""##;
const DYNAMIC_BORDER_FRAME: &str =
    r##"rx="9.5" ry="9.5" fill="none" stroke="#767676" stroke-width="2""##;
const INNER_BORDER_INSET: f32 = 1.0;
const MAX_DIAGNOSTIC_RECT_FRAGMENTS: usize = 4;
const FOCUS_RECT_DIAGNOSTIC_DISTANCE: f32 = 5.0;
pub(super) const NATIVE_FRAME_SAMPLE_OFFSET: u32 = 9;

pub(super) fn native_frame_diagnostic(
    session: &mut HtmlInteractiveSession,
    element: &ElementBox,
) -> Result<String, String> {
    let layout = session.layout().map_err(|error| error.to_string())?;
    let native = native_outer_rect(&layout.svg).unwrap_or("missing");
    Ok(format!(
        "element=({}, {}, {}, {}), native_outer={native}",
        element.x, element.y, element.width, element.height
    ))
}

fn native_outer_rect(svg: &str) -> Option<&str> {
    let fill = svg.find(NATIVE_FRAME_FILL)?;
    let start = svg[..fill].rfind("<rect")?;
    Some(&svg[start..fill + NATIVE_FRAME_FILL.len()])
}

pub(super) fn frame_visibility_diagnostic(
    frame: &HtmlBrowserFrame,
    element: &ElementBox,
    sample_y: usize,
) -> String {
    format!(
        "frame scroll_y={}, content_height={}, viewport={}x{}, element_y={}, element_height={}, sample_y={sample_y}",
        frame.scroll_y,
        frame.content_height,
        frame.viewport.width,
        frame.viewport.height,
        element.y,
        element.height,
    )
}

pub(super) fn visible_sample_y(
    frame: &HtmlBrowserFrame,
    input: &ElementBox,
    id: &str,
) -> Result<usize, String> {
    let y = (input.y - frame.scroll_y) as usize + NATIVE_FRAME_SAMPLE_OFFSET as usize;
    (y < frame.viewport.height as usize)
        .then_some(y)
        .ok_or_else(|| {
            format!(
                "{id} sample outside viewport; {}",
                frame_visibility_diagnostic(frame, input, y)
            )
        })
}

pub(super) fn assert_dynamic_input_frame(svg: &str, diagnostic: &str) -> Result<(), String> {
    let outer = svg.contains(DYNAMIC_OUTER_FRAME);
    let border = svg.contains(DYNAMIC_BORDER_FRAME);
    (outer && border).then_some(()).ok_or_else(|| {
        format!(
            "dynamic author frame was not projected after DOM mutation; outer={outer}, border={border}; {}; {diagnostic}",
            input_frame_svg_diagnostic(svg)
        )
    })
}

fn input_frame_svg_diagnostic(svg: &str) -> String {
    let native_outer_count = svg.matches(NATIVE_FRAME_FILL).count();
    let target_radius_count = svg.matches(r#"rx="10.5" ry="10.5""#).count();
    let generic_border_count = svg.matches(r##"stroke="#767676""##).count();
    format!(
        "native_outer_count={native_outer_count}, radius_10_5_count={target_radius_count}, generic_border_count={generic_border_count}"
    )
}

pub(super) fn dynamic_input_diagnostic(
    session: &mut HtmlInteractiveSession,
    element: &ElementBox,
    node_id: u64,
    id: &str,
) -> Result<String, String> {
    let snapshot = session
        .runtime
        .snapshot()
        .map_err(|error| error.to_string())?;
    let projection = session.project_nodes().map_err(|error| error.to_string())?;
    let sidecar = projection
        .input_author_frame_sources
        .get(&node_id)
        .map_or("missing", String::as_str);
    let layout = session.layout().map_err(|error| error.to_string())?;
    let fragments = control_svg_fragments(&layout.svg, element);
    let element_markup = snapshot_element(&snapshot, id);
    Ok(format!(
        "node_id={node_id}, sidecar={sidecar:?}, markup={element_markup}, element=({}, {}, {}, {}), svg={fragments}",
        element.x, element.y, element.width, element.height,
    ))
}

fn snapshot_element(snapshot: &str, id: &str) -> String {
    let id = format!(r#"id="{id}""#);
    snapshot
        .find(&id)
        .and_then(|index| snapshot[..index].rfind('<').map(|start| &snapshot[start..]))
        .and_then(|element| {
            element
                .split_once('>')
                .map(|(start, _)| format!("{start}>"))
        })
        .unwrap_or_else(|| "missing".to_string())
}

fn control_svg_fragments(svg: &str, element: &ElementBox) -> String {
    let outer_y = format!(r#"y="{}""#, element.y);
    let inner_y = format!(r#"y="{}""#, element.y + INNER_BORDER_INSET);
    svg.split("<rect")
        .skip(1)
        .filter_map(|fragment| fragment.split_once("/>").map(|(rect, _)| rect))
        .filter(|rect| rect.contains(&outer_y) || rect.contains(&inner_y))
        .take(MAX_DIAGNOSTIC_RECT_FRAGMENTS)
        .map(|rect| format!("<rect{rect}/>"))
        .collect::<Vec<_>>()
        .join("|")
}

pub(super) fn assert_focus_outline(
    session: &mut HtmlInteractiveSession,
    id: &str,
) -> Result<(), String> {
    let input = box_for(session, id)?;
    let frame = session
        .latest_frame()
        .ok_or("missing focused input frame")?;
    let scroll_y = frame.scroll_y;
    let layout = session.layout().map_err(test_error)?;
    let outlines = rectangles(&layout.svg)
        .filter(|rect| rect.contains("fill=\"none\" stroke=\"#005fcc\"") && !rect.contains("rx="))
        .collect::<Vec<_>>();
    assert!(
        outlines
            .iter()
            .any(|rect| matches_focus_outline(rect, &input, scroll_y)),
        "{id} focus outline: {outlines:?}; nearby strokes: {:?}",
        nearby_strokes(&layout.svg, &input, scroll_y)
    );
    Ok(())
}

fn rectangles(svg: &str) -> impl Iterator<Item = &str> {
    svg.split("<rect ")
        .skip(1)
        .filter_map(|part| part.split_once("/>").map(|(rect, _)| rect))
}

fn nearby_strokes<'a>(svg: &'a str, input: &ElementBox, scroll_y: f32) -> Vec<&'a str> {
    rectangles(svg)
        .filter(|rect| {
            rect.contains("stroke=")
                && svg_number(rect, "x")
                    .is_some_and(|x| (x - input.x).abs() <= FOCUS_RECT_DIAGNOSTIC_DISTANCE)
                && svg_number(rect, "y").is_some_and(|y| {
                    (y - (input.y - scroll_y)).abs() <= FOCUS_RECT_DIAGNOSTIC_DISTANCE
                })
        })
        .collect()
}

fn matches_focus_outline(rect: &str, input: &ElementBox, scroll_y: f32) -> bool {
    let Some(width) = svg_number(rect, "stroke-width") else {
        return false;
    };
    width > 0.0
        && svg_number(rect, "x") == Some(input.x - width / 2.0)
        && svg_number(rect, "y") == Some(input.y - scroll_y - width / 2.0)
        && svg_number(rect, "width") == Some(input.width + width)
        && svg_number(rect, "height") == Some(input.height + width)
}

fn svg_number(rect: &str, name: &str) -> Option<f32> {
    rect.split_once(&format!("{name}=\""))?
        .1
        .split_once('"')?
        .0
        .parse()
        .ok()
}
