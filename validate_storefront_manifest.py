"""Validate a root 1sell.storefront.json publisher manifest without using the network."""

import argparse
from functools import lru_cache
import json
import os
from pathlib import Path
import stat

from jsonschema import Draft202012Validator

from validate_storefront_policies import TEXT_FIELDS
from validate_storefronts import ROOT, read_json, reject_constant, safe_text, unique_object


MANIFEST_NAME = "1sell.storefront.json"
LIMIT = 64 * 1024


class InvalidManifest(ValueError):
    """The input is unsafe or does not meet the publisher manifest contract."""


def decode_json(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)


def read_bounded(path, limit=LIMIT):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise InvalidManifest("expected a bounded regular file")
        raw = stream.read(limit + 1)
        if len(raw) != info.st_size:
            raise InvalidManifest("input size changed")
        return raw


@lru_cache(maxsize=1)
def validator():
    schema = read_json(ROOT / "storefront-manifest.schema.json")
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def manifest_value(raw):
    if not 0 < len(raw) <= LIMIT:
        raise InvalidManifest("manifest size must be 1–65536 bytes")
    try:
        document = decode_json(raw)
    except (ValueError, RecursionError):
        raise InvalidManifest("expected UTF-8 JSON with unique keys") from None
    errors = sorted({
        "schema rule /" + "/".join(map(str, error.absolute_schema_path)) + " failed"
        for error in validator().iter_errors(document)
    })
    if errors:
        raise InvalidManifest("\n".join(errors))
    if type(document["schema_version"]) is not int:
        raise InvalidManifest("schema_version must be an integer")
    for field in TEXT_FIELDS:
        for language in ("ru", "en"):
            if not safe_text(document[field][language]):
                raise InvalidManifest(f"/{field}/{language} requires plain display text")
    return document


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("file", nargs="?", type=Path, default=Path(MANIFEST_NAME))
    args = parser.parse_args(argv)
    try:
        manifest_value(read_bounded(args.file))
    except InvalidManifest as exc:
        parser.exit(1, str(exc) + "\n")
    except OSError:
        parser.exit(1, "Cannot read storefront manifest.\n")
    print("Storefront manifest is valid.")


if __name__ == "__main__":
    main()
