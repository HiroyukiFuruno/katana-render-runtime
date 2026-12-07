use super::{throw_bridge_error, v8};

pub(super) fn return_completed_bridge_object<'scope>(
    scope: &mut v8::PinScope<'scope, '_>,
    result: &mut v8::ReturnValue<v8::Value>,
    object: v8::Local<'scope, v8::Object>,
    written: Result<(), &'static str>,
) {
    match written {
        Ok(()) => result.set(object.into()),
        Err(message) => throw_bridge_error(scope, message),
    }
}
