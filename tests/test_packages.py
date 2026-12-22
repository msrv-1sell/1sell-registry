"""Rebuild both source kits without access to files outside the archive."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
COMMON = {"LICENSE", "NOTICE.md", "requirements.txt"}
KITS = {
    "package.sh": {
        "README.md", "README.ru.md", "registry.json", "registry.schema.json", "validate.py",
        "fixtures/duplicate-id.json", "fixtures/unsafe-repository.json", "fixtures/valid.json",
        "tests/test_registry.py",
    },
    "package-storefronts.sh": {
        "STOREFRONTS.md", "storefronts.json", "storefronts.schema.json", "validate_storefronts.py",
        "examples/atelier-paper/card.json", "examples/nordic-grid/card.json", "tests/test_storefronts.py",
        "STOREFRONT-POLICIES.md", "storefront-policies.json", "storefront-policies.schema.json",
        "validate_storefront_policies.py", "examples/external-storefront/policy.json",
        "tests/test_storefront_policies.py",
        "STOREFRONT-MANIFEST.md", "storefront-manifest.schema.json", "validate_storefront_manifest.py",
        "sync_storefront_policy.py", "reviews/forma-tech.json", "examples/external-storefront/1sell.storefront.json",
        "tests/test_storefront_manifest.py", "tests/test_storefront_sync.py",
    },
}


class PackageTests(unittest.TestCase):
    def build(self, root, script, archive, *, success=True):
        result = subprocess.run(
            ["bash", str(root / script), str(archive)], capture_output=True,
            env={**os.environ, "PYTHON": sys.executable, "SOURCE_DATE_EPOCH": "0"},
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)

    def test_exact_contents_and_rebuild(self):
        for script, members in KITS.items():
            with self.subTest(script=script), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                archive = root / "kit.tar.gz"
                clean = root / "clean"
                self.build(ROOT, script, archive)
                with tarfile.open(archive, "r:gz") as kit:
                    self.assertCountEqual(kit.getnames(), COMMON | {script} | members)
                    for item in kit:
                        self.assertTrue(item.isfile())
                        data = kit.extractfile(item).read()
                        self.assertEqual(data, (ROOT / item.name).read_bytes())
                        path = clean / item.name
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
                rebuilt = root / "rebuilt.tar.gz"
                self.build(clean, script, rebuilt)
                self.assertEqual(archive.read_bytes(), rebuilt.read_bytes())
                self.build(clean, script, rebuilt, success=False)
                self.assertEqual(archive.read_bytes(), rebuilt.read_bytes())

    def test_license_and_notice_required_as_regular_files(self):
        for script, members in KITS.items():
            for name in ("LICENSE", "NOTICE.md"):
                with self.subTest(script=script, name=name), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp)
                    for member in COMMON | {script} | members:
                        (root / member).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(ROOT / member, root / member)
                    archive = root / "kit.tar.gz"
                    (root / name).unlink()
                    self.build(root, script, archive, success=False)
                    self.assertFalse(archive.exists())
                    (root / name).symlink_to(ROOT / name)
                    self.build(root, script, archive, success=False)
                    self.assertFalse(archive.exists())
