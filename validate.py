"""Validate a 1sell registry with the bundled schema and unique connector IDs."""

import argparse
import json
from pathlib import Path
import re

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parent
REPOSITORY_PATH = r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/(?!\.{1,2}(?:/|$))[A-Za-z0-9_.-]{1,100}"
LISTING_URLS = {
    "ru": re.compile(r"https://gitsell\.ru/" + REPOSITORY_PATH),
    "tech": re.compile(r"https://gitsell\.tech/catalog/" + REPOSITORY_PATH + "/"),
}
CONNECTOR_STATES = {
    "paid_listing": "commercial", "sales_closed": "commercial", "unpublished": "pending",
    "public_source": "open-source", "test_only": "open-source",
}
PAID_CONNECTOR_LISTINGS = {
    "connector.ozon": "https://gitsell.ru/msrv-1sell/1sell-connector-ozon",
    "connector.wildberries": "https://gitsell.ru/msrv-1sell/1sell-connector-wildberries",
    "connector.yandex-market": "https://gitsell.ru/msrv-1sell/1sell-connector-yandex-market",
}
STOREFRONT_STATES = {
    "builtin": ("template", "builtin"), "community": ("template", "community"),
    "commercial_demo": ("template", "commercial"), "standalone_demo": ("standalone", "community"),
}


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


def validate_delivery(document, registry, storefronts):
    if (not isinstance(document, dict) or set(document) != {"schema_version", "connectors", "storefronts"}
            or type(document["schema_version"]) is not int or document["schema_version"] != 1):
        return ["Invalid delivery catalog structure or version"]

    connectors = {card["id"]: card for card in registry["connectors"]}
    storefronts = {card["id"]: card for card in storefronts["items"]}
    errors = []
    for collection, cards, required, version_key, states in (
        ("connectors", connectors, {"package_version", "state"}, "package_version", CONNECTOR_STATES),
        ("storefronts", storefronts, {"version", "state"}, "version", STOREFRONT_STATES),
    ):
        entries = document[collection]
        if not isinstance(entries, dict):
            errors.append(f"/{collection} must be an object")
            continue
        for index, (entry_id, entry) in enumerate(entries.items()):
            field = f"/{collection}/{index}"
            if entry_id not in cards or not isinstance(entry, dict) or not required <= set(entry) <= required | {"listings"}:
                errors.append(f"{field} has an unknown profile or invalid fields")
                continue
            card = cards[entry_id]
            version, state = entry[version_key], entry["state"]
            if not isinstance(version, str) or not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version):
                errors.append(f"{field}/{version_key} must be a release version")
            metadata = card["license"]["type"] if collection == "connectors" else (card["kind"], card["distribution"])
            if not isinstance(state, str) or states.get(state) != metadata:
                errors.append(f"{field}/state conflicts with its catalog profile")
            if collection == "storefronts" and version != card["version"]:
                errors.append(f"{field}/version conflicts with its storefront version")
            if collection == "connectors" and state == "paid_listing":
                if card["license"].get("provider") != "gitsell":
                    errors.append(f"{field}/state requires GitSell as the licensing provider")
                card_url = PAID_CONNECTOR_LISTINGS.get(entry_id)
                if card_url is None or entry.get("listings") != {"ru": card_url}:
                    errors.append(f"{field}/listings must contain only the confirmed GitSell.ru card for this connector")
            elif "listings" in entry:
                listings = entry["listings"]
                if (state in ("unpublished", "commercial_demo") or not isinstance(listings, dict) or not listings
                        or any(region not in LISTING_URLS or not isinstance(url, str)
                               or not LISTING_URLS[region].fullmatch(url) for region, url in listings.items())):
                    errors.append(f"{field}/listings must contain public regional repository card URLs")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", nargs="?", type=Path, default=ROOT / "registry.json")
    parser.add_argument("--delivery", action="store_true", help="also validate the delivery catalog")
    args = parser.parse_args()
    try:
        document = read_json(args.registry)
        errors = validate(document)
        if not errors and args.delivery:
            errors = validate_delivery(read_json(ROOT / "delivery.json"), document,
                                       read_json(ROOT / "storefronts.json"))
    except (OSError, ValueError):
        parser.exit(1, "Registry could not be read as strict UTF-8 JSON.\n")
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")
    print(f"Registry v1 validated ({len(document['connectors'])} connectors).")


if __name__ == "__main__":
    main()
