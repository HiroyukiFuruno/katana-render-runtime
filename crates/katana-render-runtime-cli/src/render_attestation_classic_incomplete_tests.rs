use super::*;

#[test]
fn last_unfinished_script_and_non_string_request_field_are_rejected() -> anyhow::Result<()> {
    let value = request_json(false);
    let state = observe(|| {
        request(&value, CLASSIC_PROGRAM_COUNT);
        for name in [
            "mermaid-runtime.min.js",
            "mermaid.min.js",
            "mermaid-zenuml.min.js",
        ] {
            script(name, "program");
            complete();
        }
        script("render-mermaid.js", "program");
    })?;
    rejected(state, "evaluation incomplete")?;
    let mut value: serde_json::Value = serde_json::from_str(&value)?;
    value["theme"] = json!(false);
    let value = value.to_string();
    let state = observe(|| request(&value, CLASSIC_PROGRAM_COUNT))?;
    rejected(state, "field type differs: theme")
}

#[test]
fn request_event_with_incomplete_fields_is_rejected() -> anyhow::Result<()> {
    let mut state = CaptureState::new();
    state.event(super::super::protocol::EventFields {
        phase: Some("request".into()),
        ..Default::default()
    });
    rejected(state, "classic request fields differ")
}
