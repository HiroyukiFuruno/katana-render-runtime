use super::super::super::{HtmlInteractiveSession, types::ElementBox};
use super::{NATIVE_FILL, RGBA_CHANNELS, assert_box_matches_target, box_for, pixel, test_error};
use crate::renderer::backends::html_browser::HtmlBrowserFrame;

const AUTHOR_RADIUS_PX: f32 = 12.0;
const AUTHOR_BORDER_WIDTH: f32 = 2.0;
const AUTHOR_BORDER_SAMPLE_OFFSET: usize = 1;
const AUTHOR_FILL_SAMPLE_OFFSET: usize = 4;

pub(super) fn assert_author_radius_pixels(
    session: &mut HtmlInteractiveSession,
    id: &str,
    border: [u8; RGBA_CHANNELS],
) -> Result<(), String> {
    let input = box_for(session, id)?;
    assert_box_matches_target(session, id, &input)?;
    let layout = session.layout().map_err(test_error)?;
    let frame = session.latest_frame().ok_or("missing radius frame")?;
    let (radius_x, radius_y) = author_radius_stroke_radius(id, &input)?;
    let inset = AUTHOR_BORDER_WIDTH / 2.0;
    let x = input.x + inset;
    let y = input.y - frame.scroll_y + inset;
    let width = input.width - AUTHOR_BORDER_WIDTH;
    let height = input.height - AUTHOR_BORDER_WIDTH;
    let expected = format!(
        r#"<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius_x}" ry="{radius_y}" fill="none" stroke="{}" stroke-width="{AUTHOR_BORDER_WIDTH}""#,
        rgb_hex(border)
    );
    assert!(
        layout.svg.contains(&expected),
        "{id} generic radius: {expected}"
    );
    assert_author_frame_pixels(frame, &input, id, border)
}

fn assert_author_frame_pixels(
    frame: &HtmlBrowserFrame,
    input: &ElementBox,
    id: &str,
    border: [u8; RGBA_CHANNELS],
) -> Result<(), String> {
    let sample_x = input.x as usize;
    let sample_y = (input.y - frame.scroll_y + input.height / 2.0) as usize;
    assert_eq!(
        pixel(frame, sample_x + AUTHOR_BORDER_SAMPLE_OFFSET, sample_y)?,
        border,
        "{id} rendered border"
    );
    assert_eq!(
        pixel(frame, sample_x + AUTHOR_FILL_SAMPLE_OFFSET, sample_y)?,
        NATIVE_FILL,
        "{id} rendered fill"
    );
    Ok(())
}

fn author_radius_stroke_radius(id: &str, input: &ElementBox) -> Result<(f32, f32), String> {
    let inset = AUTHOR_BORDER_WIDTH / 2.0;
    match id {
        "radius-12" => {
            let radius = AUTHOR_RADIUS_PX
                .min(input.width / 2.0)
                .min(input.height / 2.0)
                - inset;
            Ok((radius, radius))
        }
        "radius-50" => Ok((input.width / 2.0 - inset, input.height / 2.0 - inset)),
        _ => Err(format!("unsupported radius input: {id}")),
    }
}

fn rgb_hex([red, green, blue, _]: [u8; RGBA_CHANNELS]) -> String {
    format!("#{red:02x}{green:02x}{blue:02x}")
}
