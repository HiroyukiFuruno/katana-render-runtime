use super::{CssStyle, HashSet, HtmlDocumentNode, InlineFollowing};

#[test]
fn wrapped_following_hyphenated_word_does_not_change_previous_fragment() {
    const WIDTH: f32 = 50.0;
    let style = CssStyle::browser_default();
    let nodes = [HtmlDocumentNode::Text("longword-second".to_string())];
    let with_following = InlineFollowing {
        siblings: &nodes,
        style: &style,
        outer: None,
    };
    let without_following = InlineFollowing {
        siblings: &[],
        style: &style,
        outer: None,
    };
    let actual = with_following.wrapped_text("start\u{a0}", WIDTH, WIDTH, &style, &HashSet::new());
    let expected =
        without_following.wrapped_text("start\u{a0}", WIDTH, WIDTH, &style, &HashSet::new());
    assert_eq!(actual, expected);
}
