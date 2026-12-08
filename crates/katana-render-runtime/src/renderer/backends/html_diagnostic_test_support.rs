use std::sync::{Arc, Mutex};
use tracing::{
    Event, Metadata, Subscriber,
    field::Visit,
    span::{Attributes, Id, Record},
};

pub(super) struct EventCapture<V> {
    pub(super) events: Mutex<Vec<V>>,
    enabled: for<'a> fn(&Metadata<'a>) -> bool,
    panic_on_poison: bool,
}

impl<V> EventCapture<V>
where
    V: Visit + Default + Send,
{
    pub(super) fn new(
        enabled: for<'a> fn(&Metadata<'a>) -> bool,
        panic_on_poison: bool,
    ) -> Arc<Self> {
        Arc::new(Self {
            events: Mutex::new(Vec::new()),
            enabled,
            panic_on_poison,
        })
    }

    fn capture(&self, fields: V) {
        let Ok(mut captured) = self.events.lock() else {
            assert!(!self.panic_on_poison);
            return;
        };
        captured.push(fields);
    }
}

impl<V> Subscriber for EventCapture<V>
where
    V: Visit + Default + Send + 'static,
{
    fn enabled(&self, metadata: &Metadata<'_>) -> bool {
        (self.enabled)(metadata)
    }

    fn new_span(&self, _: &Attributes<'_>) -> Id {
        Id::from_u64(1)
    }

    fn record(&self, _: &Id, _: &Record<'_>) {}
    fn record_follows_from(&self, _: &Id, _: &Id) {}
    fn enter(&self, _: &Id) {}
    fn exit(&self, _: &Id) {}

    fn event(&self, event: &Event<'_>) {
        let mut fields = V::default();
        event.record(&mut fields);
        self.capture(fields);
    }
}

#[cfg(test)]
#[path = "html_diagnostic_test_support_tests.rs"]
mod tests;
