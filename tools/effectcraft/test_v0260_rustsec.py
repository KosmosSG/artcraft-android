import unittest
from patch_v0260_rustsec import patch_candle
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
