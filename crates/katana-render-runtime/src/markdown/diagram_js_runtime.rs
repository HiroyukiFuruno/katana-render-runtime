use std::borrow::Cow;
use std::sync::OnceLock;

use crate::v8_script::ScriptCompiler;

#[path = "diagram_bridge_registration.rs"]
mod diagram_bridge_registration;
#[path = "diagram_color_bridge.rs"]
mod diagram_color_bridge;
#[path = "diagram_font_bridge.rs"]
mod diagram_font_bridge;
#[path = "diagram_geometry_bridge.rs"]
mod diagram_geometry_bridge;
#[path = "diagram_svg_font_bridge.rs"]
mod diagram_svg_font_bridge;

static V8_INIT: OnceLock<()> = OnceLock::new();
const SOURCE_ALLOC_ERR: &str = "source allocation failed";
const FILENAME_ALLOC_ERR: &str = "filename allocation failed";
type DiagramTryCatchScope<'pin, 'scope, 'object, 'isolate> =
    v8::PinnedRef<'pin, v8::TryCatch<'scope, 'object, v8::HandleScope<'isolate>>>;

fn throw_bridge_error(scope: &mut v8::PinScope, message: &str) {
    if let Some(message) = v8::String::new(scope, message) {
        let error = v8::Exception::error(scope, message);
        scope.throw_exception(error);
    }
}

fn completed_bridge_object<'scope>(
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

fn set_bridge_number_property(
    scope: &mut v8::PinScope,
    object: v8::Local<v8::Object>,
    name: &str,
    value: f64,
    allocation_error: &'static str,
    write_error: &'static str,
) -> Result<(), &'static str> {
    let key = v8::String::new(scope, name).ok_or(allocation_error)?;
    let value = v8::Number::new(scope, value);
    /* WHY: 結果辞書の値をprototype setterに奪わせず、書込み不能も検出する。 */
    if object.create_data_property(scope, key.into(), value.into()) != Some(true) {
        return Err(write_error);
    }
    Ok(())
}

pub(crate) struct DiagramRuntimeScript<'a> {
    pub(crate) name: &'static str,
    pub(crate) code: Cow<'a, str>,
}

impl<'a> DiagramRuntimeScript<'a> {
    pub(crate) fn borrowed(name: &'static str, code: &'a str) -> Self {
        Self {
            name,
            code: Cow::Borrowed(code),
        }
    }

    pub(crate) fn owned(name: &'static str, code: String) -> Self {
        Self {
            name,
            code: Cow::Owned(code),
        }
    }
}

pub(crate) struct DiagramV8Runtime;

impl DiagramV8Runtime {
    #[cfg(test)]
    pub(crate) fn with_empty_try_catch(
        assert_empty: impl for<'pin, 'scope, 'object, 'isolate> FnOnce(
            &mut DiagramTryCatchScope<'pin, 'scope, 'object, 'isolate>,
        ),
    ) {
        let mut isolate = v8::Isolate::new(Default::default());
        v8::scope!(let handle_scope, &mut isolate);
        let context = v8::Context::new(handle_scope, Default::default());
        let context_scope = &mut v8::ContextScope::new(handle_scope, context);
        v8::tc_scope!(let scope, &mut **context_scope);
        assert_empty(scope);
    }

    pub(crate) fn render(scripts: &[DiagramRuntimeScript<'_>]) -> Result<String, String> {
        Self::ensure_initialized();

        let mut isolate = v8::Isolate::new(Default::default());
        v8::scope!(let handle_scope, &mut isolate);
        let context = v8::Context::new(handle_scope, Default::default());
        let context_scope = &mut v8::ContextScope::new(handle_scope, context);
        v8::tc_scope!(let scope, &mut **context_scope);
        diagram_font_bridge::install(scope)?;
        diagram_geometry_bridge::install(scope)?;

        let mut rendered = String::new();
        for script in scripts {
            rendered = evaluate(scope, script)?;
        }
        Ok(rendered)
    }

    pub(crate) fn ensure_initialized() {
        V8_INIT.get_or_init(|| {
            let platform = v8::Platform::new(0, false).make_shared();
            v8::V8::initialize_platform(platform);
            v8::V8::initialize();
        });
    }
}

fn evaluate(
    scope: &mut DiagramTryCatchScope<'_, '_, '_, '_>,
    script: &DiagramRuntimeScript<'_>,
) -> Result<String, String> {
    let script_code = script.code.as_ref();
    tracing::event!(
        target: "katana_render_runtime::mermaid_classic_capture",
        tracing::Level::TRACE,
        phase = "script",
        name = script.name,
        code = script_code,
    );
    let source = required(v8::String::new(scope, script_code), SOURCE_ALLOC_ERR)?;
    let origin_name = required(v8::String::new(scope, script.name), FILENAME_ALLOC_ERR)?;
    let script = ScriptCompiler::compile_with_origin(scope, source, origin_name)
        .ok_or_else(|| exception_message(scope))?;
    let value = script.run(scope).ok_or_else(|| exception_message(scope))?;
    let resolved = resolve_value(scope, value)?;
    tracing::event!(
        target: "katana_render_runtime::mermaid_classic_capture",
        tracing::Level::TRACE,
        phase = "complete",
    );
    Ok(resolved)
}

fn resolve_value(
    scope: &mut DiagramTryCatchScope<'_, '_, '_, '_>,
    value: v8::Local<v8::Value>,
) -> Result<String, String> {
    let Ok(promise) = v8::Local::<v8::Promise>::try_from(value) else {
        return Ok(value.to_rust_string_lossy(scope));
    };
    drain_microtasks(scope, promise);
    match promise.state() {
        v8::PromiseState::Fulfilled => Ok(promise.result(scope).to_rust_string_lossy(scope)),
        v8::PromiseState::Rejected => Err(promise.result(scope).to_rust_string_lossy(scope)),
        v8::PromiseState::Pending => Err("Diagram render Promise did not settle".to_string()),
    }
}

fn drain_microtasks(
    scope: &mut DiagramTryCatchScope<'_, '_, '_, '_>,
    promise: v8::Local<'_, v8::Promise>,
) {
    for _ in 0..64 {
        scope.as_mut().perform_microtask_checkpoint();
        if promise.state() != v8::PromiseState::Pending {
            return;
        }
    }
}

fn exception_message(scope: &mut DiagramTryCatchScope<'_, '_, '_, '_>) -> String {
    let Some(exception) = scope.exception() else {
        return "unknown V8 exception".to_string();
    };
    exception.to_rust_string_lossy(scope)
}

fn required<T>(value: Option<T>, message: &'static str) -> Result<T, String> {
    value.ok_or_else(|| message.to_string())
}

#[cfg(test)]
#[path = "diagram_js_runtime_tests.rs"]
mod tests;

use crate::private_v8 as v8;
