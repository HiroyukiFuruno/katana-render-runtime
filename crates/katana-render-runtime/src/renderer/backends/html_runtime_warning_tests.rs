use super::{
    html_browser::HtmlBrowserSource, html_diagnostic_test_support::EventCapture,
    html_runtime::StaticHtmlRuntime,
};
use std::{collections::BTreeMap, fmt::Debug};
use tracing::{
    Level, Metadata,
    field::{Field, Visit},
};

#[derive(Default)]
struct DiagnosticFields(BTreeMap<String, String>);

impl Visit for DiagnosticFields {
    fn record_str(&mut self, field: &Field, value: &str) {
        self.0.insert(field.name().to_owned(), value.to_owned());
    }

    fn record_debug(&mut self, field: &Field, value: &dyn Debug) {
        self.record_str(field, &format!("{value:?}"));
    }
}

type Diagnostics = EventCapture<DiagnosticFields>;

fn captures_diagnostics(metadata: &Metadata<'_>) -> bool {
    metadata.is_event() && matches!(*metadata.level(), Level::WARN | Level::ERROR)
}

fn contains_diagnostic(
    events: &[DiagnosticFields],
    identity: (&str, &str),
    field: (&str, &str),
) -> bool {
    events.iter().any(|event| {
        event
            .0
            .get(identity.0)
            .is_some_and(|value| value == identity.1)
            && event
                .0
                .get(field.0)
                .is_some_and(|value| value.contains(field.1))
    })
}

#[test]
fn resource_and_script_failures_report_diagnostics_and_continue_loading() -> Result<(), String> {
    let source = HtmlBrowserSource::new(
        r#"<link rel="stylesheet" href="data:text/css,%FF"><iframe src="data:text/html,%FF"></iframe><p id="status"></p><script>throw new Error('script diagnostic');</script><script>document.getElementById('status').textContent='continued';</script>"#,
        "https://example.test/index.html",
    ).map_err(|error| error.to_string())?;
    let events = Diagnostics::new(captures_diagnostics, true);
    let session = tracing::subscriber::with_default(events.clone(), || {
        StaticHtmlRuntime.start_interactive(&source)
    })
    .map_err(|error| error.to_string())?;
    let snapshot = session.snapshot().map_err(|error| error.to_string())?;
    assert!(snapshot.contains(r#"<p id="status">continued</p>"#));
    let captured = events.events.lock().map_err(|error| error.to_string())?;
    assert_loading_diagnostics(&captured);
    Ok(())
}

fn assert_loading_diagnostics(captured: &[DiagnosticFields]) {
    assert!(contains_diagnostic(
        captured,
        ("operation", "load_subresource"),
        ("resource", "data:text/css,%FF")
    ));
    assert!(contains_diagnostic(
        captured,
        ("operation", "load_iframe"),
        ("resource", "data:text/html,%FF")
    ));
    assert!(contains_diagnostic(
        captured,
        ("script", "inline-script[0]"),
        ("error", "script diagnostic")
    ));
}
