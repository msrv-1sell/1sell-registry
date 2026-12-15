"""Validate a 1sell registry with the bundled schema and unique connector IDs."""

import argparse
import json
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parent


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object member")
        result[key] = value
    return result


def invalid_constant(_value):
    raise ValueError("non-JSON numeric constant")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                      parse_constant=invalid_constant)


def validate(document):
    schema = read_json(ROOT / "registry.schema.json")
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    errors = []
    for error in validator.iter_errors(document):
        # Report schema-defined paths only; errors may contain arbitrary input values.
        field = "/".join(str(part) for part in error.absolute_schema_path)
        errors.append(f"schema rule {field} failed")
    if errors:
        return sorted(set(errors))

    seen = set()
    for index, connector in enumerate(document["connectors"]):
        connector_id = connector["id"]
        if connector_id in seen:
            errors.append(f"/connectors/{index}/id is duplicated")
        seen.add(connector_id)
        for field in ("id", "version", "repository"):
            if field in connector and connector[field] != connector[field].strip():
                errors.append(f"/connectors/{index}/{field} contains surrounding whitespace")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", nargs="?", type=Path, default=ROOT / "registry.json")
    args = parser.parse_args()
    try:
        document = read_json(args.registry)
        errors = validate(document)
    except (OSError, ValueError):
        parser.exit(1, "Registry could not be read as strict UTF-8 JSON.\n")
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")
    print(f"Registry v1 validated ({len(document['connectors'])} connectors).")


if __name__ == "__main__":
    main()
