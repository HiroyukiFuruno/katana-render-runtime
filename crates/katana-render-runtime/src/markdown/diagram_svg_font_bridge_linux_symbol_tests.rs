use crate::markdown::diagram_js_runtime::{DiagramRuntimeScript, DiagramV8Runtime};
use crate::markdown::svg_rasterize::escape_xml_attribute;
use crate::system::ProcessService;

const CHILD_ENV: &str = "KRR_X_HEIGHT_SYMBOL_TEST_CHILD";
const CASE: &str = "markdown::diagram_js_runtime::diagram_svg_font_bridge::tests::linux_symbol_tests::real_v8_x_height_bridge_leaves_metric_undefined_for_isolated_symbol_font";
const SYMBOL_FONT: &[u8] =
    include_bytes!("../../../../tests/fixtures/fonts/han-kerning/KrrSymbolFixture-Regular.otf");

#[test]
fn real_v8_x_height_bridge_leaves_metric_undefined_for_isolated_symbol_font()
-> Result<(), Box<dyn std::error::Error>> {
    if std::env::var_os(CHILD_ENV).is_some() {
        let script = r#"(() => {
            const value = globalThis.__katanaMeasureSvgFontXHeight('Krr Symbol Fixture', 16, 400, false);
            return value === undefined;
        })()"#;
        let observed = DiagramV8Runtime::render(&[DiagramRuntimeScript::borrowed(
            "bridge-optional-isolated-symbol-x-height",
            script,
        )])?;
        assert_eq!(observed, "true");
        return Ok(());
    }
    let directory = tempfile::tempdir()?;
    let config = fontconfig_symbol_fixture(directory.path())?;
    let output = ProcessService::create_command(std::env::current_exe()?)
        .args(["--exact", CASE, "--test-threads=1"])
        .env(CHILD_ENV, CASE)
        .env("FONTCONFIG_FILE", config)
        .output()?;
    let stdout = String::from_utf8(output.stdout)?;
    assert!(
        output.status.success(),
        "{stdout}\n{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(stdout.contains("test result: ok. 1 passed;"), "{stdout}");
    Ok(())
}

fn fontconfig_symbol_fixture(root: &std::path::Path) -> Result<std::path::PathBuf, std::io::Error> {
    std::fs::write(root.join("KrrSymbolFixture-Regular.otf"), SYMBOL_FONT)?;
    let directory = escape_xml_attribute(&root.to_string_lossy());
    let config = root.join("fonts.conf");
    std::fs::write(
        &config,
        format!(
            r#"<fontconfig><dir>{directory}</dir><cachedir>{directory}/cache</cachedir></fontconfig>"#
        ),
    )?;
    Ok(config)
}
