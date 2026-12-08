use super::parse_model_svg;

#[test]
fn nested_clip_and_mask_are_included_in_collected_inventory() -> Result<(), String> {
    let source = r##"<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20">
      <defs>
        <clipPath id="inner-clip"><rect width="18" height="18"/></clipPath>
        <clipPath id="outer-clip" clip-path="url(#inner-clip)"><rect width="16" height="16"/></clipPath>
        <clipPath id="other-clip" clip-path="url(#inner-clip)"><rect width="14" height="14"/></clipPath>
        <mask id="inner-mask" maskUnits="userSpaceOnUse"><rect width="18" height="18" fill="white"/></mask>
        <mask id="outer-mask" mask="url(#inner-mask)"><rect width="16" height="16" fill="white"/></mask>
        <mask id="other-mask" mask="url(#inner-mask)"><rect width="14" height="14" fill="white"/></mask>
      </defs>
      <rect width="20" height="20" clip-path="url(#outer-clip)" mask="url(#outer-mask)"/>
      <rect width="20" height="20" clip-path="url(#other-clip)" mask="url(#other-mask)"/>
    </svg>"##;
    let tree = parse_model_svg(source)?;
    let mut clips = Vec::new();
    let mut masks = Vec::new();
    tree.root.collect_clip_paths(&mut clips);
    tree.root.collect_masks(&mut masks);
    for name in ["inner-clip", "outer-clip", "other-clip"] {
        assert!(clips.iter().any(|clip| clip.id() == name), "missing {name}");
    }
    for name in ["inner-mask", "outer-mask", "other-mask"] {
        assert!(masks.iter().any(|mask| mask.id() == name), "missing {name}");
    }
    assert_nested_links(&clips, &masks)?;
    assert_shared_links(&clips, &masks)
}

fn assert_shared_links(
    clips: &[std::sync::Arc<super::super::ClipPath>],
    masks: &[std::sync::Arc<super::super::Mask>],
) -> Result<(), String> {
    let outer = clips
        .iter()
        .find(|clip| clip.id() == "outer-clip")
        .ok_or("outer clip")?;
    let other = clips
        .iter()
        .find(|clip| clip.id() == "other-clip")
        .ok_or("other clip")?;
    let outer_inner = outer.clip_path().ok_or("outer clip link")?;
    let other_inner = other.clip_path().ok_or("other clip link")?;
    assert!(std::ptr::eq(outer_inner, other_inner));
    let outer = masks
        .iter()
        .find(|mask| mask.id() == "outer-mask")
        .ok_or("outer mask")?;
    let other = masks
        .iter()
        .find(|mask| mask.id() == "other-mask")
        .ok_or("other mask")?;
    let outer_inner = outer.mask().ok_or("outer mask link")?;
    let other_inner = other.mask().ok_or("other mask link")?;
    assert!(std::ptr::eq(outer_inner, other_inner));
    Ok(())
}

fn assert_nested_links(
    clips: &[std::sync::Arc<super::super::ClipPath>],
    masks: &[std::sync::Arc<super::super::Mask>],
) -> Result<(), String> {
    let outer_clip = clips
        .iter()
        .find(|clip| clip.id() == "outer-clip")
        .ok_or("outer clip missing")?;
    let outer_mask = masks
        .iter()
        .find(|mask| mask.id() == "outer-mask")
        .ok_or("outer mask missing")?;
    assert_eq!(
        outer_clip.clip_path().map(|inner| inner.id()),
        Some("inner-clip")
    );
    assert_eq!(
        outer_mask.mask().map(|inner| inner.id()),
        Some("inner-mask")
    );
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
