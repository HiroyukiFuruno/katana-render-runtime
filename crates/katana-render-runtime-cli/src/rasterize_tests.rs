use super::{DiagramCommand, tests::InputFixture};
use crate::commands::DiagramAction;
use katana_render_runtime::DiagramKind;

#[test]
fn rasterize_writes_exact_rgba_png() -> Result<(), Box<dyn std::error::Error>> {
    let fixture = InputFixture::new(
        "input.svg",
        r##"<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"><rect width="1" height="1" fill="#123456"/></svg>"##,
    )?;
    let output = fixture.root.join("output.png");
    DiagramCommand::new(DiagramKind::Drawio).run(DiagramAction::Rasterize {
        input: fixture.input.clone(),
        output: output.clone(),
    })?;
    let image = image::load_from_memory(&std::fs::read(output)?)?.to_rgba8();
    assert_eq!(image.dimensions(), (1, 1));
    assert_eq!(image.get_pixel(0, 0).0, [18, 52, 86, 255]);
    Ok(())
}

#[test]
fn rasterize_encodes_straight_alpha_for_translucent_pixels()
-> Result<(), Box<dyn std::error::Error>> {
    let fixture = InputFixture::new(
        "input.svg",
        r##"<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"><rect width="1" height="1" fill="#405080" fill-opacity="0.5"/></svg>"##,
    )?;
    let output = fixture.root.join("output.png");
    DiagramCommand::new(DiagramKind::Drawio).run(DiagramAction::Rasterize {
        input: fixture.input,
        output: output.clone(),
    })?;
    let image = image::load_from_memory(&std::fs::read(output)?)?.to_rgba8();
    assert_eq!(image.get_pixel(0, 0).0, [64, 80, 128, 128]);
    Ok(())
}

#[test]
fn rasterize_directory_writes_sorted_svg_inventory_once() -> Result<(), Box<dyn std::error::Error>>
{
    let fixture = InputFixture::new("placeholder.svg", "<svg/>")?;
    let input = fixture.root.join("svgs");
    let output = fixture.root.join("pngs");
    std::fs::create_dir(&input)?;
    std::fs::write(input.join("b.svg"), "<svg width=\"1\" height=\"1\"/>")?;
    std::fs::write(input.join("a.part.svg"), "<svg width=\"1\" height=\"1\"/>")?;
    std::fs::write(input.join("ignored.txt"), "not svg")?;
    DiagramCommand::new(DiagramKind::Drawio).run(DiagramAction::Rasterize {
        input: input.clone(),
        output: output.clone(),
    })?;
    assert_eq!(
        sorted_file_names(&output)?,
        vec![
            std::ffi::OsString::from("a.part.png"),
            std::ffi::OsString::from("b.png")
        ]
    );
    assert!(
        DiagramCommand::new(DiagramKind::Drawio)
            .run(DiagramAction::Rasterize { input, output })
            .is_err()
    );
    Ok(())
}

fn sorted_file_names(directory: &std::path::Path) -> std::io::Result<Vec<std::ffi::OsString>> {
    let mut names = std::fs::read_dir(directory)?
        .map(|entry| entry.map(|entry| entry.file_name()))
        .collect::<Result<Vec<_>, _>>()?;
    names.sort();
    Ok(names)
}

#[test]
fn rasterize_rejects_malformed_svg_and_existing_output() -> Result<(), Box<dyn std::error::Error>> {
    let fixture = InputFixture::new("input.svg", "<svg")?;
    let output = fixture.root.join("output.png");
    assert!(
        DiagramCommand::new(DiagramKind::Drawio)
            .run(DiagramAction::Rasterize {
                input: fixture.input.clone(),
                output: output.clone(),
            })
            .is_err()
    );
    std::fs::write(
        &fixture.input,
        "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1\" height=\"1\"/>",
    )?;
    std::fs::write(&output, b"keep")?;
    let error = DiagramCommand::new(DiagramKind::Drawio)
        .run(DiagramAction::Rasterize {
            input: fixture.input,
            output: output.clone(),
        })
        .err()
        .ok_or("existing output must be rejected")?;
    assert!(error.to_string().contains("failed to create PNG"));
    assert_eq!(std::fs::read(output)?, b"keep");
    Ok(())
}
