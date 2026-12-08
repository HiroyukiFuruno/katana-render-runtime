use super::center_pixel;

#[test]
fn switch_with_no_supported_child_is_ignored() -> Result<(), String> {
    let source = r##"<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8">
      <switch><rect width="8" height="8" requiredFeatures="urn:unsupported" fill="#ff0000"/></switch>
      <rect width="8" height="8" fill="#0000ff"/></svg>"##;
    assert_eq!(center_pixel(source, &[])?, [0, 0, 255, 255]);
    Ok(())
}
