"""Validate the bundled storefront policies or one independent author's policy."""

import argparse
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

from validate_storefronts import ROOT, read_json, safe_text

SNAPSHOT = ROOT / "storefront-policies.json"
VERIFIED_RELEASES = frozenset({("starter-basic", "1.0.0")})
TEXT_FIELDS = ("additional_data", "on_switch", "on_expiry", "retention", "export_instructions")


@lru_cache(maxsize=1)
def validator():
    schema = read_json(ROOT / "storefront-policies.schema.json")
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate(document, *, verified_releases=frozenset()):
    # Schema locations are safe to report even when the submitted text is sensitive.
    errors = {
        "schema rule /" + "/".join(map(str, error.absolute_schema_path)) + " failed"
        for error in validator().iter_errors(document)
    }
    if errors:
        return sorted(errors)
    if type(document["schema_version"]) is not int:
        return ["schema_version must be an integer"]
    seen = set()
    for index, item in enumerate(document["items"]):
        prefix = f"/items/{index}"
        release = (item["id"], item["version"])
        if release in seen:
            errors.add(f"{prefix} duplicates a storefront ID and version")
        seen.add(release)
        if item["verified"] and release not in verified_releases:
            errors.add(f"{prefix}/verified requires a reviewed 1sell release")
        for key in TEXT_FIELDS:
            for locale in ("ru", "en"):
                if not safe_text(item[key][locale]):
                    errors.add(f"{prefix}/{key}/{locale} requires plain display text")
    return sorted(errors)


def validate_submission(document, expected_id, expected_version):
    errors = validate(document)
    if errors:
        return errors
    items = document["items"]
    if len(items) != 1 or (items[0]["id"], items[0]["version"]) != (expected_id, expected_version):
        return ["expected exactly one policy for the independently agreed ID and version"]
    return []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submission", nargs=3, metavar=("ID", "VERSION", "FILE"),
                        help="validate an external policy against the agreed ID and version")
    args = parser.parse_args()
    try:
        if args.submission:
            expected_id, expected_version, path = args.submission
            errors = validate_submission(read_json(Path(path)), expected_id, expected_version)
        else:
            errors = validate(read_json(SNAPSHOT), verified_releases=VERIFIED_RELEASES)
    except (OSError, ValueError, RecursionError):
        parser.exit(1, "Cannot read storefront policies as UTF-8 JSON.\n")
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")
    print("Storefront policies are valid.")


if __name__ == "__main__":
    main()
