"""Validate a storefront catalog or assemble one from declarative author cards."""

import argparse
import hashlib
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
# Restrict display text to prose. Credential detection is a lint, never proof of origin.
PUNCTUATION = frozenset(" .,!?'-+&\"·–—‑«»“”’")
UNSAFE = re.compile(
    r"\b[\w-]+[.][^\W\d_]{2,}\b|\b(?:password|passwd|secret|token|bearer|api[-_ ]?key|пароль|токен)\b"
    r"|\b(?:sk|pk|ghp|github[-_]pat|xox[bp])[-_]|\b[A-Za-z0-9_-]{32,}\b",
    re.IGNORECASE,
)


def unique_object(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError("duplicate object member")
        values[key] = value
    return values


def reject_constant(_value):
    raise ValueError("invalid JSON number")


def read_json(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected a regular file")
    return json.loads(
        path.read_bytes().decode("utf-8"),
        object_pairs_hook=unique_object,
        parse_constant=reject_constant,
    )


@lru_cache(maxsize=1)
def validator():
    schema = read_json(ROOT / "storefronts.schema.json")
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def safe_text(value):
    normalized = unicodedata.normalize("NFKC", value)
    return (
        value.isprintable()
        and value == value.strip()
        and not UNSAFE.search(normalized)
        and all(c in PUNCTUATION or unicodedata.category(c)[0] in "LMN" for c in normalized)
    )


def validate(document):
    # Only use trusted schema paths in errors. Submitted values may be sensitive.
    errors = {
        "schema rule /" + "/".join(map(str, error.absolute_schema_path)) + " failed"
        for error in validator().iter_errors(document)
    }
    if errors:
        return sorted(errors)
    if type(document["schema_version"]) is not int:
        return ["schema_version must be an integer"]
    seen = set()
    for index, card in enumerate(document["items"]):
        prefix = f"/items/{index}"
        if card["id"] in seen:
            errors.add(f"{prefix}/id is duplicated")
        seen.add(card["id"])
        # JSON Schema end anchors may also match before a final line break.
        for key in ("id", "version"):
            if card[key] != card[key].strip():
                errors.add(f"{prefix}/{key} contains whitespace")
        if card["preset"] and len(card["preset"]["accent"]) != 7:
            errors.add(f"{prefix}/preset/accent is invalid")
        for key in ("publisher", "license"):
            if not safe_text(card[key]):
                errors.add(f"{prefix}/{key} requires plain display text")
        for key in ("name", "description"):
            for language in ("ru", "en"):
                if not safe_text(card[key][language]):
                    errors.add(f"{prefix}/{key}/{language} requires plain display text")
    return sorted(errors)


def assemble(cards):
    return {"schema_version": 1, "items": [read_json(path) for path in cards]}


def add_card(catalog, expected_id, path):
    if validate(catalog):
        raise ValueError("invalid base catalog")
    card = read_json(path)
    if validate({"schema_version": 1, "items": [card]}):
        raise ValueError("invalid author card")
    if card["id"] != expected_id or card["distribution"] == "builtin":
        raise ValueError("unexpected author identity or distribution")
    candidate = {**catalog, "items": [*catalog["items"], card]}
    if validate(candidate):
        raise ValueError("duplicate storefront ID")
    return candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", nargs="?", type=Path)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument(
        "--card",
        action="append",
        type=Path,
        help="assemble a separate snapshot from one or more cards, in display order",
    )
    inputs.add_argument(
        "--add-card",
        nargs=2,
        metavar=("EXPECTED_ID", "CARD"),
        help="append one independent card to a reviewed catalog for local review",
    )
    parser.add_argument("-o", "--output", type=Path, help="write a new validated UTF-8 snapshot")
    args = parser.parse_args()
    if args.catalog and args.card:
        parser.error("Choose either a catalog or separate cards.")
    if args.add_card and not args.output:
        parser.error("--add-card requires a new --output path.")
    try:
        document = (
            assemble(args.card)
            if args.card
            else read_json(args.catalog or ROOT / "storefronts.json")
        )
        if args.add_card:
            try:
                document = add_card(document, args.add_card[0], Path(args.add_card[1]))
            except ValueError:
                parser.exit(
                    1, "Invalid catalog, invalid card, unexpected identity or duplicate ID.\n"
                )
        errors = validate(document)
        if errors:
            parser.exit(1, "\n".join(errors) + "\n")
        if args.output:
            data = (
                json.dumps(document, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
            ).encode()
            with args.output.open("xb") as stream:
                stream.write(data)
            print("Snapshot SHA-256", hashlib.sha256(data).hexdigest())
    except (OSError, ValueError, RecursionError, OverflowError):
        parser.exit(1, "Cannot read strict UTF-8 JSON or create a new output file.\n")
    print(f"Storefront catalog v1 validated ({len(document['items'])} items).")


if __name__ == "__main__":
    main()
