pub(super) fn bad_lib_source() -> String {
    let mut source = String::new();
    source.push_str(bad_lib_exposed_source());
    source.push_str(bad_lib_allowed_source());
    source.push_str(bad_lib_long_impl_source());
    append_oversized_function(&mut source);
    append_file_length_filler(&mut source);
    source
}

fn bad_lib_exposed_source() -> &'static str {
    r#"
#[allow(dead_code)]
pub fn exposed() {
    let value = Some(1);
    let result: Result<i32, ()> = Ok(1);
    let _ = value.unwrap();
    if let Ok(success) = result {
        let _success = success;
    }
    todo!();
    unimplemented!();
    dbg!(value);
    let _command = std::process::Command::new("ls");
    if true { if true { if true { if true {} } } }
}
"#
}

fn bad_lib_allowed_source() -> &'static str {
    r#"
pub(crate) fn crate_visible() {}

#[cfg(test)]
pub fn test_only_allowed() {}

#[cfg(test)]
mod tests {
    pub fn nested_test_allowed() {}
}

fn main() {}
"#
}

fn bad_lib_long_impl_source() -> &'static str {
    r#"
struct Long;
impl Long {
    fn oversized() {
"#
}

fn append_oversized_function(source: &mut String) {
    for line in 0..35 {
        source.push_str(&format!("        let _line_{line} = {line};\n"));
    }
    source.push_str("    }\n}\n");
    source.push_str("pub struct Mixed;\n");
    source.push_str("impl Mixed { fn logic(&self) {} }\n");
    source.push_str("type BadLock = std::sync::RwLock<i32>;\n");
}

fn append_file_length_filler(source: &mut String) {
    for line in 0..260 {
        source.push_str(&format!("// filler {line}\n"));
    }
}

pub(super) fn long_type_only_source() -> String {
    let mut source = String::from("pub struct TypeOnly;\n");
    append_file_length_filler(&mut source);
    source
}

pub(super) fn cli_duplicate_source() -> &'static str {
    r#"
struct RenderInput;
enum RenderError {}
trait Renderer {}
mod renderer {}
"#
}
