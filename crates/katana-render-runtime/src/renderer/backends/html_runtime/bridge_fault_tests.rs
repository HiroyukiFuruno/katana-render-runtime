use super::{DiagramV8Runtime, v8};

#[test]
fn native_dom_marker_ignores_unavailable_private_key() -> Result<(), String> {
    with_v8_context!(isolate, scope, [], [], {
        let message = v8::String::new(scope, "native error").ok_or("message missing")?;
        let exception = v8::Exception::error(scope, message);
        let object = v8::Local::<v8::Object>::try_from(exception)
            .map_err(|_| "exception is not an object")?;
        super::super::set_native_dom_error_marker(scope, object, None, message);
        let key = super::super::native_dom_error_key(scope).ok_or("private key missing")?;
        assert!(
            object
                .get_private(scope, key)
                .is_none_or(|value| value.is_undefined())
        );
        Ok::<_, String>(())
    })
}
