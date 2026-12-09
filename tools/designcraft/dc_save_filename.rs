// Save As basename policy, shared by dialog and backend.
fn invalid(c: char) -> bool {
    c.is_control() || matches!(c, '/' | '\\' | ':' | '*' | '?' | '"' | '<' | '>' | '|')
}
pub(crate) fn stem(raw: &str) -> Result<String, String> {
    let mut name = raw.trim();
    while let Some((prefix, ext)) = name.rsplit_once('.') {
        if ext.eq_ignore_ascii_case("designcraft") || ext.eq_ignore_ascii_case("idml") {
            name = prefix.trim_end();
        } else { break; }
    }
    if name.is_empty() || name.starts_with('.') || name.ends_with('.') {
        return Err("Enter a valid file name.".into());
    }
    if name.chars().any(invalid) {
        return Err("File name contains an invalid character.".into());
    }
    if name.len() > 220 {
        return Err("File name is too long.".into());
    }
    Ok(name.to_owned())
}
pub(crate) fn suggested(raw: &str) -> String {
    let mut name = String::new();
    for c in raw.chars() {
        let c = if invalid(c) { '_' } else { c };
        if name.len() + c.len_utf8() > 220 { break; }
        name.push(c);
    }
    stem(name.trim().trim_matches('.')).unwrap_or_else(|_| "Untitled".into())
}
pub(crate) fn full_name(raw: &str, ext: &str) -> Result<String, String> {
    if !matches!(ext, "designcraft" | "idml") { return Err("Unsupported format.".into()); }
    Ok(format!("{}.{}", stem(raw)?, ext))
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn normalize_and_switch() {
        assert_eq!(full_name("  Layout  ", "designcraft").unwrap(), "Layout.designcraft");
        assert_eq!(full_name("Layout.IDML", "designcraft").unwrap(), "Layout.designcraft");
        assert_eq!(full_name("Layout.designcraft.idml", "idml").unwrap(), "Layout.idml");
        assert_eq!(full_name("Layout.v2", "idml").unwrap(), "Layout.v2.idml");
        assert_eq!(full_name("版面", "idml").unwrap(), "版面.idml");
    }
    #[test] fn reject_invalid_names() {
        for name in ["", " ", ".", "..", "../file", "a/b", "a\\b", "a:b", "a\0b", ".idml", "name."] {
            assert!(stem(name).is_err(), "{name:?}");
        }
        assert!(stem(&"x".repeat(221)).is_err());
        assert!(full_name("Layout", "pdf").is_err());
        assert_eq!(suggested(""), "Untitled");
        assert_eq!(suggested("Project / 1"), "Project _ 1");
    }
}
