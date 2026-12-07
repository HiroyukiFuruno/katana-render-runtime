use super::*;
use std::fmt::Debug;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::sync::Arc;
use tracing::field::Field;

#[derive(Default)]
struct TestFields;

impl Visit for TestFields {
    fn record_debug(&mut self, _: &Field, _: &dyn Debug) {}
}

fn accepts_all(_: &Metadata<'_>) -> bool {
    true
}

fn poison<V>(capture: &Arc<EventCapture<V>>)
where
    V: Visit + Default + Send + 'static,
{
    let capture = Arc::clone(capture);
    let handle = std::thread::Builder::new()
        .name("poison-test".to_owned())
        .spawn(move || {
            let Ok(_guard) = capture.events.lock() else {
                return;
            };
            assert!(std::thread::current().name().is_none());
        });
    assert!(handle.is_ok());
    let Ok(handle) = handle else {
        return;
    };
    let _ = handle.join();
}

#[test]
fn pointer_capture_ignores_mutex_poison() {
    let capture = EventCapture::<TestFields>::new(accepts_all, false);
    poison(&capture);
    capture.capture(TestFields);
}

#[test]
fn diagnostic_capture_panics_on_mutex_poison() {
    let capture = EventCapture::<TestFields>::new(accepts_all, true);
    poison(&capture);
    assert!(catch_unwind(AssertUnwindSafe(|| capture.capture(TestFields))).is_err());
}

#[test]
fn subscriber_span_lifecycle_keeps_event_capture_available() -> Result<(), String> {
    let capture = EventCapture::<TestFields>::new(accepts_all, true);
    tracing::subscriber::with_default(capture.clone(), || {
        let parent = tracing::info_span!("diagnostic parent", state = "initial");
        let child = tracing::debug_span!(parent: &parent, "diagnostic child");
        parent.record("state", &"updated");
        child.follows_from(&parent);
        let _entered = parent.enter();
        tracing::event!(tracing::Level::INFO, "diagnostic event");
    });

    let events = capture.events.lock().map_err(|error| error.to_string())?;
    assert_eq!(events.len(), 1);
    Ok(())
}
