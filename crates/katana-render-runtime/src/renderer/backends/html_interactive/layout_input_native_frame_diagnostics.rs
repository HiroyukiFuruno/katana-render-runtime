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
const NATIVE_FOCUS_OUTLINE_WIDTH: f32 = 1.0;
pub(super) const NATIVE_FRAME_SAMPLE_OFFSET: u32 = 9;

pub(super) fn native_frame_diagnostic(
    session: &mut HtmlInteractiveSession,
    element: &ElementBox,
) -> String {
    let layout = crate::test_verdict::must(session.layout(), "input fixture layout succeeds");
    let native = native_outer_rect(&layout.svg).unwrap_or("missing");
    format!(
        "element=({}, {}, {}, {}), native_outer={native}",
        element.x, element.y, element.width, element.height
    )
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
) -> String {
    let snapshot = crate::test_verdict::must(
        session.runtime.snapshot(),
        "input fixture snapshot succeeds",
    );
    let projection =
        crate::test_verdict::must(session.project_nodes(), "input fixture projection succeeds");
    let sidecar = projection
        .input_author_frame_sources
        .get(&node_id)
        .map_or("missing", String::as_str);
    let layout = crate::test_verdict::must(session.layout(), "input fixture layout succeeds");
    let fragments = control_svg_fragments(&layout.svg, element);
    let element_markup = snapshot_element(&snapshot, id);
    format!(
        "node_id={node_id}, sidecar={sidecar:?}, markup={element_markup}, element=({}, {}, {}, {}), svg={fragments}",
        element.x, element.y, element.width, element.height,
    )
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
    let half = NATIVE_FOCUS_OUTLINE_WIDTH / 2.0;
    let (x, y) = (input.x - half, input.y - scroll_y - half);
    let width = input.width + NATIVE_FOCUS_OUTLINE_WIDTH;
    let height = input.height + NATIVE_FOCUS_OUTLINE_WIDTH;
    let expected = format!(
        r##"<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="none" stroke="#005fcc" stroke-width="{NATIVE_FOCUS_OUTLINE_WIDTH}"/>"##,
    );
    assert!(
        layout.svg.contains(&expected),
        "{id} focus outline: {expected}"
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::super::start;
    use super::{assert_dynamic_input_frame, box_for, snapshot_element, visible_sample_y};

    #[test]
    fn input_frame_diagnostics_reject_missing_projection_and_offscreen_samples()
    -> Result<(), String> {
        let mut session = start()?;
        let mut input = box_for(&mut session, "native-top")?;
        let frame = session.latest_frame().ok_or("missing input frame")?;
        input.y = frame.scroll_y + frame.viewport.height as f32;
        let sample = visible_sample_y(frame, &input, "native-top");
        assert!(sample.is_err_and(|reason| reason.contains("sample outside viewport")));

        let projection = assert_dynamic_input_frame("<svg/>", "missing control");
        assert!(projection.is_err_and(|reason| {
            reason.contains("outer=false, border=false") && reason.contains("missing control")
        }));
        assert_eq!(snapshot_element("<main></main>", "native-top"), "missing");
        Ok(())
    }
    #[test]
    fn malformed_native_rect_and_snapshot_are_reported_as_missing() {
        assert_eq!(super::native_outer_rect("<svg/>"), None);
        assert_eq!(super::native_outer_rect("fill=\"#767676\"/>"), None);
        assert_eq!(
            snapshot_element("id=\"native-top\"", "native-top"),
            "missing"
        );
        assert_eq!(
            snapshot_element("<input id=\"native-top\"", "native-top"),
            "missing"
        );
    }
}
