use super::{DiagramAction, DiagramCommand, DiagramKind, InputFixture};

#[test]
fn rasterize_action_writes_png() -> Result<(), Box<dyn std::error::Error>> {
    const SIZE: u32 = 2;
    let source = format!(
        "<svg xmlns='http://www.w3.org/2000/svg' width='{SIZE}' height='{SIZE}'><rect width='{SIZE}' height='{SIZE}' fill='red'/></svg>"
    );
    let fixture = InputFixture::new("input.svg", &source)?;
    let output = fixture.output.with_extension("png");
    DiagramCommand::new(DiagramKind::Drawio).run(DiagramAction::Rasterize {
        input: fixture.input,
        output: output.clone(),
    })?;
    let png = tiny_skia::Pixmap::decode_png(&std::fs::read(output)?)?;
    assert_eq!((png.width(), png.height()), (SIZE, SIZE));
    Ok(())
}
