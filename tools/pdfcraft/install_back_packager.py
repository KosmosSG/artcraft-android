"""Build the candidate packager with the Android 13 Activity opt-in field."""
import hashlib
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile
import tomllib
import urllib.request


def extract(crate, version, digest, work):
    archive = f"{crate}-{version}"
    with urllib.request.urlopen(f"https://static.crates.io/crates/{crate}/{archive}.crate", timeout=90) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{archive} checksum mismatch")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as package:
        package.extractall(work, filter="data")
    return work / archive


with tempfile.TemporaryDirectory() as folder:
    work = Path(folder)
    packager = extract("cargo-apk2", "1.5.0", "36e7a84b003ed4d118b67377e576e05ed313a18934713d3254c236ca42fbf02f", work)
    # The pinned packager ignores prerelease suffixes when deriving versionCode.
    # Opt in only for the isolated candidate invocation; all other invocations
    # retain the upstream calculation, including production builds.
    apk_source = packager / "src/apk.rs"
    apk_code = apk_source.read_text()
    before = "let version_code = VersionCode::from_semver(&package_version)?.to_code(1);"
    after = '''let version_code = match std::env::var("PDFCRAFT_CANDIDATE_VERSION_CODE") {
            Ok(value) => {
                let code: u32 = value.parse().expect("PDFCraft candidate versionCode must be an integer");
                assert!((1..=2_100_000_000).contains(&code), "Invalid Android versionCode");
                code
            }
            Err(std::env::VarError::NotPresent) => VersionCode::from_semver(&package_version)?.to_code(1),
            Err(error) => panic!("Invalid PDFCraft candidate versionCode: {error}"),
        };'''
    if apk_code.count(before) != 1:
        raise ValueError("Pinned packager versionCode derivation changed")
    apk_source.write_text(apk_code.replace(before, after, 1))
    locked = tomllib.loads((packager / "Cargo.lock").read_text())["package"]
    dep, = [p for p in locked if p["name"] == "ndk-build2"]
    ndk = extract(dep["name"], dep["version"], dep["checksum"], work)
    path = ndk / "src/manifest.rs"
    source = path.read_text()
    header = "pub struct Activity {"
    default_header = "impl Default for Activity {"
    if source.count(header) != 1 or source.count(default_header) != 1:
        raise ValueError("Pinned packager Activity layout changed")
    field = '    #[serde(rename(serialize = "@android:enableOnBackInvokedCallback"), skip_serializing_if = "Option::is_none")]'
    source = source.replace(header, header + "\n" + field + "\n    pub enable_on_back_invoked_callback: Option<bool>,", 1)
    above, default = source.split(default_header)
    pos = default.index("            config_changes:")
    path.write_text(above + "impl Default for Activity {" + default[:pos] +
                    "            enable_on_back_invoked_callback: None,\n" + default[pos:])
    with (packager / "Cargo.toml").open("a") as manifest:
        manifest.write(f'\n[patch.crates-io]\nndk-build2 = {{ path = "{ndk}" }}\n')
    subprocess.run(["cargo", "update", "-p", "ndk-build2", "--precise", dep["version"]], cwd=packager, check=True)
    subprocess.run(["cargo", "install", "--path", ".", "--locked", "--force"], cwd=packager, check=True)
