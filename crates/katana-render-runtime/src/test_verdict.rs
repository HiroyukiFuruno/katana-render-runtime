use std::fmt::Debug;

#[track_caller]
pub(super) fn must<T, E: Debug>(result: Result<T, E>, description: &str) -> T {
    match result {
        Ok(value) => value,
        Err(error) => std::panic::resume_unwind(Box::new(format!("{description}: {error:?}"))),
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn fixture_verdict_returns_success_value() {
        assert_eq!(super::must(Ok::<_, &str>(1), "sample fixture"), 1);
    }

    #[test]
    #[should_panic(expected = "sample fixture: \"failure\"")]
    fn fixture_verdict_reports_failure_with_context() {
        super::must(Err::<i32, _>("failure"), "sample fixture");
    }
}
