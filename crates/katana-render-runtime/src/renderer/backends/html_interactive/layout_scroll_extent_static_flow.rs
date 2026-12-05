use super::{ElementBox, OverflowClip, RECT_CORNER_COUNT};
use std::collections::HashMap;

pub(super) fn static_flow_boxes(element_boxes: &[ElementBox]) -> Option<Vec<ElementBox>> {
    element_boxes
        .iter()
        .any(|element| element.static_flow_offset != (0.0, 0.0))
        .then(|| project_static_flow_boxes(element_boxes))
}

fn project_static_flow_boxes(element_boxes: &[ElementBox]) -> Vec<ElementBox> {
    let offsets = element_boxes
        .iter()
        .map(|element| (element.node_id, element.static_flow_offset))
        .collect::<HashMap<_, _>>();
    element_boxes
        .iter()
        .cloned()
        .map(|mut element| {
            let offset = element.static_flow_offset;
            translate_element_box(&mut element, offset);
            for clip in &mut element.overflow_clips {
                translate_overflow_clip(
                    clip,
                    *offsets.get(&clip.owner_node_id).unwrap_or(&(0.0, 0.0)),
                );
            }
            element.static_flow_offset = (0.0, 0.0);
            element
        })
        .collect()
}

fn translate_element_box(element: &mut ElementBox, offset: (f32, f32)) {
    element.x += offset.0;
    element.y += offset.1;
    translate_corners(&mut element.transformed_corners, offset);
    translate_overflow_clip(&mut element.padding_edge, offset);
    for fragment in &mut element.inline_fragments {
        translate_corners(&mut fragment.transformed_corners, offset);
    }
}

fn translate_overflow_clip(clip: &mut OverflowClip, offset: (f32, f32)) {
    clip.x += offset.0;
    clip.y += offset.1;
    translate_corners(&mut clip.transformed_corners, offset);
}

fn translate_corners(corners: &mut [(f32, f32); RECT_CORNER_COUNT], offset: (f32, f32)) {
    for (x, y) in corners {
        *x += offset.0;
        *y += offset.1;
    }
}
