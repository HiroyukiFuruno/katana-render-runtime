use super::{resvg, usvg};
use base64::{Engine as _, engine::general_purpose::STANDARD};
use std::path::Path;
use tiny_skia::{Pixmap, Transform};

type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
const CANVAS_SIZE: u32 = 4;

const RESOURCES: &str = concat!(
    env!("CARGO_MANIFEST_DIR"),
    "/../../tests/fixtures/svg-engine/upstream/resvg/tests/resources"
);

fn render_test_image(tree: &usvg::Tree) -> TestResult<Pixmap> {
    let mut pixmap = Pixmap::new(CANVAS_SIZE, CANVAS_SIZE).ok_or("pixmap unavailable")?;
    resvg::render(tree, Transform::identity(), &mut pixmap.as_mut());
    Ok(pixmap)
}

#[test]
fn zero_size_image_preserves_visible_sibling() -> TestResult {
    const ZERO_SIZE: &str =
        "<image id='zero' width='0' height='1' href='data:image/png;base64,{png}'/>";
    let png = STANDARD.encode(std::fs::read(Path::new(RESOURCES).join("image.png"))?);
    let zero_size = ZERO_SIZE.replace("{png}", &png);
    let source = format!(
        "<svg xmlns='http://www.w3.org/2000/svg' width='4' height='4'>{}<rect id='sibling' x='2' width='2' height='4' fill='blue'/></svg>",
        zero_size
    );
    let tree = usvg::Tree::from_str(&source, &usvg::Options::default())?;
    let expected =
        usvg::Tree::from_str(&source.replace(&zero_size, ""), &usvg::Options::default())?;
    assert!(tree.node_by_id("zero").is_none());
    assert!(tree.node_by_id("sibling").is_some());
    let actual = render_test_image(&tree)?;
    let control = render_test_image(&expected)?;
    assert_eq!(actual.data(), control.data());
    let sibling = actual.pixel(3, 1).ok_or("sibling sample missing")?;
    assert_eq!(
        (
            sibling.red(),
            sibling.green(),
            sibling.blue(),
            sibling.alpha()
        ),
        (0, 0, 255, 255)
    );
    Ok(())
}
