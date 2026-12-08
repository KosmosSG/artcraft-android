//! Owner-managed Android releases use app-specific tags, not the repository's global latest.
use artcraft_launcher_core::{CraftApp, release::{self, Release}, version::Version};
use serde_json::Value;

pub const REPO: &str = "KosmosSG/artcraft-android";
pub const IDS: &[&str] = &[
    "photocraft", "vectorcraft", "designcraft", "filmcraft", "pdfcraft", "wordcraft",
    "deckcraft", "effectcraft", "lightcraft", "soundcraft", "cadcraft", "figcraft", "gridcraft",
];

pub fn managed(id: &str) -> bool { IDS.contains(&id) }

fn tag_version(app: &str, tag: &str) -> Option<Version> {
    let suffix = tag.strip_prefix(app)?.strip_prefix("-v")?;
    let (base, revision) = suffix.split_once("-android.")?;
    let ver = Version::parse(base).ok()?;
    let rev: u64 = revision.parse().ok()?;
    if !ver.pre.is_empty() || !ver.build.is_empty() || rev == 0 || revision != rev.to_string() || base != ver.to_string() {
        return None;
    }
    Version::parse(suffix).ok()
}

/// Pick the highest exact tag before validating its assets. Never silently fall back to an
/// older release just because the newest matching release has missing or ambiguous metadata.
pub fn select(app: &CraftApp, items: &[Value], previews: bool, pinned: Option<&str>) -> Result<Option<Release>, String> {
    let newest = items.iter().filter_map(|item| {
        if item["draft"].as_bool() != Some(false) || (!previews && item["prerelease"].as_bool() != Some(false)) {
            return None;
        }
        let tag = item["tag_name"].as_str()?;
        if pinned.is_some_and(|p| p != tag) { return None; }
        Some((tag_version(app.id, tag)?, item))
    }).max_by(|(a, _), (b, _)| a.cmp_precedence(b));
    let Some((version, item)) = newest else { return Ok(None); };
    let tag = item["tag_name"].as_str().ok_or("missing release tag")?;
    let canonical = format!("{}-v{}-arm64-v8a.apk", app.name, version);
    let legacy_word = format!("wordcraft-{}-arm64-v8a.apk", version);
    let legacy_pdf = format!("PDFCraft-v{}.{}.{}-arm64-release.apk", version.major, version.minor, version.patch);
    let matches_name = |name: &str| name.eq_ignore_ascii_case(&canonical)
        || (app.id == "wordcraft" && name == legacy_word)
        || (app.id == "pdfcraft" && name == legacy_pdf);
    let assets = item["assets"].as_array().ok_or("missing release assets")?;
    let mut candidates = assets.iter().filter(|a| a["name"].as_str().is_some_and(matches_name));
    let candidate = candidates.next().ok_or("newest release has no approved ARM64 APK asset")?;
    if candidates.next().is_some() { return Err("newest release has ambiguous ARM64 APK assets".into()); }
    if candidate["state"].as_str() != Some("uploaded") || candidate["size"].as_u64().unwrap_or(0) == 0 {
        return Err("APK is not a nonempty uploaded asset".into());
    }
    let name = candidate["name"].as_str().ok_or("missing APK asset name")?;
    let json = serde_json::to_string(item).map_err(|e| e.to_string())?;
    let mut selected = release::parse_github_release(&json, REPO)?;
    let asset = selected.assets.iter().find(|a| a.name == name).cloned().ok_or("APK URL does not match its repository and tag")?;
    if !asset.sha256.as_deref().is_some_and(|h| h.len() == 64 && h.bytes().all(|b| b.is_ascii_hexdigit())) {
        return Err("APK has no valid published SHA-256 digest".into());
    }
    if selected.tag != tag { return Err("release tag changed".into()); }
    selected.version = Some(version.clone());
    selected.assets = vec![release::Asset {
        name: format!("{}-{}-android-aarch64.apk", app.id, version),
        ..asset
    }];
    Ok(Some(selected))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    fn item(tag: &str, name: &str, preview: bool) -> Value {
        json!({"tag_name":tag,"draft":false,"prerelease":preview,"assets":[{
            "name":name,"state":"uploaded","size":123,
            "browser_download_url":format!("https://github.com/{REPO}/releases/download/{tag}/{name}"),
            "digest":format!("sha256:{}", "a".repeat(64))
        }]})
    }
    #[test]
    fn selects_app_not_global_latest_and_orders_revisions_numerically() {
        let app = crate::catalog::app_by_id("photocraft").unwrap();
        let entries = [
            item("photocraft-v0.24.2-android.9","PhotoCraft-v0.24.2-android.9-arm64-v8a.apk",false),
            item("photocraft-v0.24.2-android.10","PhotoCraft-v0.24.2-android.10-arm64-v8a.apk",false),
            item("wordcraft-v9.0.0-android.1","WordCraft-v9.0.0-android.1-arm64-v8a.apk",false),
        ];
        assert_eq!(select(app,&entries,false,None).unwrap().unwrap().tag,"photocraft-v0.24.2-android.10");
    }
    #[test]
    fn respects_previews_and_rejects_wrong_asset() {
        let app = crate::catalog::app_by_id("photocraft").unwrap();
        let entries = [
            item("photocraft-v0.24.2-android.1","PhotoCraft-v0.24.2-android.1-arm64-v8a.apk",false),
            item("photocraft-v0.24.2-android.2","WordCraft-v0.24.2-android.2-arm64-v8a.apk",true),
        ];
        assert!(select(app,&entries,true,None).is_err());
        assert_eq!(select(app,&entries,false,None).unwrap().unwrap().tag,"photocraft-v0.24.2-android.1");
    }
    #[test]
    fn rejects_malformed_tags() {
        for tag in ["photocraft-v0.24-android.1","photocraft-v0.24.2-android.01","photocraft-v0.24.2-android.0","wordcraft-v0.24.2-android.1"] {
            assert!(tag_version("photocraft",tag).is_none());
        }
    }
    #[test]
    fn rejects_missing_digest_and_duplicate_assets() {
        let app = crate::catalog::app_by_id("photocraft").unwrap();
        let mut r = item("photocraft-v0.24.2-android.1","PhotoCraft-v0.24.2-android.1-arm64-v8a.apk",false);
        r["assets"][0]["digest"] = Value::Null;
        assert!(select(app,&[r],false,None).is_err());
        let mut r = item("photocraft-v0.24.2-android.1","PhotoCraft-v0.24.2-android.1-arm64-v8a.apk",false);
        let a = r["assets"][0].clone();
        r["assets"].as_array_mut().unwrap().push(a);
        assert!(select(app,&[r],false,None).is_err());
    }
}
