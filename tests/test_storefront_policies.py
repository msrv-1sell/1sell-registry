import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from validate_storefront_policies import SNAPSHOT, TEXT_FIELDS, VERIFIED_RELEASES, validate, validate_submission
from validate_storefronts import ROOT, read_json


class StorefrontPolicyTests(unittest.TestCase):
    def setUp(self):
        self.bundled = read_json(SNAPSHOT)
        self.example = read_json(ROOT / "examples/external-storefront/policy.json")

    def test_bundled_policies_cover_exact_catalog_releases(self):
        self.assertEqual(validate(self.bundled, verified_releases=VERIFIED_RELEASES), [])
        policies = {(item["id"], item["version"]): item for item in self.bundled["items"]}
        catalog = read_json(ROOT / "storefronts.json")
        self.assertEqual(set(policies), {(item["id"], item["version"]) for item in catalog["items"]})
        self.assertIsNone(policies.get(("studio-pro", "1.1.0")))
        self.assertEqual({key for key, row in policies.items() if row["verified"]}, VERIFIED_RELEASES)
        self.assertEqual(policies["independent-demo", "1.0.0"]["storage"], "external")
        self.assertFalse(policies["independent-demo", "1.0.0"]["saas"])

    def test_historical_pair_can_coexist_but_exact_pair_can_only_appear_once(self):
        duplicate = copy.deepcopy(self.example["items"][0])
        duplicate["retention"]["en"] = "The provider has no published retention schedule."
        self.example["items"].append(duplicate)
        self.assertIn("duplicates a storefront ID and version", "\n".join(validate(self.example)))
        duplicate["version"] = "0.9.0"
        self.assertEqual(validate(self.example), [])

    def test_shape_and_field_constraints(self):
        changes = (
            ("id", "example-external\n"),
            ("version", "1.0.0\n"),
            ("version", "1.00.0"),
            ("version", "1234567890.0.0"),
            ("saas", 1),
            ("self_hosted", None),
            ("ai_ready", "false"),
            ("verified", "false"),
            ("storage", "managed"),
            ("additional_data", {"ru": "Неизвестно."}),
            ("additional_data", {"ru": "Неизвестно.", "en": "Unknown.", "de": "Unbekannt."}),
            ("unknown_field", False),
        )
        for key, value in changes:
            with self.subTest(key=key, value=value):
                document = copy.deepcopy(self.example)
                document["items"][0][key] = value
                self.assertTrue(validate(document))
        for value in (True, 1.0, "1", 2):
            with self.subTest(schema_version=value):
                self.assertTrue(validate({**self.example, "schema_version": value}))
        self.example["items"][0].pop("verified")
        self.assertTrue(validate(self.example))

    def test_unsafe_text_in_every_display_field_is_rejected(self):
        values = (
            "  ", "text\n", "a" * 2049, "<img>", "＜img＞", "[link](elsewhere)", "**link**",
            "Shown at https://example.invalid", "Shown at example.invalid", "token should be hidden",
            "unexpected\u202e control",
        )
        for field in TEXT_FIELDS:
            for value in values:
                with self.subTest(field=field, value=value[:35]):
                    document = copy.deepcopy(self.example)
                    document["items"][0][field]["en"] = value
                    self.assertTrue(validate(document))

    def test_external_identity_and_verified_badge_cannot_be_substituted(self):
        self.assertEqual(validate_submission(self.example, "example-external", "1.0.0"), [])
        self.assertTrue(validate_submission(self.example, "example-external", "2.0.0"))
        self.assertTrue(validate_submission(self.example, "another-provider", "1.0.0"))
        item = self.example["items"][0]
        item["verified"] = True
        self.assertTrue(validate_submission(self.example, "example-external", "1.0.0"))
        item.update(id="starter-basic", version="1.0.0")
        self.assertTrue(validate_submission(self.example, "starter-basic", "1.0.0"))
        self.assertTrue(validate(self.bundled))

    def test_cli_rejects_duplicate_members_and_does_not_echo_unsafe_values(self):
        unsafe = "private-service.example"
        self.example["items"][0]["retention"]["en"] = unsafe
        with tempfile.TemporaryDirectory() as directory:
            submitted = Path(directory) / "policy.json"
            command = (
                sys.executable, "-B", str(ROOT / "validate_storefront_policies.py"),
                "--submission", "example-external", "1.0.0", str(submitted),
            )
            for content in (
                json.dumps(self.example),
                '{"schema_version":1,"schema_version":1,"items":[]}',
                '{"schema_version":1,"items":[NaN]}',
            ):
                submitted.write_text(content, encoding="utf-8")
                result = subprocess.run(command, capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 1)
                self.assertTrue(result.stderr)
                self.assertNotIn(unsafe, result.stderr + result.stdout)


if __name__ == "__main__":
    unittest.main()
