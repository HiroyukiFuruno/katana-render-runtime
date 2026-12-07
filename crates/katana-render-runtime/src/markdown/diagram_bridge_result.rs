use super::{throw_bridge_error, v8};

pub(super) fn completed_bridge_object<'scope>(
    scope: &mut v8::PinScope<'scope, '_>,
    object: v8::Local<'scope, v8::Object>,
    written: Result<(), &'static str>,
) -> Option<v8::Local<'scope, v8::Object>> {
    match written {
        Ok(()) => Some(object),
        Err(message) => {
            throw_bridge_error(scope, message);
            None
        }
    }
}

pub(super) fn return_completed_bridge_object<'scope>(
    scope: &mut v8::PinScope<'scope, '_>,
    result: &mut v8::ReturnValue<v8::Value>,
    object: v8::Local<'scope, v8::Object>,
    written: Result<(), &'static str>,
) {
    if let Some(object) = completed_bridge_object(scope, object, written) {
        result.set(object.into());
    }
}
