use super::parse_model_svg;

#[test]
fn nested_clip_and_mask_are_included_in_collected_inventory() -> Result<(), String> {
    let source = r##"<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20">
      <defs>
        <clipPath id="inner-clip"><rect width="18" height="18"/></clipPath>
        <clipPath id="outer-clip" clip-path="url(#inner-clip)"><rect width="16" height="16"/></clipPath>
        <mask id="inner-mask"><rect width="18" height="18" fill="white"/></mask>
        <mask id="outer-mask" mask="url(#inner-mask)"><rect width="16" height="16" fill="white"/></mask>
      </defs>
      <rect width="20" height="20" clip-path="url(#outer-clip)" mask="url(#outer-mask)"/>
    </svg>"##;
    let tree = parse_model_svg(source)?;
    let mut clips = Vec::new();
    let mut masks = Vec::new();
    tree.root.collect_clip_paths(&mut clips);
    tree.root.collect_masks(&mut masks);
    for name in ["inner-clip", "outer-clip"] {
        assert!(clips.iter().any(|clip| clip.id() == name), "missing {name}");
    }
    for name in ["inner-mask", "outer-mask"] {
        assert!(masks.iter().any(|mask| mask.id() == name), "missing {name}");
    }
    Ok(())
}

#[test]
fn collecting_shared_radial_gradient_twice_keeps_one_entry() -> Result<(), String> {
    let source = r##"<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20">
      <defs><radialGradient id="radial" gradientUnits="userSpaceOnUse"><stop stop-color="red"/><stop offset="1" stop-color="blue"/></radialGradient></defs>
      <rect width="10" height="10" fill="url(#radial)"/>
      <rect x="10" width="10" height="10" fill="url(#radial)"/>
    </svg>"##;
    let mut tree = parse_model_svg(source)?;
    tree.radial_gradients.clear();
    tree.collect_paint_servers();
    tree.collect_paint_servers();
    assert_eq!(tree.radial_gradients().len(), 1);
    assert_eq!(tree.radial_gradients()[0].id(), "radial");
    Ok(())
}
