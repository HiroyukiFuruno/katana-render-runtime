use super::super::helpers::container_geometry;
use crate::renderer::backends::html_browser::HtmlBrowserViewport;
use crate::renderer::backends::html_document::HtmlDocumentNode;
use crate::renderer::backends::html_interactive::layout::HtmlLayoutRenderer;
use crate::renderer::backends::html_interactive::style::CssStyle;
use crate::renderer::backends::html_interactive::types::DetailsContext;
use std::collections::HashMap;

const TEST_VIEWPORT: HtmlBrowserViewport = HtmlBrowserViewport {
    width: 320,
    height: 240,
    device_scale_factor: 1.0,
};
const CONTAINER_WIDTH: f32 = 120.0;
const FIRST_MEASUREMENT: f32 = 18.0;
const SECOND_MEASUREMENT_ERROR: &str = "second measurement failed";

#[test]
fn measurement_provider_preserves_order_and_first_error() {
    let children = [
        HtmlDocumentNode::Text("first".to_owned()),
        HtmlDocumentNode::Text("second".to_owned()),
    ];
    let style = CssStyle::browser_default();
    let geometry = container_geometry(0.0, 0.0, CONTAINER_WIDTH, &style);
    let mut renderer = test_renderer();
    let mut observed = Vec::new();
    let result = {
        let mut measure = measurement_provider(&mut observed);
        renderer.render_multicolumn_children_with_measurement(
            &children,
            &geometry,
            &style,
            DetailsContext::NONE,
            &mut measure,
        )
    };

    assert_eq!(observed, vec!["first".to_owned(), "second".to_owned()]);
    assert_eq!(result, Err(SECOND_MEASUREMENT_ERROR.to_owned()));
}

fn test_renderer() -> HtmlLayoutRenderer {
    HtmlLayoutRenderer::new(TEST_VIEWPORT, 0.0, &HashMap::new(), None)
}

fn measurement_provider<'a>(
    observed: &'a mut Vec<String>,
) -> impl FnMut(
    &HtmlLayoutRenderer,
    &HtmlDocumentNode,
    f32,
    &CssStyle,
    DetailsContext,
) -> Result<f32, String>
+ 'a {
    move |_, child, _, _, _| {
        if let HtmlDocumentNode::Text(text) = child {
            observed.push(text.clone());
        }
        if observed.len() == 2 {
            Err(SECOND_MEASUREMENT_ERROR.to_owned())
        } else {
            Ok(FIRST_MEASUREMENT)
        }
    }
}
