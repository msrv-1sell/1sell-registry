import copy
import json
from pathlib import Path
import tempfile
import unittest

from validate_storefront_manifest import LIMIT, MANIFEST_NAME, InvalidManifest, manifest_value, read_bounded
from validate_storefront_policies import TEXT_FIELDS
from validate_storefronts import ROOT


EXAMPLE = ROOT / "examples/external-storefront" / MANIFEST_NAME


def encoded(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


class StorefrontManifestTests(unittest.TestCase):
    def setUp(self):
        self.raw = read_bounded(EXAMPLE)
        self.example = manifest_value(self.raw)

    def test_accepts_098_ids_and_semver(self):
        for storefront, version in (("1sell-storefront", "0.1.0"), ("a", "1.0.0-rc.2+001"),
                                   ("demo.site_v2", "1.0.0-01x")):
            data = {**self.example, "id": storefront, "version": version}
            self.assertEqual(manifest_value(encoded(data)), data)

    def test_identity_types_and_unsupported_keys(self):
        for key, value in (("id", "example-external\n"), ("id", "Example"), ("id", "a/" + "b"),
                           ("version", "1.0.0-01"), ("version", "1.0"), ("version", "1.0.0\n"),
                           ("storage", "postgresql"), ("saas", 1), ("self_hosted", "false"),
                           ("ai_ready", None), ("verified", False), ("schema_version", 1.0),
                           ("schema_version", True), ("schema_version", 2), ("country", ["RU"])):
            with self.subTest(key=key, value=value), self.assertRaises(InvalidManifest):
                manifest_value(encoded({**self.example, key: value}))
        with self.assertRaises(InvalidManifest):
            manifest_value(encoded({key: value for key, value in self.example.items() if key != "on_expiry"}))

    def test_plain_bilingual_text_and_boundaries(self):
        for key in TEXT_FIELDS:
            for value in ("", " ", "word\n", " string", "＜b＞", "[link](elsewhere)", "https://example.test",
                          "Next.js", "✱", "Some\u202e text", "An API key", "a " * 600 + "a"):
                with self.subTest(key=key, value=value[:30]), self.assertRaises(InvalidManifest):
                    doc = copy.deepcopy(self.example)
                    doc[key]["en"] = value
                    manifest_value(encoded(doc))
        doc = copy.deepcopy(self.example)
        doc["retention"] = {"ru": "а" * 1200, "en": "x"}
        self.assertEqual(manifest_value(encoded(doc)), doc)
        doc["retention"].pop("en")
        with self.assertRaises(InvalidManifest):
            manifest_value(encoded(doc))

    def test_duplicate_keys_utf8_byte_limit_and_regular_files(self):
        padded = self.raw + b" " * (LIMIT - len(self.raw))
        self.assertEqual(manifest_value(padded), self.example)
        for raw in (padded + b" ", b"\xef\xbb\xbf" + self.raw, b"\xff", b'{"a":NaN}',
                    self.raw.replace(b'"schema_version": 1,', b'"schema_version": 0, "schema_version": 1,'),
                    self.raw.replace(b'"on_switch": {', b'"on_switch": {"en":"duplicate",')):
            with self.assertRaises(InvalidManifest):
                manifest_value(raw)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / MANIFEST_NAME
            path.write_bytes(padded)
            self.assertEqual(read_bounded(path), padded)
            alias = path.with_suffix(".alias")
            alias.symlink_to(path)
            with self.assertRaises(OSError):
                read_bounded(alias)
            path.write_bytes(padded + b" ")
            with self.assertRaises(InvalidManifest):
                read_bounded(path)
