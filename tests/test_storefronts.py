import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from validate_storefronts import ROOT, add_card, read_json, validate

BASE = ROOT / "storefronts.json"
AUTHOR = ROOT / "examples" / "nordic-grid" / "card.json"


class StorefrontTests(unittest.TestCase):
    def setUp(self):
        self.catalog = read_json(BASE)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", ROOT / "validate_storefronts.py", *args],
            cwd=self.work,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )

    def test_release_snapshot(self):
        self.assertEqual(validate(self.catalog), [])
        by_id = {card["id"]: card for card in self.catalog["items"]}
        expected = {
            "starter-basic": ("builtin", "classic", "#2563eb", "standard"),
            "atelier-paper": ("community", "soft", "#9A3412", "editorial"),
            "studio-pro": ("commercial", "classic", "#4338CA", "editorial"),
            "independent-demo": ("community", None, None, None),
        }
        self.assertEqual(set(by_id), set(expected))
        for key, card in by_id.items():
            preset = card["preset"] or {}
            self.assertEqual(
                (
                    card["distribution"],
                    preset.get("theme"),
                    preset.get("accent"),
                    preset.get("layout"),
                ),
                expected[key],
            )
            self.assertEqual(
                card["kind"], "standalone" if key == "independent-demo" else "template"
            )
            self.assertEqual(card["languages"], ["ru", "en"])
            self.assertEqual(card["countries"], [])
            self.assertEqual(card["version"], "1.0.0")
        self.assertEqual(
            by_id["atelier-paper"], read_json(ROOT / "examples/atelier-paper/card.json")
        )

    def test_required_members_and_unrecognized_fields(self):
        for path in (
            (),
            ("items", 0),
            ("items", 0, "name"),
            ("items", 0, "description"),
            ("items", 0, "preset"),
        ):
            doc = copy.deepcopy(self.catalog)
            node = doc
            for key in path:
                node = node[key]
            for field in list(node):
                with self.subTest(path=path, missing=field):
                    value = node.pop(field)
                    self.assertTrue(validate(doc))
                    node[field] = value
            for extra in ("css", "html", "script", "url", "secret", "tenant_id"):
                with self.subTest(path=path, extra=extra):
                    node[extra] = "sentinel"
                    self.assertTrue(validate(doc))
                    del node[extra]

    def test_boundary_and_invalid_values(self):
        for version in (True, 1.0, "1", 2):
            self.assertTrue(validate({**self.catalog, "schema_version": version}))
        for field, variants in {
            "id": ["ab", "1abc", "Aaa", "a" * 65, "a_b", "a.б", "abc\n"],
            "version": ["1.0", "1.0.0-beta", "01.2.3", "１.0.0", "1.0.0\n", 1],
            "kind": ["remote", "standalone"],
            "distribution": ["unknown", "paid"],
            "countries": [["ZZ"], ["ru"], ["FI", "FI"]],
            "languages": [[], ["xx"], ["EN"], ["ru", "ru"]],
            "compatibility": ["appearance-v2", "appearance-v1\n", {}],
            "name": [{"ru": "Only"}, {"ru": " ", "en": "Example"}],
            "description": [{"ru": "Пример", "en": "Example", "de": "Beispiel"}],
            "publisher": [None, " ", " publisher ", "Name\t"],
            "license": [{"type": "MIT"}, " "],
            "preset": [None, {}, "classic"],
        }.items():
            for value in variants:
                with self.subTest(field=field, value=value):
                    doc = copy.deepcopy(self.catalog)
                    doc["items"][0][field] = value
                    self.assertTrue(validate(doc))
        for good in ("a-b", "a" + "9" * 63):
            self.catalog["items"][0]["id"] = good
            self.assertEqual(validate(self.catalog), [])

    def test_preset_closed_for_templates_and_null_for_apps(self):
        for field, value in (
            ("layout", "fixed"),
            ("theme", "custom"),
            ("accent", "#abc"),
            ("accent", "#12345678"),
            ("accent", "#AAbbCC\n"),
            ("accent", "var(--primary)"),
            ("accent", "blue"),
        ):
            with self.subTest(field=field, value=value):
                doc = copy.deepcopy(self.catalog)
                doc["items"][0]["preset"][field] = value
                self.assertTrue(validate(doc))
        self.catalog["items"][-1]["preset"] = self.catalog["items"][0]["preset"]
        self.assertTrue(validate(self.catalog))

    def test_unsafe_display_text_rejected_without_echoing_input(self):
        for field in ("name", "publisher", "description", "license"):
            for value in (
                "<script>alert(1)</script>",
                "https://example.invalid",
                "www.example.invalid",
                "javascript:alert(1)",
                "color:red",
                "background-image:url(x)",
                "onload=run",
                "Bearer synthetic",
                "api_key=synthetic",
                "sk-fake",
                "foo@example.invalid",
                "word\u202e",
                "＜script＞",
                "\ud800",
            ):
                with self.subTest(field=field, value=value):
                    doc = copy.deepcopy(self.catalog)
                    if field in ("name", "description"):
                        doc["items"][0][field]["en"] = value
                    else:
                        doc["items"][0][field] = value
                    errors = validate(doc)
                    self.assertTrue(errors)
                    self.assertNotIn(value, repr(errors))

    def test_strict_files_and_sanitized_errors(self):
        path = self.work / "source.json"
        for data in (
            b'{"items":[],"items":[]}',
            b'{"a":{"key":0,"key":1}}',
            b"NaN",
            b"Infinity",
            b"\xff",
        ):
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                read_json(path)
        path.write_text('{"items":[],"schema_version":1,"private-sentinel":"synthetic"}')
        result = self.cli(path)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("private-sentinel", result.stderr)
        self.assertNotIn("synthetic", result.stderr)

    def test_duplicate_ids_rejected_across_versions(self):
        for version in ("1.0.0", "2.0.0"):
            doc = copy.deepcopy(self.catalog)
            doc["items"].append({**doc["items"][0], "version": version})
            self.assertTrue(validate(doc))

    def test_independent_author_package_and_fifth_card_are_reproducible(self):
        original = BASE.read_bytes()
        package = self.work / "author.json"
        result = self.cli("--card", AUTHOR, "-o", package)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(read_json(package), {"schema_version": 1, "items": [read_json(AUTHOR)]})
        copies = []
        for directory in ("first", "second"):
            output = self.work / directory / "storefronts.json"
            output.parent.mkdir()
            result = self.cli(BASE, "--add-card", "nordic-grid", AUTHOR, "--output", output)
            self.assertEqual(result.returncode, 0, result.stderr)
            snapshot = read_json(output)
            self.assertEqual(validate(snapshot), [])
            self.assertEqual(snapshot["items"], self.catalog["items"] + [read_json(AUTHOR)])
            self.assertEqual(len(snapshot["items"]), 5)
            self.assertIn(hashlib.sha256(output.read_bytes()).hexdigest(), result.stdout)
            self.assertEqual(list(output.parent.iterdir()), [output])
            copies.append(output.read_bytes())
        self.assertEqual(*copies)
        self.assertEqual(BASE.read_bytes(), original)

    def test_identity_change_and_collision_never_write_output(self):
        source = self.work / "card.json"
        output = self.work / "candidate.json"
        for altered_id in ("another-unused-id", "starter-basic"):
            source.write_text(json.dumps({**read_json(AUTHOR), "id": altered_id}))
            result = self.cli(BASE, "--add-card", "nordic-grid", source, "-o", output)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output.exists())
        with self.assertRaises(ValueError):
            add_card(self.catalog, "starter-basic", source)
        source.write_text(json.dumps({**read_json(AUTHOR), "distribution": "builtin"}))
        with self.assertRaises(ValueError):
            add_card(self.catalog, "nordic-grid", source)
        source.write_text(json.dumps({**read_json(AUTHOR), "css": "injected"}))
        with self.assertRaises(ValueError):
            add_card(self.catalog, "nordic-grid", source)
        with self.assertRaises(ValueError):
            add_card({}, "nordic-grid", AUTHOR)
        source.unlink()
        source.symlink_to(AUTHOR)
        with self.assertRaises(ValueError):
            add_card(self.catalog, "nordic-grid", source)
        output.write_text("unchanged")
        result = self.cli(BASE, "--add-card", "nordic-grid", AUTHOR, "-o", output)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(output.read_text(), "unchanged")
