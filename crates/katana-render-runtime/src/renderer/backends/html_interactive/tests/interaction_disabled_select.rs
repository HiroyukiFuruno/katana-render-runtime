use super::super::super::HtmlInteractiveSession;
use super::super::support::{TestResult, click_element, element_box, start, to_string};
use crate::renderer::backends::html_browser::HtmlBrowserInput;

#[test]
fn disabled_select_onclick_has_no_pointer_target_but_enabled_select_remains_clickable() -> TestResult
{
    let mut session = start(DISABLED_SELECT_DOCUMENT)?;

    click_element(&mut session, "enabled")?;
    click_disabled_select(&mut session)?;
    assert_unchanged_after_disabled_click(&session)
}

const DISABLED_SELECT_DOCUMENT: &str = r#"<select id=enabled onclick="document.getElementById('state').textContent='enabled'"><option>Enabled</option></select><select id=disabled disabled onclick="document.getElementById('state').textContent='disabled'"><option>Disabled</option></select><p id=state>idle</p>"#;

fn click_disabled_select(session: &mut HtmlInteractiveSession) -> TestResult {
    let disabled = element_box(session, "disabled")?;
    assert!(
        session
            .hit_targets
            .iter()
            .all(|target| target.node_id != disabled.node_id)
    );
    for input in [
        HtmlBrowserInput::PointerDown {
            x: disabled.x + 1.0,
            y: disabled.y + 1.0,
            button: 0,
        },
        HtmlBrowserInput::PointerUp {
            x: disabled.x + 1.0,
            y: disabled.y + 1.0,
            button: 0,
        },
    ] {
        session.dispatch_input(input).map_err(to_string)?;
    }
    Ok(())
}

fn assert_unchanged_after_disabled_click(session: &HtmlInteractiveSession) -> TestResult {
    let snapshot = session.runtime.snapshot().map_err(to_string)?;
    assert!(snapshot.contains(">enabled</p>"), "{snapshot}");
    assert!(!snapshot.contains(">disabled</p>"), "{snapshot}");
    Ok(())
}
