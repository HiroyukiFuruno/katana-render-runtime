use crate::renderer::backends::html_browser::{
    HtmlBrowserFrame, HtmlBrowserInput, HtmlBrowserSource, HtmlBrowserViewport,
};
use crate::renderer::backends::html_interactive::{
    HtmlInteractiveSession,
    types::{ElementBox, HitTarget},
};

const VIEWPORT_WIDTH: u32 = 1280;
const VIEWPORT_HEIGHT: u32 = 900;
const RGBA_CHANNEL_COUNT: usize = 4;
const LEFT_MOUSE_BUTTON: u8 = 0;

pub(super) fn start(display: &str) -> HtmlInteractiveSession {
    let html = format!(
        "<style>html,body{{margin:0}}.app{{display:{display};align-items:flex-start;grid-template-columns:232px 1fr}}.sidebar{{width:232px;flex-shrink:0;height:900px;position:sticky;top:0;background:#0f172a;transform:rotate(10deg)}}.sidebar button{{display:block;margin:20px;width:100px;height:40px}}.main{{height:3600px}}.marker{{height:20px;width:20px}}.red{{background:#f00}}.green{{background:#008000}}.blue{{background:#00f}}.spacer-a{{height:700px}}.spacer-b{{height:1778px}}</style><div class=app><aside id=sticky class=sidebar><button id=sticky-child>child</button></aside><main class=main><div class='marker red'></div><div class=spacer-a></div><div class='marker green'></div><div class=spacer-b></div><div class='marker blue'></div></main></div><script>document.getElementById('sticky').addEventListener('click',function(){{this.setAttribute('id','sticky-root-clicked')}});document.getElementById('sticky-child').addEventListener('click',function(){{this.setAttribute('id','sticky-child-clicked')}});</script>"
    );
    start_session(html, "https://example.test/taffy-flow-sticky.html")
}

pub(super) fn start_long_sticky(display: &str, sticky_rule: &str) -> HtmlInteractiveSession {
    let html = format!(
        "<style>html,body{{margin:0}}.app{{display:{display};align-items:flex-start;grid-template-columns:232px 1fr}}.sidebar{{width:232px;flex-shrink:0;position:sticky;background:#0f172a;{sticky_rule}}}.sidebar button{{display:block;margin:20px;width:100px;height:40px}}.main{{height:1800px}}</style><div class=app><aside id=sticky class=sidebar><button id=sticky-child>child</button></aside><main class=main></main></div><script>document.getElementById('sticky').addEventListener('click',function(){{this.setAttribute('id','sticky-root-clicked')}});document.getElementById('sticky-child').addEventListener('click',function(){{this.setAttribute('id','sticky-child-clicked')}});</script>"
    );
    start_session(html, "https://example.test/long-sticky.html")
}

fn start_session(html: String, origin: &str) -> HtmlInteractiveSession {
    let source = crate::test_verdict::must(
        HtmlBrowserSource::new(html, origin),
        "valid sticky fixture source",
    );
    let viewport = crate::test_verdict::must(
        HtmlBrowserViewport::new(VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0),
        "valid sticky fixture viewport",
    );
    crate::test_verdict::must(
        HtmlInteractiveSession::start(source, viewport),
        "sticky fixture starts",
    )
}

pub(super) fn scroll_to(session: &mut HtmlInteractiveSession, delta_y: f32) {
    crate::test_verdict::must(
        session.dispatch_input(HtmlBrowserInput::Scroll {
            delta_x: 0.0,
            delta_y,
        }),
        "sticky fixture scroll succeeds",
    );
}

pub(super) fn click(session: &mut HtmlInteractiveSession, id: &str) -> Result<(), String> {
    let target = hit_target(session, id)?;
    let x = target.x + target.width / 2.0;
    let y = target.y + target.height / 2.0 - session.scroll_geometry.scroll_y;
    for input in [
        HtmlBrowserInput::PointerDown {
            x,
            y,
            button: LEFT_MOUSE_BUTTON,
        },
        HtmlBrowserInput::PointerUp {
            x,
            y,
            button: LEFT_MOUSE_BUTTON,
        },
    ] {
        crate::test_verdict::must(
            session.dispatch_input(input),
            "sticky fixture pointer input succeeds",
        );
    }
    Ok(())
}

pub(super) fn element_box(
    session: &mut HtmlInteractiveSession,
    id: &str,
) -> Result<ElementBox, String> {
    let node_id = session.runtime.node_for_element_id(id).ok_or(id)?.0;
    session
        .element_boxes
        .iter()
        .find(|element| element.node_id == node_id)
        .cloned()
        .ok_or_else(|| format!("missing sticky ElementBox: {id}"))
}

pub(super) fn hit_target(
    session: &mut HtmlInteractiveSession,
    id: &str,
) -> Result<HitTarget, String> {
    let node_id = session.runtime.node_for_element_id(id).ok_or(id)?.0;
    session
        .hit_targets
        .iter()
        .find(|target| target.node_id == node_id)
        .cloned()
        .ok_or_else(|| format!("missing sticky HitTarget: {id}"))
}

pub(super) fn assert_box_matches_target(
    element: &ElementBox,
    target: &HitTarget,
    display: &str,
    kind: &str,
) {
    assert_eq!(
        (element.x, element.y, element.width, element.height),
        (target.x, target.y, target.width, target.height),
        "{display} sticky {kind} ElementBox and HitTarget diverged"
    );
}

pub(super) fn frame(session: &HtmlInteractiveSession) -> Result<&HtmlBrowserFrame, String> {
    session
        .latest_frame()
        .ok_or("missing sticky frame".to_owned())
}

pub(super) fn pixel(
    frame: &HtmlBrowserFrame,
    x: usize,
    y: usize,
) -> Result<[u8; RGBA_CHANNEL_COUNT], String> {
    let start = (y * frame.viewport.width as usize + x) * RGBA_CHANNEL_COUNT;
    frame
        .pixels
        .get(start..start + RGBA_CHANNEL_COUNT)
        .and_then(|pixel| pixel.try_into().ok())
        .ok_or_else(|| format!("missing pixel at ({x}, {y})"))
}

#[cfg(test)]
mod tests {
    use super::{element_box, frame, hit_target, pixel, start_session};

    #[test]
    fn sticky_helpers_report_missing_targets_boxes_and_pixels() -> Result<(), String> {
        let html = "<div id=hidden style='display:none'></div><div id=plain>plain</div>";
        let mut session = start_session(html.to_string(), "https://example.test/");
        assert!(
            element_box(&mut session, "hidden")
                .is_err_and(|error| error.contains("missing sticky ElementBox"))
        );
        assert!(
            hit_target(&mut session, "plain")
                .is_err_and(|error| error.contains("missing sticky HitTarget"))
        );
        assert!(element_box(&mut session, "absent").is_err());
        assert!(hit_target(&mut session, "absent").is_err());
        let frame = frame(&session)?;
        assert!(pixel(frame, 0, frame.viewport.height as usize).is_err());
        Ok(())
    }
}
