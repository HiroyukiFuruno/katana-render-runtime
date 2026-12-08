use super::{Group, NonZeroRect, Transform, set_slice_bounds};

#[test]
fn slice_bounds_include_the_group_transform() -> Result<(), String> {
    let rect = NonZeroRect::from_xywh(1.0, 2.0, 3.0, 4.0).ok_or("invalid rectangle")?;
    let mut group = Group::empty();
    group.abs_transform = Transform::from_translate(10.0, 20.0);

    set_slice_bounds(&mut group, rect);

    let bounds = group.abs_bounding_box;
    assert_eq!((bounds.x(), bounds.y()), (11.0, 22.0));
    assert_eq!((bounds.width(), bounds.height()), (3.0, 4.0));
    Ok(())
}

#[test]
fn unrepresentable_slice_transform_preserves_previous_absolute_bounds() -> Result<(), String> {
    let rect = NonZeroRect::from_xywh(1.0, 2.0, 3.0, 4.0).ok_or("invalid rectangle")?;
    let mut group = Group::empty();
    let previous = group.abs_bounding_box;
    let previous_stroke = group.abs_stroke_bounding_box;
    group.abs_transform = Transform::from_scale(f32::NAN, 1.0);
    set_slice_bounds(&mut group, rect);
    assert_eq!(group.bounding_box, rect.to_rect());
    assert_eq!(group.stroke_bounding_box, rect.to_rect());
    assert_eq!(group.abs_bounding_box, previous);
    assert_eq!(group.abs_stroke_bounding_box, previous_stroke);
    Ok(())
}
