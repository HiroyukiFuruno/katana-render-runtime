use super::{html_browser::HtmlBrowserSource, html_runtime::StaticHtmlRuntime};
use std::{
    collections::BTreeMap,
    fmt::Debug,
    sync::{Arc, Mutex},
};
use tracing::{
    Event, Level, Metadata, Subscriber,
    field::{Field, Visit},
    span::{Attributes, Id, Record},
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

#[derive(Default)]
struct Diagnostics(Mutex<Vec<DiagnosticFields>>);

impl Subscriber for Diagnostics {
    fn enabled(&self, metadata: &Metadata<'_>) -> bool {
        metadata.is_event() && matches!(*metadata.level(), Level::WARN | Level::ERROR)
    }

    fn new_span(&self, _: &Attributes<'_>) -> Id {
        Id::from_u64(1)
    }
    fn record(&self, _: &Id, _: &Record<'_>) {}
    fn record_follows_from(&self, _: &Id, _: &Id) {}
    fn enter(&self, _: &Id) {}
    fn exit(&self, _: &Id) {}

    fn event(&self, event: &Event<'_>) {
        let mut fields = DiagnosticFields::default();
        event.record(&mut fields);
        assert!(
            self.0
                .lock()
                .map(|mut captured| captured.push(fields))
                .is_ok()
        );
    }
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
    let events = Arc::new(Diagnostics::default());
    let session = tracing::subscriber::with_default(events.clone(), || {
        StaticHtmlRuntime.start_interactive(&source)
    })
    .map_err(|error| error.to_string())?;
    let snapshot = session.snapshot().map_err(|error| error.to_string())?;
    assert!(snapshot.contains(r#"<p id="status">continued</p>"#));
    let captured = events.0.lock().map_err(|error| error.to_string())?;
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
