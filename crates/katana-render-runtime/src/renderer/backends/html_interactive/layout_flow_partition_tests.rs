use super::super::HtmlInteractiveSession;
use super::super::tests::test_error;
use super::super::types::ElementBox;
use crate::renderer::backends::html_browser::{HtmlBrowserSource, HtmlBrowserViewport};

const VIEWPORT_WIDTH: u32 = 480;
const VIEWPORT_HEIGHT: u32 = 160;
const CARD_WIDTH: f32 = 100.0;
const CARD_HEIGHT: f32 = 24.0;
const GRID_CARD_IDS: [&str; 4] = ["one", "two", "three", "four"];
const GRID_CARD_XS: [f32; 4] = [0.0, 100.0, 200.0, 300.0];

#[test]
fn grid_formatting_whitespace_does_not_consume_card_tracks() -> Result<(), String> {
    let mut session = start(GRID_HTML)?;
    for (id, expected_x) in GRID_CARD_IDS.into_iter().zip(GRID_CARD_XS) {
        assert_card_box(&mut session, id, expected_x, 0.0)?;
    }
    Ok(())
}

#[test]
fn flex_keeps_a_nonempty_text_node() -> Result<(), String> {
    let mut session = start(
        r#"<style>html,body{margin:0}#flex{display:flex;width:200px}</style><div id="flex">lead<div id="card" style="width:20px;height:20px;background:#ef4444"></div></div>"#,
    )?;
    let layout = session.layout().map_err(test_error)?;
    assert!(layout.svg.contains(">lead<"), "{}", layout.svg);
    let card = box_for(&mut session, "card")?;
    assert!(card.x > 0.0, "nonempty text did not occupy flex space");
    assert_eq!(card.y, 0.0);
    Ok(())
}

#[test]
fn ordinary_block_newlines_keep_the_existing_child_position() -> Result<(), String> {
    let mut formatted = start(
        r#"<style>html,body{margin:0}</style><div id="block">
  <div id="card" style="width:20px;height:20px;background:#ef4444"></div>
</div>"#,
    )?;
    let mut compact = start(
        r#"<style>html,body{margin:0}</style><div id="block"><div id="card" style="width:20px;height:20px;background:#ef4444"></div></div>"#,
    )?;
    let formatted_card = box_for(&mut formatted, "card")?;
    let compact_card = box_for(&mut compact, "card")?;
    assert_eq!(card_geometry(&formatted_card), card_geometry(&compact_card));
    Ok(())
}

fn start(html: &str) -> Result<HtmlInteractiveSession, String> {
    let source =
        HtmlBrowserSource::new(html, "https://example.test/flow-partition").map_err(test_error)?;
    let viewport =
        HtmlBrowserViewport::new(VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0).map_err(test_error)?;
    HtmlInteractiveSession::start(source, viewport).map_err(test_error)
}

fn assert_card_box(
    session: &mut HtmlInteractiveSession,
    id: &str,
    expected_x: f32,
    expected_y: f32,
) -> Result<(), String> {
    let card = box_for(session, id)?;
    assert_eq!(
        (card.x, card.y, card.width, card.height),
        (expected_x, expected_y, CARD_WIDTH, CARD_HEIGHT),
        "card={id}"
    );
    Ok(())
}

fn box_for(session: &mut HtmlInteractiveSession, id: &str) -> Result<ElementBox, String> {
    let node_id = session.runtime.node_for_element_id(id).ok_or(id)?.0;
    session
        .element_boxes
        .iter()
        .find(|element| element.node_id == node_id)
        .cloned()
        .ok_or(format!("missing element box: {id}"))
}

fn card_geometry(card: &ElementBox) -> (f32, f32, f32, f32) {
    (card.x, card.y, card.width, card.height)
}

const GRID_HTML: &str = r#"<style>html,body{margin:0}.grid{display:grid;grid-template-columns:repeat(4,1fr);width:400px}.card{height:24px}</style>
<div class="grid">
  <div id="one" class="card" style="background:#ef4444"></div>
  <div id="two" class="card" style="background:#3b82f6"></div>
  <div id="three" class="card" style="background:#22c55e"></div>
  <div id="four" class="card" style="background:#f59e0b"></div>
</div>"#;
