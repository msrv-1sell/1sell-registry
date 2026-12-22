import base64
import copy
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from email.message import Message
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import sync_storefront_policy as sync
from validate_storefronts import read_json


class StorefrontSyncTests(unittest.TestCase):
    def setUp(self):
        self.catalog = read_json(sync.CATALOG)
        self.snapshot = read_json(sync.SNAPSHOT)
        old = next(row for row in self.snapshot["items"] if row["id"] == "independent-demo")
        self.policy = {field: value for field, value in old.items() if field != "verified"}
        self.raw = sync.canonical({"schema_version": 1, **self.policy})
        source = dict(region="tech", repo_id=42, github_repository_id=6, github_owner_id=8, github_owner_login="fixture-shop",
                      github_full_name="fixture-shop/forma", commit_sha="a" * 40, manifest_sha256=sync.digest(self.raw))
        self.review = {**source, "schema": sync.REVIEW_SCHEMA,
                       "id": "independent-demo", "version": "1.0.0", "compatibility": "appearance-v1"}
        self.export = {**source, "schema": sync.EXPORT_SCHEMA, "purpose": "storefronts", "policy": {**self.policy, "verified": False}}
        self.github = {"repository_id": 6, "owner_id": 8, "owner_login": "fixture-shop"}

    def reconcile(self):
        return sync.reconcile(self.review, self.export, self.github, self.raw, self.catalog, self.snapshot)

    def change_policy(self, **fields):
        self.policy = {**self.policy, **fields}
        self.raw = sync.canonical({"schema_version": 1, **self.policy})
        self.export["policy"] = {**self.policy, "verified": False}
        self.review.update(manifest_sha256=sync.digest(self.raw), id=self.policy["id"], version=self.policy["version"])
        self.export["manifest_sha256"] = self.review["manifest_sha256"]

    @staticmethod
    def unavailable(*delays):
        class ErrorBody(BytesIO):
            def read(self, *_):
                raise AssertionError("The GitSell error body must not be read")

        headers = Message()
        for value in delays:
            headers["Retry-After"] = value
        url = "https://gitsell.tech/api/storefronts/42/registry"
        return HTTPError(url, 503, "internal-diagnostic-must-not-leak", headers, ErrorBody(b"private-sample"))

    def test_exact_match_and_diff_are_nonmutating(self):
        old = copy.deepcopy(self.snapshot)
        report, candidate = self.reconcile()
        self.assertEqual(report["status"], "unchanged")
        self.assertEqual(candidate, old)
        self.change_policy(retention={"ru": "Срок неизвестен.", "en": "Retention is unknown."})
        report, candidate = self.reconcile()
        self.assertEqual(report["changed_fields"], ["retention"])
        self.assertEqual(report["core_admission"], "separate_review_required")
        self.assertEqual(self.snapshot, old)
        self.assertEqual(candidate["items"][:-1], old["items"][:-1])

    def test_rejects_source_owner_repository_and_conflicting_publication(self):
        for field in sync.IDENTITY_FIELDS:
            previous = self.export[field]
            self.export[field] = "foreign" if isinstance(previous, str) else 99
            with self.subTest(field=field), self.assertRaisesRegex(sync.Rejected, "independent review"):
                self.reconcile()
            self.export[field] = previous
        self.github["owner_id"] = 99
        with self.assertRaisesRegex(sync.Rejected, "repository or author"):
            self.reconcile()
        self.github["owner_id"] = 8
        self.export["policy"]["retention"] = {"ru": "Изменено.", "en": "Changed."}
        with self.assertRaisesRegex(sync.Rejected, "differs from the manifest in: retention"):
            self.reconcile()
        self.export["policy"]["retention"] = self.policy["retention"]
        self.export["policy"]["self_hosted"] = 1
        with self.assertRaisesRegex(sync.Rejected, "self_hosted"):
            self.reconcile()

    def test_old_non_catalog_and_builtin_ids_do_not_replace_current_policy(self):
        for storefront, release in (("independent-demo", "0.9.0"), ("1sell-storefront", "0.1.0"),
                                   ("unlisted-storefront", "1.0.0")):
            with self.subTest(storefront=storefront, release=release):
                self.change_policy(id=storefront, version=release)
                report, candidate = self.reconcile()
                self.assertEqual(report["status"], "catalog_review_required")
                self.assertIsNone(candidate)
        self.change_policy(id="starter-basic", version="1.0.0")
        with self.assertRaisesRegex(sync.Rejected, "incompatible with the catalog"):
            self.reconcile()
        self.change_policy(id="independent-demo", version="1.0.0")
        self.review["compatibility"] = "incompatible-v2"
        with self.assertRaisesRegex(sync.Rejected, "incompatible with the catalog"):
            self.reconcile()

    def test_new_release_gets_review_report_even_when_its_catalog_pair_exists(self):
        reviewed = self.review.copy()
        self.change_policy(version="1.1.0")
        self.catalog["items"][-1] = {**self.catalog["items"][-1], "version": "1.1.0"}
        self.review = reviewed.copy()
        report, candidate = self.reconcile()
        self.assertEqual((report["status"], report["previous_version"], report["version"]),
                         ("release_review_required", "1.0.0", "1.1.0"))
        self.assertIsNone(candidate)
        self.change_policy(id="foreign")
        self.review = reviewed
        with self.assertRaisesRegex(sync.Rejected, "publisher ID differs"):
            self.reconcile()

    def test_distinguishes_private_gitsell_owner_from_public_github_author(self):
        self.review["owner_id"] = 11
        with self.assertRaisesRegex(sync.Rejected, "private GitSell owner export"):
            self.reconcile()
        private = {**self.export, "owner_id": 8}
        with self.assertRaisesRegex(sync.Rejected, "private GitSell owner"):
            sync.reconcile(self.review, self.export, self.github, self.raw, self.catalog, self.snapshot,
                           owner_export=private)
        private["owner_id"] = 11
        summary, _ = sync.reconcile(self.review, self.export, self.github, self.raw, self.catalog, self.snapshot,
                                    owner_export=private)
        self.assertEqual(summary["status"], "unchanged")

    def test_badge_does_not_transfer_from_gitsell(self):
        self.export["policy"]["verified"] = True
        report, candidate = self.reconcile()
        self.assertTrue(report["gitsell_verified"])
        self.assertFalse(report["registry_verified"])
        self.assertFalse(candidate["items"][-1]["verified"])

    def test_rejected_import_and_existing_output_leave_files_unchanged(self):
        bundled = sync.SNAPSHOT.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            review, out = (Path(tmp) / name for name in ("review.json", "candidate.json"))
            review.write_bytes(sync.canonical(self.review))
            args = ["prepare", "--review", str(review), "--candidate", str(out)]
            self.export["policy"]["id"] = "foreign"
            with patch.object(sync, "github_manifest", return_value=(self.github, self.raw)), \
                    patch.object(sync, "registry_export", return_value=self.export), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    sync.main(args)
                self.assertEqual(exc.exception.code, 1)
                self.assertFalse(out.exists())
                self.export["policy"]["id"] = "independent-demo"
                with redirect_stdout(StringIO()):
                    self.assertEqual(sync.main(args), 0)
                self.assertEqual(out.read_bytes(), bundled)
                out.write_bytes(b"existing file")
                with self.assertRaises(SystemExit):
                    sync.main(args)
                self.assertEqual(out.read_bytes(), b"existing file")
        self.assertEqual(sync.SNAPSHOT.read_bytes(), bundled)

    def test_registry_unshared_or_stale_never_fetches_github_or_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            review = Path(tmp) / "review.json"
            out = Path(tmp) / "candidate.json"
            review.write_bytes(sync.canonical(self.review))
            url = "https://gitsell.tech/api/storefronts/42/registry"
            for status, expected in ((404, "not_shared"), (409, "source_stale")):
                error = HTTPError(url, status, "synthetic", {}, None)
                printed = StringIO()
                with patch.object(sync, "get_json", side_effect=error) as fetch, redirect_stdout(printed):
                    self.assertEqual(sync.main(["prepare", "--review", str(review), "--candidate", str(out)]), 0)
                    fetch.assert_called_once_with(url)
                self.assertEqual(json.loads(printed.getvalue())["status"], expected)
                self.assertFalse(out.exists())

    def test_long_or_invalid_retry_after_leaves_a_safe_report_and_no_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            review, out = (Path(tmp) / name for name in ("review.json", "candidate.json"))
            review.write_bytes(sync.canonical(self.review))
            args = ["prepare", "--review", str(review), "--candidate", str(out)]
            for delays, expected in (((), None), (("3600",), 3600), (("86400",), 86400), (("86401",), None),
                                     (("1", "1"), None), (("999999999999999999999",), None), (("0",), None),
                                     (("Wed, 21 Oct 2015 07:28:00 GMT",), None), (("١",), None)):
                error = self.unavailable(*delays)
                printed = StringIO()
                before = datetime.now(timezone.utc)
                with self.subTest(delays=delays), patch.object(sync, "get_json", side_effect=error) as fetch, \
                        patch.object(sync, "sleep") as pause, redirect_stdout(printed):
                    self.assertEqual(sync.main(args), 1)
                    fetch.assert_called_once_with("https://gitsell.tech/api/storefronts/42/registry")
                    pause.assert_not_called()
                    self.assertTrue(error.fp.closed)
                    self.assertFalse(out.exists())
                    report = json.loads(printed.getvalue())
                    self.assertEqual(report["status"], "source_unavailable")
                    self.assertEqual(report["next"], "retry_later")
                    self.assertNotIn("internal-diagnostic-must-not-leak", printed.getvalue())
                    if expected is None:
                        self.assertNotIn("retry_at", report)
                        self.assertNotIn("retry_after_seconds", report)
                    else:
                        self.assertEqual(report["retry_after_seconds"], expected)
                        retry_at = datetime.fromisoformat(report["retry_at"])
                        self.assertLessEqual(before + timedelta(seconds=expected), retry_at)
                        self.assertLessEqual(retry_at, datetime.now(timezone.utc) + timedelta(seconds=expected))

    def test_short_retry_requires_a_fresh_confirmed_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            review, out = (Path(tmp) / name for name in ("review.json", "candidate.json"))
            review.write_bytes(sync.canonical(self.review))
            mock_error = self.unavailable("2")
            with patch.object(sync, "registry_export", side_effect=[mock_error, self.export]) as fetch, \
                    patch.object(sync, "sleep") as pause, \
                    patch.object(sync, "github_manifest", return_value=(self.github, self.raw)) as github:
                report = sync.prepare_review(review, out)
            self.assertEqual(report["status"], "unchanged")
            self.assertEqual(out.read_bytes(), sync.SNAPSHOT.read_bytes())
            self.assertEqual(fetch.call_count, 2)
            pause.assert_called_once_with(2)
            github.assert_called_once()

    def test_failed_short_retry_fails_batch_and_preserves_independent_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            reviews, out = (Path(tmp) / name for name in ("reviews", "reports"))
            reviews.mkdir()
            (reviews / "a.json").write_bytes(sync.canonical(self.review))
            second = {**self.review, "region": "ru", "repo_id": 25}
            (reviews / "b.json").write_bytes(sync.canonical(second))
            second_export = {**self.export, "region": "ru", "repo_id": 25}
            recorded = StringIO()
            with patch.object(sync, "registry_export", side_effect=[
                self.unavailable("1"), self.unavailable("3"), second_export,
            ]) as fetch, patch.object(sync, "sleep") as pause, \
                    patch.object(sync, "github_manifest", return_value=(self.github, self.raw)) as github, \
                    redirect_stdout(recorded):
                self.assertEqual(sync.main(["batch", "--reviews", str(reviews), "--output", str(out)]), 1)
            self.assertEqual(json.loads(recorded.getvalue()), {"checked": 2, "failed": 1})
            self.assertEqual(fetch.call_count, 3)
            pause.assert_called_once_with(1)
            github.assert_called_once()
            self.assertEqual(read_json(out / "a" / "report.json")["retry_after_seconds"], 3)
            self.assertEqual(sorted(path.name for path in (out / "a").iterdir()), ["report.json"])
            self.assertEqual((out / "b" / "storefront-policies.json").read_bytes(), sync.SNAPSHOT.read_bytes())

    def test_batch_isolates_two_public_sources_and_keeps_stale_source_without_candidate(self):
        atelier = {key: value for key, value in self.snapshot["items"][1].items() if key != "verified"}
        atelier["retention"] = {"ru": "Неизвестно.", "en": "Unknown."}
        second_raw = sync.canonical({"schema_version": 1, **atelier})
        second_review = {**self.review, "region": "ru", "repo_id": 25, "github_full_name": "fixture-shop/atelier",
                         "github_repository_id": 7, "manifest_sha256": sync.digest(second_raw), "id": "atelier-paper"}
        second_export = {key: second_review[key] for key in sync.SOURCE_FIELDS}
        second_export.update(schema=sync.EXPORT_SCHEMA, purpose="storefronts", policy={**atelier, "verified": False})
        second_github = {**self.github, "repository_id": 7}
        first_url = "https://gitsell.tech/api/storefronts/42/registry"
        second_url = "https://gitsell.ru/api/storefronts/25/registry"
        with tempfile.TemporaryDirectory() as tmp:
            reviews, output = Path(tmp) / "reviews", Path(tmp) / "report"
            reviews.mkdir()
            (reviews / "first-tech.json").write_bytes(sync.canonical(self.review))
            (reviews / "second-ru.json").write_bytes(sync.canonical(second_review))
            stale = HTTPError(second_url, 409, "synthetic", {}, None)
            with patch.object(sync, "get_json", side_effect=[self.export, stale]) as fetch, \
                    patch.object(sync, "github_manifest", return_value=(self.github, self.raw)) as github:
                self.assertEqual(sync.prepare_batch(reviews, output), {"checked": 2, "failed": 0})
                self.assertEqual([call.args[0] for call in fetch.call_args_list], [first_url, second_url])
                github.assert_called_once_with(self.review["github_full_name"], self.review["commit_sha"])
            first, second = output / "first-tech", output / "second-ru"
            self.assertEqual(read_json(first / "report.json")["status"], "unchanged")
            self.assertEqual((first / "storefront-policies.json").read_bytes(), sync.SNAPSHOT.read_bytes())
            self.assertEqual(read_json(second / "report.json")["next"], "supplier_confirmation_required")
            self.assertEqual(list(second.iterdir()), [second / "report.json"])
            passing = Path(tmp) / "both"
            with patch.object(sync, "get_json", side_effect=[self.export, second_export]), \
                    patch.object(sync, "github_manifest", side_effect=[(self.github, self.raw), (second_github, second_raw)]):
                self.assertEqual(sync.prepare_batch(reviews, passing), {"checked": 2, "failed": 0})
            candidate = read_json(passing / "second-ru" / "storefront-policies.json")
            self.assertEqual(candidate["items"][1]["retention"], atelier["retention"])
            self.assertEqual(candidate["items"][-1], self.snapshot["items"][-1])

    def test_unknown_data_is_not_treated_as_a_storage_or_retention_guarantee(self):
        self.change_policy(storage="unknown", retention={"ru": "Неизвестно.", "en": "Unknown."})
        report, candidate = self.reconcile()
        self.assertEqual(report["changed_fields"], ["retention", "storage"])
        policy = next(item for item in candidate["items"] if item["id"] == "independent-demo")
        self.assertEqual(policy["storage"], "unknown")
        self.assertEqual(policy["retention"], {"ru": "Неизвестно.", "en": "Unknown."})

    def test_github_reads_only_a_named_regular_blob_of_the_pinned_root(self):
        commit, tree, blob = "a" * 40, "b" * 40, "c" * 40
        repo = self.review["github_full_name"]
        entry = {"path": sync.MANIFEST_NAME, "type": "blob", "mode": "100644", "sha": blob, "size": len(self.raw)}
        responses = [
            {"id": 6, "owner": {"id": 8, "login": "fixture-shop"}, "private": False, "full_name": repo},
            {"sha": commit, "tree": {"sha": tree}},
            {"sha": tree, "truncated": False, "tree": [entry]},
            {"sha": blob, "encoding": "base64", "size": len(self.raw),
             "content": base64.encodebytes(self.raw).decode("ascii")},
        ]
        with patch.object(sync, "get_json", side_effect=responses) as fetch:
            self.assertEqual(sync.github_manifest(repo, commit), (self.github, self.raw))
            self.assertEqual([call.args[0] for call in fetch.call_args_list], [
                sync.GITHUB + repo, f"{sync.GITHUB}{repo}/git/commits/{commit}",
                f"{sync.GITHUB}{repo}/git/trees/{tree}", f"{sync.GITHUB}{repo}/git/blobs/{blob}",
            ])
        entry["mode"] = "120000"
        with patch.object(sync, "get_json", side_effect=responses) as fetch:
            with self.assertRaisesRegex(sync.Rejected, "regular file"):
                sync.github_manifest(repo, commit)
            self.assertEqual(fetch.call_count, 3)

    def test_batch_github_credential_is_never_sent_to_gitsell(self):
        requests = []

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def read(self, _limit):
                return b"{}"

        class Opener:
            def open(self, request, timeout):
                requests.append(request)
                return Response()

        with patch.dict(os.environ, {"ONESELL_REGISTRY_GITHUB_TOKEN": "synthetic-only"}), \
                patch.object(sync, "build_opener", return_value=Opener()):
            sync.get_json(sync.GITHUB + self.review["github_full_name"])
            sync.registry_export(self.review)
        self.assertEqual(requests[0].get_header("Authorization"), "Bearer synthetic-only")
        self.assertIsNone(requests[1].get_header("Authorization"))
