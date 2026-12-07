use super::*;
use std::fmt::Debug;
use std::panic::{AssertUnwindSafe, catch_unwind};
use tracing::field::Field;

#[derive(Default)]
struct TestFields;

impl Visit for TestFields {
    fn record_debug(&mut self, _: &Field, _: &dyn Debug) {}
}

fn accepts_all(_: &Metadata<'_>) -> bool {
    true
}

fn poison<V>(capture: &EventCapture<V>)
where
    V: Visit + Default + Send + 'static,
{
    let _ = catch_unwind(AssertUnwindSafe(|| {
        let Ok(_guard) = capture.events.lock() else {
            return;
        };
        panic!("poison test mutex");
    }));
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
