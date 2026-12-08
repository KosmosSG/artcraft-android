import unittest
from patch_v0260_rustsec import patch_candle, patch_npy, patch_pickle
import tomllib

MANIFEST = '''[package]
name = "candle-core"
version = "0.9.2"
[dependencies.zip]
version = "7.2.0"
default-features = false
[dependencies.memmap2]
version = "0.9"
'''

class SecurityPatchTests(unittest.TestCase):
    def test_only_zip_version_changes(self):
        got=tomllib.loads(patch_candle(MANIFEST))
        expected=tomllib.loads(MANIFEST)
        expected["dependencies"]["zip"]["version"]="=9.1.3"
        self.assertEqual(got,expected)
    def test_reject_unknown_candle_source_version(self):
        with self.assertRaises(AssertionError):
            patch_candle(MANIFEST.replace('version = "0.9.2"','version = "0.9.3"'))
    def test_reject_unexpected_zip_major(self):
        with self.assertRaises(AssertionError):
            patch_candle(MANIFEST.replace('version = "7.2.0"','version = "8.0.0"'))

    def test_npy_propagates_name_error_preserving_suffix(self):
        old = """let name = reader.name();
name.strip_suffix(NPY_SUFFIX).unwrap_or(name).to_owned()
let name = file.name();
name.strip_suffix(NPY_SUFFIX).unwrap_or(name).to_owned()
"""
        got = patch_npy(old)
        self.assertIn("let name = reader.name()?;", got)
        self.assertIn("let name = file.name()?;", got)
        self.assertEqual(got.count("unwrap_or(&name).to_owned()"), 2)
    def test_pickle_propagates_invalid_name(self):
        old = """.file_names()
        .map(|f| f.to_string())
        .collect::<Vec<String>>();"""
        got = patch_pickle(old)
        self.assertIn(".map(|f| f.map(|name| name.into_owned()))", got)
        self.assertIn(".collect::<std::result::Result<Vec<String>, _>>()?;", got)
    def test_fail_closed_on_archive_api_drift(self):
        for transform in (patch_npy, patch_pickle):
            with self.assertRaises(AssertionError):
                transform("unexpected source")
