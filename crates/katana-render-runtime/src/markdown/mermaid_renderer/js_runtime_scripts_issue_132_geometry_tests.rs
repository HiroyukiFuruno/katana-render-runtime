use super::{
    DiagnosticOutput, DiagramColorPreset, Document, MERMAID_JS_CHECKSUM, MERMAID_JS_VERSION, Value,
    envelope_svg, fixture_mermaid_source, json, render_vendor_raw_and_processed_through_runtime,
    sequence_request, sequence_vendor_config, verify_render_context, verify_svg_root,
};

const ISSUE_132_OUTPUT_ENV: &str = "KRR_SEQUENCE_ISSUE_132_DIAGNOSTIC_OUTPUT";
const ISSUE_132_FIXTURE_MARKDOWN: &str = r#"# Issue 132 sequence geometry

~~~mermaid
sequenceDiagram
    participant User
    participant KatanA
    participant FileSystem
    User->>KatanA: Open file
    KatanA->>FileSystem: Read
    FileSystem-->>KatanA: Markdown text
    KatanA-->>User: Render preview
~~~
"#;
const ISSUE_132_ACTOR_LABELS: [&str; 3] = ["User", "KatanA", "FileSystem"];
const EXPECTED_MESSAGES: usize = 4;
const FIXTURE_LABEL: &str = "issue-132-sequence";

#[test]
fn issue_132_preserves_vendor_sequence_geometry() -> Result<(), String> {
    let output = DiagnosticOutput::new(ISSUE_132_OUTPUT_ENV)?;
    let source = fixture_mermaid_source(ISSUE_132_FIXTURE_MARKDOWN)?;
    let request = sequence_request(&source, DiagramColorPreset::dark());
    let config = sequence_vendor_config(&request);
    let envelope = render_vendor_raw_and_processed_through_runtime(
        &request,
        &config,
        &ISSUE_132_ACTOR_LABELS,
    )?;
    verify_render_context(FIXTURE_LABEL, &source, &request, &config, &envelope)?;
    let record = sequence_geometry_record(source, &envelope)?;
    output.write(&serde_json::to_vec_pretty(&record).map_err(|error| error.to_string())?)
}

fn sequence_geometry_record(source: String, envelope: &Value) -> Result<Value, String> {
    let raw = envelope_svg(envelope, "raw")?;
    let normalized = envelope_svg(envelope, "processed")?;
    verify_svg_root(FIXTURE_LABEL, "raw", raw)?;
    verify_svg_root(FIXTURE_LABEL, "processed", normalized)?;
    assert_eq!(
        raw.matches("class=\"messageText\"").count(),
        EXPECTED_MESSAGES
    );
    let raw_geometry = svg_geometry_summary(raw)?;
    let normalized_geometry = svg_geometry_summary(normalized)?;
    assert!(raw_geometry["shapeCount"].as_u64().unwrap_or(0) > 0);
    assert_eq!(raw_geometry, normalized_geometry);
    Ok(json!({
        "schema": "krr-mermaid-sequence-issue-132-diagnostic-v1",
        "formalAcceptance": false,
        "vendor": {"version": MERMAID_JS_VERSION, "sha256": MERMAID_JS_CHECKSUM},
        "source": source,
        "rawVendorSvg": raw,
        "normalizedSvg": normalized,
        "rawGeometry": raw_geometry,
        "normalizedGeometry": normalized_geometry,
    }))
}

fn svg_geometry_summary(svg: &str) -> Result<Value, String> {
    let document = Document::parse(svg).map_err(|error| format!("SVG geometry parse: {error}"))?;
    let root = document.root_element();
    let mut shape_count = 0_u64;
    for node in document.descendants().filter(|node| node.is_element()) {
        if node.tag_name().name() != "svg" {
            shape_count += 1;
        }
    }
    Ok(json!({
        "width": root.attribute("width"),
        "height": root.attribute("height"),
        "viewBox": root.attribute("viewBox"),
        "shapeCount": shape_count,
        "messages": message_positions(&document),
    }))
}

fn message_positions(document: &Document<'_>) -> Vec<Value> {
    document
        .descendants()
        .filter(|node| {
            node.attribute("class").is_some_and(|classes| {
                classes
                    .split_ascii_whitespace()
                    .any(|class| class == "messageText" || class.starts_with("messageLine"))
            })
        })
        .map(|node| ["x", "y", "x1", "y1", "x2", "y2"].map(|name| node.attribute(name)))
        .map(|coordinates| json!(coordinates))
        .collect()
}
