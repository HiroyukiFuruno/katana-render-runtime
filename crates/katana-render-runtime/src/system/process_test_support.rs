use super::ProcessService;

impl ProcessService {
    pub(crate) fn enter_isolated_test_child(
        environment_key: &str,
        case_name: &str,
    ) -> Result<bool, Box<dyn std::error::Error>> {
        let child_args = ["--exact", case_name, "--test-threads=1"];
        if let Some(child_case) = std::env::var_os(environment_key) {
            assert_eq!(child_case, case_name);
            assert!(std::env::args().skip(1).eq(child_args));
            return Ok(true);
        }

        let mut command = Self::create_command(std::env::current_exe()?);
        command.args(child_args).env(environment_key, case_name);
        Self::run_isolated_test_child(&mut command, case_name)
    }

    fn run_isolated_test_child(
        command: &mut std::process::Command,
        case_name: &str,
    ) -> Result<bool, Box<dyn std::error::Error>> {
        let output = command.output()?;
        let stdout = std::str::from_utf8(&output.stdout)?;
        let stderr = String::from_utf8_lossy(&output.stderr);
        assert!(output.status.success(), "{case_name}: {stdout}\n{stderr}");
        assert!(
            stdout.contains("test result: ok. 1 passed;"),
            "{case_name}: {stdout}"
        );
        Ok(false)
    }
}

#[test]
fn isolated_test_launcher_propagates_a_missing_executable() -> Result<(), Box<dyn std::error::Error>>
{
    let directory = tempfile::tempdir()?;
    let mut command = ProcessService::create_command(directory.path().join("missing-child"));
    let result = ProcessService::run_isolated_test_child(&mut command, "missing_case");
    assert!(
        matches!(result, Err(error) if error.downcast_ref::<std::io::Error>().is_some_and(|error| error.kind() == std::io::ErrorKind::NotFound))
    );
    Ok(())
}
