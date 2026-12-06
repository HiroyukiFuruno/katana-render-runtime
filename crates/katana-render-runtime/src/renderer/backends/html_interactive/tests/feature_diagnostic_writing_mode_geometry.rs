use super::{FeatureRequest, TestResult, json, to_string, validate_feature_source_pin};
use crate::renderer::backends::html_interactive::HtmlInteractiveSession;
use std::{collections::BTreeMap, fs::OpenOptions, io::Write};

#[test]
fn writes_writing_mode_geometry() -> TestResult {
    let Some(request) = FeatureRequest::read()? else {
        return Ok(());
    };
    let root = std::env::var("KRR_HTML_WRITING_MODE_ROOT_ID").map_err(to_string)?;
    let ids: Vec<String> =
        serde_json::from_str(&std::env::var("KRR_HTML_WRITING_MODE_IDS").map_err(to_string)?)
            .map_err(to_string)?;
    let (mut session, _, _) = request.session()?;
    let geometry = observe(&mut session, &root, &ids)?;
    validate_feature_source_pin(&request)?;
    let report = json!({
        "schema": "krr-html-writing-mode-geometry-v1",
        "sourceSha256": &request.source_sha256,
        "binarySha256": &request.binary_sha,
        "executionNonce": &request.nonce,
        "viewport": {"width": request.width, "height": request.height, "scale": 1},
        "root": geometry.0,
        "elements": geometry.1,
    });
    persist(&request, &report)
}

fn persist(request: &FeatureRequest, report: &serde_json::Value) -> TestResult {
    let bytes = serde_json::to_vec_pretty(report).map_err(to_string)?;
    OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&request.output)
        .and_then(|mut file| file.write_all(&bytes))
        .map_err(to_string)
}

fn observe(
    session: &mut HtmlInteractiveSession,
    root: &str,
    ids: &[String],
) -> TestResult<(serde_json::Value, BTreeMap<String, serde_json::Value>)> {
    if root.is_empty() || ids.is_empty() {
        return Err("root and element IDs must be nonempty".into());
    }
    let root_geometry = element_geometry(session, root)?;
    let mut elements = BTreeMap::new();
    for id in ids {
        if id.is_empty() || id == root || elements.contains_key(id) {
            return Err("element IDs must be nonempty and unique".into());
        }
        elements.insert(id.clone(), element_geometry(session, id)?);
    }
    Ok((root_geometry, elements))
}

fn element_geometry(
    session: &mut HtmlInteractiveSession,
    id: &str,
) -> TestResult<serde_json::Value> {
    let node_id = session
        .runtime
        .node_for_element_id(id)
        .ok_or_else(|| format!("missing {id} node"))?
        .0;
    let item = session
        .element_boxes
        .iter()
        .find(|item| item.node_id == node_id)
        .ok_or_else(|| format!("missing {id} geometry"))?;
    if ![item.x, item.y, item.width, item.height]
        .into_iter()
        .all(f32::is_finite)
    {
        return Err(format!("nonfinite geometry for {id}"));
    }
    Ok(json!({"x": item.x, "y": item.y, "width": item.width, "height": item.height}))
}

#[test]
fn observes_real_element_geometry_and_rejects_duplicate_ids() -> TestResult {
    let mut session = super::super::support::start(
        "<div id=root><span id=one>日</span><span id=two>本</span></div>",
    )?;
    let ids = vec!["one".to_owned(), "two".to_owned()];
    let (root, elements) = observe(&mut session, "root", &ids)?;
    assert!(root["width"].as_f64().is_some_and(|value| value > 0.0));
    assert!(elements["two"]["x"].as_f64() > elements["one"]["x"].as_f64());
    assert!(observe(&mut session, "root", &[ids[0].clone(), ids[0].clone()]).is_err());
    Ok(())
}
