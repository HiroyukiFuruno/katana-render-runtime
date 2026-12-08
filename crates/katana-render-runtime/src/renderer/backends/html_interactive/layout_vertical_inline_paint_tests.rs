use super::{HtmlLayoutRenderer, leave_fragment};
use crate::renderer::backends::html_browser::HtmlBrowserViewport;
use std::collections::HashMap;

#[test]
fn missing_fragment_box_index_still_releases_its_owner() {
    let viewport = HtmlBrowserViewport {
        width: 10,
        height: 10,
        device_scale_factor: 1.0,
    };
    let mut renderer = HtmlLayoutRenderer::new(viewport, 0.0, &HashMap::new(), None);
    let owner = 1;
    renderer.ownership.inline_fragment_owners.push(owner);
    leave_fragment(&mut renderer, owner, None, (0.0, 0.0));
    assert!(renderer.ownership.inline_fragment_owners.is_empty());
}
