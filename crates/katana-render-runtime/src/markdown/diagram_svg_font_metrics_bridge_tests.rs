use super::DiagramV8Runtime;

#[test]
fn real_v8_svg_text_metrics_bridge_returns_metric_dictionary() -> Result<(), String> {
    let script = r#"(() => {
        const metrics = globalThis.__katanaMeasureSvgTextMetrics('A', 'Noto Sans', 16, 400, false);
        return metrics !== null &&
            Number.isFinite(metrics.advance) && metrics.advance >= 0 &&
            Number.isFinite(metrics.ascent) && Number.isFinite(metrics.descent) &&
            metrics.ascent + metrics.descent > 0;
    })()"#;
    let observed = DiagramV8Runtime::render(&[
        crate::markdown::diagram_js_runtime::DiagramRuntimeScript::borrowed(
            "bridge-valid-svg-text-metrics",
            script,
        ),
    ])?;
    assert_eq!(observed, "true");
    Ok(())
}
