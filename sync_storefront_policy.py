"""Reconcile a confirmed GitSell publisher manifest and stage a separate Core candidate."""

import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from time import sleep
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from validate_storefront_manifest import (
    LIMIT, MANIFEST_NAME, InvalidManifest, decode_json, manifest_value, read_bounded,
)
from validate_storefront_policies import SNAPSHOT, VERIFIED_RELEASES, validate as validate_policies
from validate_storefronts import ROOT, validate as validate_catalog


EXPORT_SCHEMA = "gitsell.storefront-policy-export.v1"
REVIEW_SCHEMA = "1sell.storefront-import-review.v1"
IDENTITY_FIELDS = {"region", "repo_id", "github_repository_id", "github_full_name", "github_owner_id",
                   "github_owner_login"}
RELEASE_FIELDS = {"commit_sha", "manifest_sha256"}
SOURCE_FIELDS = IDENTITY_FIELDS | RELEASE_FIELDS
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}")
COMMIT = re.compile("[0-9a-f]{40}")
SHA256 = re.compile("[0-9a-f]{64}")
CATALOG = ROOT / "storefronts.json"
SITES = {"tech": "https://gitsell.tech", "ru": "https://gitsell.ru"}
PUBLIC_CARDS = {"tech": "/api/tech-repositories/", "ru": "/api/repositories/"}
GITHUB = "https://api.github.com/repos/"
RESPONSE_LIMIT = 1024 * 1024
GITSELL_MAX_RETRY_DELAY = 86_400
GITSELL_INLINE_RETRY_LIMIT = 3
READ_ERRORS = (OSError, ValueError, KeyError, TypeError, RecursionError)


class Rejected(ValueError):
    """Source data failed reconciliation."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def require(value, reason):
    if not value:
        raise Rejected(reason)


def exact(value, fields, reason):
    require(isinstance(value, dict) and value.keys() == fields, reason)


def positive(value):
    return type(value) is int and 0 < value < 2**63


def matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def get_json(url):
    headers = {"Accept": "application/json", "User-Agent": "1sell-storefront-registry", "Cache-Control": "no-cache"}
    if url.startswith(GITHUB) and (token := os.getenv("ONESELL_REGISTRY_GITHUB_TOKEN")):
        headers["Authorization"] = "Bearer " + token
    request = Request(url, headers=headers)
    with build_opener(NoRedirect()).open(request, timeout=12) as response:
        raw = response.read(RESPONSE_LIMIT + 1)
    require(len(raw) <= RESPONSE_LIMIT, "source response is too large")
    return decode_json(raw)


def github_manifest(full_name, commit):
    require(matches(REPOSITORY, full_name) and matches(COMMIT, commit), "invalid GitHub repository or commit")
    url = GITHUB + full_name
    repo = get_json(url)
    require(repo["full_name"] == full_name and repo["private"] is False
            and positive(repo["id"]) and positive(repo["owner"]["id"]), "unexpected GitHub repository")
    revision = get_json(f"{url}/git/commits/{commit}")
    tree_sha = revision["tree"]["sha"]
    require(revision["sha"] == commit and matches(COMMIT, tree_sha), "unexpected GitHub commit")
    tree = get_json(f"{url}/git/trees/{tree_sha}")
    require(tree["sha"] == tree_sha and tree["truncated"] is False, "incomplete GitHub root tree")
    entries = [item for item in tree["tree"] if item["path"] == MANIFEST_NAME]
    require(len(entries) == 1, "root manifest is absent or ambiguous")
    entry = entries[0]
    require(entry["type"] == "blob" and entry["mode"] in {"100644", "100755"}
            and positive(entry["size"]) and entry["size"] <= LIMIT and matches(COMMIT, entry["sha"]),
            "root manifest must be a regular file within 64 KiB")
    blob = get_json(f"{url}/git/blobs/{entry['sha']}")
    require(blob["sha"] == entry["sha"] and blob["size"] == entry["size"] and blob["encoding"] == "base64",
            "GitHub manifest blob differs from the root tree")
    raw = base64.b64decode(blob["content"].replace("\n", ""), validate=True)
    require(len(raw) == entry["size"], "GitHub manifest blob has the wrong size")
    require(repo["owner"]["login"] == full_name.split("/")[0], "GitHub author differs from the repository owner")
    return {"repository_id": repo["id"], "owner_id": repo["owner"]["id"], "owner_login": repo["owner"]["login"]}, raw


def manifest_policy(raw):
    manifest = manifest_value(raw)
    return {key: value for key, value in manifest.items() if key != "schema_version"}


def confirmed_policy(raw):
    require(isinstance(raw, dict) and type(raw.get("verified")) is bool, "invalid saved GitSell policy")
    return {key: value for key, value in raw.items() if key != "verified"}


def differences(first, second):
    return sorted(key for key in first.keys() | second.keys() if key not in first or key not in second
                  or type(first[key]) is not type(second[key]) or first[key] != second[key])


def verify_review(review):
    fields = SOURCE_FIELDS | {"schema", "id", "version", "compatibility"}
    if "owner_id" in review:
        fields.add("owner_id")
        require(positive(review["owner_id"]), "invalid reviewed GitSell owner")
    exact(review, fields, "invalid independent review record")
    require(review["schema"] == REVIEW_SCHEMA and review["region"] in SITES
            and all(positive(review[field]) for field in ("repo_id", "github_repository_id", "github_owner_id"))
            and matches(REPOSITORY, review["github_full_name"]) and matches(COMMIT, review["commit_sha"])
            and matches(SHA256, review["manifest_sha256"])
            and review["github_owner_login"] == review["github_full_name"].split("/")[0],
            "invalid reviewed repository identity")


def verify_export(review, export, owner_export):
    fields = SOURCE_FIELDS | {"schema", "purpose", "policy"}
    exact(export, fields, "invalid GitSell registry response")
    require(export["schema"] == EXPORT_SCHEMA and export["purpose"] == "storefronts", "unexpected source schema or purpose")
    require(all(type(export[key]) is type(review[key]) and export[key] == review[key] for key in IDENTITY_FIELDS),
            "confirmed source differs from the independent review")
    require(matches(COMMIT, export["commit_sha"]) and matches(SHA256, export["manifest_sha256"]),
            "invalid confirmed commit or manifest digest")
    if owner_export is not None or "owner_id" in review:
        exact(owner_export, fields | {"owner_id"}, "expected a private GitSell owner export")
        require(positive(review.get("owner_id")) and type(owner_export["owner_id"]) is int
                and owner_export["owner_id"] == review["owner_id"]
                and canonical({key: owner_export[key] for key in fields}) == canonical(export),
                "private GitSell owner or declaration differs from the review")


def registry_export(review):
    return get_json(f"{SITES[review['region']]}/api/storefronts/{review['repo_id']}/registry")


def registry_retry_delay(headers):
    # GitSell b7f518a emits a single delay in decimal seconds.
    if headers is None:
        return None
    if hasattr(headers, "get_all"):
        values = headers.get_all("Retry-After", [])
    else:
        values = [headers.get("Retry-After")]
    raw = values[0] if len(values) == 1 else None
    if not matches(re.compile(r"[1-9][0-9]{0,4}"), raw):
        return None
    seconds = int(raw)
    return seconds if seconds <= GITSELL_MAX_RETRY_DELAY else None


def registry_source(review):
    source = {"region": review["region"], "repo_id": review["repo_id"]}
    retry = True
    while True:
        try:
            return registry_export(review), None
        except HTTPError as exc:
            if exc.code not in {404, 409, 503}:
                raise
            with exc:
                if exc.code == 404:
                    return None, {**source, "status": "not_shared"}
                if exc.code == 409:
                    return None, {**source, "status": "source_stale", "next": "supplier_confirmation_required"}
                delay = registry_retry_delay(exc.headers)
            report = {**source, "status": "source_unavailable", "next": "retry_later"}
            if delay is None:
                return None, report
            if not retry or delay > GITSELL_INLINE_RETRY_LIMIT:
                retry_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
                return None, {**report, "retry_after_seconds": delay,
                              "retry_at": retry_at.isoformat(timespec="microseconds").replace("+00:00", "Z")}
            retry = False
            sleep(delay)


def reconcile(review, export, github, raw, catalog, snapshot, *, owner_export=None):
    verify_review(review)
    verify_export(review, export, owner_export)
    require(github == {"repository_id": review["github_repository_id"], "owner_id": review["github_owner_id"],
                       "owner_login": review["github_owner_login"]}, "GitHub repository or author differs from the review")
    require(digest(raw) == export["manifest_sha256"], "manifest differs from the confirmed hash")
    policy = manifest_policy(raw)
    identity = (policy["id"], policy["version"])
    require(policy["id"] == review["id"], "publisher ID differs from the review")
    delta = differences(policy, confirmed_policy(export["policy"]))
    require(not (set(delta) - policy.keys()), "saved GitSell declaration has unexpected fields")
    require(not delta, "saved GitSell declaration differs from the manifest in: " + ", ".join(delta))

    require(not validate_catalog(catalog) and not validate_policies(snapshot, verified_releases=VERIFIED_RELEASES),
            "invalid bundled catalog or policy snapshot")
    cards = [card for card in catalog["items"] if (card["id"], card["version"]) == identity]
    report = {
        "id": identity[0], "version": identity[1], "commit_sha": export["commit_sha"],
        "manifest_sha256": export["manifest_sha256"], "gitsell_verified": export["policy"]["verified"],
        "registry_verified": False, "core_admission": "separate_review_required",
    }
    if not cards:
        return {**report, "status": "catalog_review_required",
                "previous_version": review["version"],
                "catalog_versions": [card["version"] for card in catalog["items"] if card["id"] == identity[0]]}, None
    if policy["version"] != review["version"] or any(review[key] != export[key] for key in RELEASE_FIELDS):
        return {**report, "status": "release_review_required", "previous_version": review["version"]}, None
    card = cards[0]
    require(card["distribution"] != "builtin" and card["compatibility"] == review["compatibility"],
            "reviewed release is incompatible with the catalog")

    candidate_policy = {**policy, "verified": False}
    old = next((row for row in snapshot["items"] if (row["id"], row["version"]) == identity), None)
    require(old is None or not old["verified"], "existing independently verified policy requires separate review")
    items = [candidate_policy if row is old else row for row in snapshot["items"]]
    if old is None:
        items.append(candidate_policy)
    candidate = {"schema_version": 1, "items": items}
    require(not validate_policies(candidate, verified_releases=VERIFIED_RELEASES), "candidate does not meet the registry schema")
    changes = differences(old or {}, candidate_policy)
    return {**report, "status": "changed" if changes else "unchanged", "changed_fields": changes}, candidate


def stage(path, raw):
    # A complete candidate appears at a new path only after validation.
    with tempfile.NamedTemporaryFile(dir=path.parent) as staged:
        staged.write(raw)
        staged.flush()
        os.fsync(staged.fileno())
        os.link(staged.name, path, follow_symlinks=False)


def prepare_review(review_path, candidate_path=None, owner_export_path=None):
    review = decode_json(read_bounded(review_path))
    verify_review(review)
    owner_export = decode_json(read_bounded(owner_export_path)) if owner_export_path is not None else None
    require("owner_id" not in review or owner_export is not None, "expected a private GitSell owner export")
    export, report = registry_source(review)
    if report is not None:
        return report
    verify_export(review, export, owner_export)
    github, raw = github_manifest(review["github_full_name"], export["commit_sha"])
    snapshot_raw = read_bounded(SNAPSHOT, RESPONSE_LIMIT)
    report, candidate = reconcile(review, export, github, raw, decode_json(read_bounded(CATALOG, RESPONSE_LIMIT)),
                                  decode_json(snapshot_raw), owner_export=owner_export)
    if candidate is not None and candidate_path is not None:
        data = (json.dumps(candidate, ensure_ascii=False, indent=2) + "\n").encode()
        stage(candidate_path, snapshot_raw if report["status"] == "unchanged" else data)
    return report


def prepare_batch(reviews, output):
    files = sorted(reviews.glob("*.json"))
    require(files, "no public review records found")
    require(all(path.stem not in {"", ".", ".."} for path in files), "invalid public review filename")
    output.mkdir(mode=0o700)
    failed = 0
    for path in files:
        folder = output / path.stem
        folder.mkdir(mode=0o700)
        try:
            report = prepare_review(path, folder / SNAPSHOT.name)
        except (Rejected, InvalidManifest) as exc:
            report = {"status": "rejected", "reason": str(exc)}
        except READ_ERRORS:
            # Do not publish untrusted response bodies or private review fields in CI artifacts.
            report = {"status": "rejected"}
        if report["status"] in {"rejected", "source_unavailable"}:
            failed += 1
        stage(folder / "report.json", canonical(report) + b"\n")
    return {"checked": len(files), "failed": failed}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    compare = commands.add_parser("compare", help="compare two public declarations without staging")
    compare.add_argument("region", choices=SITES)
    compare.add_argument("github_full_name")
    compare.add_argument("commit_sha")
    prepare = commands.add_parser("prepare", help="stage a candidate from a trusted review and confirmed GitSell export")
    prepare.add_argument("--review", type=Path, required=True)
    prepare.add_argument("--owner-export", type=Path)
    prepare.add_argument("--candidate", type=Path)
    batch = commands.add_parser("batch", help="reconcile each reviewed public source into a separate directory")
    batch.add_argument("--reviews", type=Path, required=True)
    batch.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    status = 0
    try:
        if args.command == "compare":
            github, raw = github_manifest(args.github_full_name, args.commit_sha)
            policy = manifest_policy(raw)
            card = get_json(SITES[args.region] + PUBLIC_CARDS[args.region] + args.github_full_name)
            require(card.get("is_storefront") is True or card.get("purpose") == "storefronts",
                    "GitSell card is not a storefront")
            saved = confirmed_policy(card.get("storefront_policy"))
            # Report only field names defined by the manifest, even on a malformed public response.
            changed = differences(policy, saved)
            require(not (set(changed) - policy.keys()), "saved GitSell declaration has unexpected fields")
            catalog = decode_json(read_bounded(CATALOG, RESPONSE_LIMIT))
            matching_card = any((row["id"], row["version"]) == (policy["id"], policy["version"])
                                for row in catalog["items"])
            report = {"status": "different" if changed else "matching", "changed_fields": changed,
                      "id": policy["id"], "version": policy["version"], "github_repository_id": github["repository_id"],
                      "manifest_sha256": digest(raw),
                      "catalog": "exact_pair" if matching_card else "catalog_review_required"}
        elif args.command == "prepare":
            report = prepare_review(args.review, args.candidate, args.owner_export)
            status = int(report["status"] == "source_unavailable")
        else:
            report = prepare_batch(args.reviews, args.output)
            status = int(report["failed"] > 0)
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    except (Rejected, InvalidManifest) as exc:
        parser.exit(1, str(exc) + "\n")
    except READ_ERRORS:
        parser.exit(1, "Cannot read the storefront evidence or write a new candidate.\n")
    return status


if __name__ == "__main__":
    main()
