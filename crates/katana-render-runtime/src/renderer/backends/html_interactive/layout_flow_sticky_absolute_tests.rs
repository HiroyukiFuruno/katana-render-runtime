use crate::renderer::backends::html_browser::{
    HtmlBrowserInput, HtmlBrowserSource, HtmlBrowserViewport,
};
use crate::renderer::backends::html_interactive::{
    HtmlInteractiveSession,
    types::{ElementBox, HitTarget},
};

const VIEWPORT_WIDTH: u32 = 1280;
const VIEWPORT_HEIGHT: u32 = 900;
const SCROLL_Y: f32 = 900.0;
const STATIC_EXTENT: f32 = 2200.0;

#[test]
fn sticky_absolute_child_uses_static_extent_after_scroll() -> Result<(), String> {
    for display in ["flex", "grid"] {
        let mut session = start(display)?;
        assert_eq!(
            content_height(&session)?,
            STATIC_EXTENT,
            "{display} initial extent"
        );
        scroll(&mut session)?;
        assert_eq!(
            content_height(&session)?,
            STATIC_EXTENT,
            "{display} scrolled extent"
        );
        assert_root_and_absolute_child(&mut session, display)?;
        click_root(&mut session)?;
        assert!(
            session
                .runtime
                .node_for_element_id("sticky-root-clicked")
                .is_some()
        );
    }
    Ok(())
}

fn start(display: &str) -> Result<HtmlInteractiveSession, String> {
    let html = format!(
        "<style>html,body{{margin:0}}.app{{display:{display};align-items:flex-start;grid-template-columns:232px 1fr}}#sticky{{width:232px;height:100px;position:sticky;top:0;background:#0f172a}}#absolute{{position:absolute;top:1200px;width:100px;height:1000px;background:#f00}}.main{{height:1800px}}</style><div class=app><aside id=sticky><button id=absolute>child</button></aside><main class=main></main></div><script>document.getElementById('sticky').addEventListener('click',function(){{this.setAttribute('id','sticky-root-clicked')}});</script>"
    );
    let source = HtmlBrowserSource::new(html, "https://example.test/sticky-absolute.html")
        .map_err(|error| error.to_string())?;
    let viewport = HtmlBrowserViewport::new(VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0)
        .map_err(|error| error.to_string())?;
    HtmlInteractiveSession::start(source, viewport).map_err(|error| error.to_string())
}

fn scroll(session: &mut HtmlInteractiveSession) -> Result<(), String> {
    session
        .dispatch_input(HtmlBrowserInput::Scroll {
            delta_x: 0.0,
            delta_y: SCROLL_Y,
        })
        .map_err(|error| error.to_string())
}

fn content_height(session: &HtmlInteractiveSession) -> Result<f32, String> {
    session
        .latest_frame()
        .map(|frame| frame.content_height)
        .ok_or("missing sticky frame".to_owned())
}

fn assert_root_and_absolute_child(
    session: &mut HtmlInteractiveSession,
    display: &str,
) -> Result<(), String> {
    let root = element_box(session, "sticky")?;
    let child = element_box(session, "absolute")?;
    assert_eq!(root.y, SCROLL_Y, "{display} sticky root paint position");
    assert_eq!(child.y, 2100.0, "{display} absolute child paint position");
    assert_target_matches(&root, &hit_target(session, "sticky")?, display, "root");
    assert_target_matches(&child, &hit_target(session, "absolute")?, display, "child");
    Ok(())
}

fn click_root(session: &mut HtmlInteractiveSession) -> Result<(), String> {
    let target = hit_target(session, "sticky")?;
    let x = target.x + 1.0;
    let y = target.y + 1.0 - session.scroll_geometry.scroll_y;
    for input in [
        HtmlBrowserInput::PointerDown { x, y, button: 0 },
        HtmlBrowserInput::PointerUp { x, y, button: 0 },
    ] {
        session
            .dispatch_input(input)
            .map_err(|error| error.to_string())?;
    }
    Ok(())
}

fn element_box(session: &mut HtmlInteractiveSession, id: &str) -> Result<ElementBox, String> {
    let node_id = session.runtime.node_for_element_id(id).ok_or(id)?.0;
    session
        .element_boxes
        .iter()
        .find(|element| element.node_id == node_id)
        .cloned()
        .ok_or_else(|| format!("missing ElementBox: {id}"))
}

fn hit_target(session: &mut HtmlInteractiveSession, id: &str) -> Result<HitTarget, String> {
    let node_id = session.runtime.node_for_element_id(id).ok_or(id)?.0;
    session
        .hit_targets
        .iter()
        .find(|target| target.node_id == node_id)
        .cloned()
        .ok_or_else(|| format!("missing HitTarget: {id}"))
}

fn assert_target_matches(element: &ElementBox, target: &HitTarget, display: &str, kind: &str) {
    assert_eq!(
        (element.x, element.y, element.width, element.height),
        (target.x, target.y, target.width, target.height),
        "{display} sticky {kind} target diverged"
    );
}
