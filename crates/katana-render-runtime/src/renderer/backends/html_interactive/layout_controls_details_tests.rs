use super::details_height;
use crate::renderer::backends::html_browser::{
    HtmlBrowserInput, HtmlBrowserSource, HtmlBrowserViewport,
};
use crate::renderer::backends::html_interactive::{
    HtmlInteractiveSession, style::CssStyle, types::ElementBox,
};

const VIEWPORT_WIDTH: u32 = 320;
const VIEWPORT_HEIGHT: u32 = 80;
const SCROLL_TO_END: f32 = 1_000_000.0;
const THIN_TOP_BORDER: f32 = 1.0;
const THICK_TOP_BORDER: f32 = 9.0;
const BOTTOM_BORDER: f32 = 5.0;
const BOTTOM_PADDING: f32 = 13.0;
const DOCUMENT: &str = r#"<style>
html,body{margin:0}details{border-style:solid;border-top-width:1px;border-right-width:3px;border-bottom-width:5px;border-left-width:7px;padding-top:11px;padding-bottom:13px}#thick{border-top-width:9px}#after{height:160px}
</style><details id=thin><summary>thin</summary><p>hidden</p></details><details id=thick><summary>thick</summary><p>hidden</p></details><details id=open open><summary>open</summary><p>shown</p></details><div id=after>after</div>"#;

#[test]
fn details_height_does_not_readd_the_leading_border() {
    let mut style = CssStyle::browser_default();
    style.apply("border-top", "9px solid #000");
    style.apply("border-bottom", "5px solid #000");
    style.apply("padding-bottom", "13px");
    let start = 100.0;
    let child_bottom = start + THICK_TOP_BORDER + 11.0 + 22.0;

    assert_eq!(
        details_height(child_bottom, start, &style),
        child_bottom - start + BOTTOM_PADDING + BOTTOM_BORDER
    );
}

#[test]
fn details_preserve_border_delta_sibling_flow_and_scroll_extent() -> Result<(), String> {
    let mut session = start()?;
    let thin = element_box(&mut session, "thin")?;
    let thick = element_box(&mut session, "thick")?;
    let open = element_box(&mut session, "open")?;
    let after = element_box(&mut session, "after")?;

    assert_eq!(
        thick.height - thin.height,
        THICK_TOP_BORDER - THIN_TOP_BORDER
    );
    assert!(
        open.height > thin.height,
        "open details lost its visible child"
    );
    assert_eq!(after.y, open.y + open.height);
    assert_scroll_extent(&mut session, &after)?;
    Ok(())
}

fn start() -> Result<HtmlInteractiveSession, String> {
    let source = HtmlBrowserSource::new(DOCUMENT, "https://example.test/details.html")
        .map_err(|error| error.to_string())?;
    let viewport = HtmlBrowserViewport::new(VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0)
        .map_err(|error| error.to_string())?;
    HtmlInteractiveSession::start(source, viewport).map_err(|error| error.to_string())
}

fn element_box(session: &mut HtmlInteractiveSession, id: &str) -> Result<ElementBox, String> {
    let node_id = session.runtime.node_for_element_id(id).ok_or(id)?.0;
    session
        .element_boxes
        .iter()
        .find(|element| element.node_id == node_id)
        .cloned()
        .ok_or_else(|| format!("missing {id} layout box"))
}

fn assert_scroll_extent(
    session: &mut HtmlInteractiveSession,
    after: &ElementBox,
) -> Result<(), String> {
    let frame = session.latest_frame().ok_or("missing details frame")?;
    assert!(frame.content_height >= after.y + after.height);
    session
        .dispatch_input(HtmlBrowserInput::Scroll {
            delta_x: 0.0,
            delta_y: SCROLL_TO_END,
        })
        .map_err(|error| error.to_string())?;
    let scrolled = session
        .latest_frame()
        .ok_or("missing scrolled details frame")?;
    let maximum = (scrolled.content_height - VIEWPORT_HEIGHT as f32).max(0.0);
    assert_eq!(scrolled.scroll_y, maximum);
    Ok(())
}
