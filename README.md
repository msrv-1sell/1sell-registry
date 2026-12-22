# 1sell Registry

English · [Русский](README.ru.md) · [MIT](LICENSE) · [License scope](NOTICE.md)

Review connector profiles and storefront designs before integrating them with
1sell. Both catalogs use JSON and support offline validation. This repository
publishes metadata and tools. Deployment and access remain under the control
of each installation's operator.

| Catalog | Contents | Validation |
| --- | --- | --- |
| Connectors | Seven preview profiles, compatible API ranges and permissions | `python validate.py` |
| [Storefronts](https://github.com/msrv-1sell/1sell-registry/blob/main/STOREFRONTS.md) | Four cards, example presets and independent author instructions | `python validate_storefronts.py` |
| [Storefront policies](https://github.com/msrv-1sell/1sell-registry/blob/main/STOREFRONT-POLICIES.md) | Versioned notices on data, switching, expiry and export | `python validate_storefront_policies.py` |
| [Delivery](delivery.json) | Package versions, delivery state and ordinary regional GitSell cards | `python validate.py --delivery` |

## Quick start

From a fresh clone, use Python 3.11 and Bash. The full test suite also needs
GNU tar and gzip. The first dependency
installation needs a package index. The checks run locally without accounts,
credentials, a running Core instance or calls to providers.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python validate.py
python validate_storefronts.py
python -m unittest discover -s tests
```

The two source kits are separate. The following instructions cover connectors.
For storefronts use the guide linked above.

## Assemble and verify a local snapshot

From the registry directory, set `OUT` to an absolute output directory and
`WHEELHOUSE` to a local wheel directory with `jsonschema` and its dependencies.
The package script uses GNU tar and gzip. It copies the registry, schema,
validator, documentation and tests into a reproducible source archive.

```sh
mkdir -p "$OUT/registry"
SOURCE_DATE_EPOCH=0 bash package.sh "$OUT/registry-source.tar.gz"
tar -xzf "$OUT/registry-source.tar.gz" -C "$OUT/registry"
python -m venv "$OUT/registry-test"
"$OUT/registry-test/bin/python" -m pip install --no-index --find-links "$WHEELHOUSE" \
  -r "$OUT/registry/requirements.txt"
"$OUT/registry-test/bin/python" "$OUT/registry/validate.py"
"$OUT/registry-test/bin/python" "$OUT/registry/validate.py" "$OUT/registry/fixtures/valid.json"
(cd "$OUT/registry" && "$OUT/registry-test/bin/python" -m unittest discover -s tests -v)
```

Use a new archive path each time and the same epoch for reproducible builds.
Keep `LICENSE` and `NOTICE.md` in both kits. Catalog license fields describe
individual products, whose own terms apply separately.

## Reading a connector profile

Each card's `version` identifies the revision of the integration profile.
The connector package or extension has its own release version. A card
neither installs the package nor enables an integration.

`license.type: pending` means the license is unconfirmed. Such cards require
`status: preview` and must omit both `license.provider` and `repository`.
`schema_version` remains 1 and existing v1 examples remain valid. Update the
seller application's parser and any other strict readers to support `pending`
before importing a snapshot containing it. Older readers reject the new value.

`compatibility.core` is a range of Core HTTP API versions, with 0.1.37 as
the minimum for the original profiles. `connector_api` is
version 1. `name.en` is required. Consumers use the requested translation when
present and fall back to `en`. `preview` marks entries pending separate release and
acceptance. The ISO 3166-1 alpha-2 and ISO 639-1 code lists are embedded in the
schema. A connector with an empty `countries` list has global scope for country
filtering. Permissions name Core roles. Marketplace cards list `readwrite` for
data exchange and the alternative `connector:<channel>` roles used in queued
mode. Issue a queue key for the specific channel selected at runtime. The 1C
preview uses `write` for catalog, prices and stock export on 0.1.37. Order flows
for 1C depend on Core HTTP API 0.1.38 and separate acceptance. The registry
describes permissions without provisioning credentials or entitlements.

The YooKassa and CDEK preview cards require Core HTTP API 0.1.39 or later in
the 0.1 series. Their runtime is `core`. The operator sets up test profiles
in Core without queue keys. The catalog describes the products, and Core
reports the shop's test profile configuration status.

`repository` is optional and intended for a reviewed public HTTPS source URL.
The offline validator checks its URL shape. A reviewer must confirm public
visibility before including it. Keep credentials, private URLs, prices, and any
unsupported claims outside the catalog. Commercial marketplace cards name
GitSell as their licensing provider.

## Delivery metadata in the seller dashboard

Read `delivery.json` alongside the two catalogs from the same commit. Join
connectors by `id` and storefronts by `id` and `version`. `package_version`
is the connector artifact version. `listings` contains confirmed public
repository card URLs keyed by region. A missing entry conveys no delivery
state or link for that product or region.

| State | Action |
| --- | --- |
| `paid_listing` | Show “Paid connector · Terms and purchase on GitSell.ru” with the confirmed RU product card. |
| `sales_closed` | Show the closed status and link to the public information card for its region. |
| `unpublished` | Show preview information for the known version. |
| `test_only` | Link to the public card and offer test profile management when Core and the current user allow it. |
| `public_source` | Link to the developer template. |
| `builtin`, `community` | Offer a preview and follow Core's selection and authorization result. |
| `commercial_demo` | Offer a preview. Core decides whether the current shop can select the design. |
| `standalone_demo` | Link to the separate demo. |

`paid_listing` requires the confirmed GitSell.ru card for Ozon, Wildberries
or Yandex Market. License activation for these packages is available for
self-hosted 1sell installations. The dashboard loads this snapshot from its
local files. The GitSell card gives the current availability, prices and
purchase conditions. GitSell checks download rights. Use the connector profile
for compatibility, countries and permissions, and read the current shop's
configuration, entitlements and storefront availability from Core.

## Add an independent connector

Use the [SDK](https://github.com/msrv-1sell/1sell-connector-sdk) and
[template](https://github.com/msrv-1sell/1sell-connector-template)
to build a worker with its own Core channel
identifier. Copy the `connector.example` card into your local snapshot under
a new stable ID. Keep `name.en` and add other translations as needed. Set
country and language codes for the region you support, describe only
implemented capabilities and declare each Core role the worker uses. If the
worker processes jobs, the queue role must be `connector:<channel>`.
Remove the template's `repository` or replace it with a reviewed public URL
for your connector. Use `preview` pending acceptance.

Run `python validate.py /path/to/your/registry.json` against your local
snapshot. Core credentials and any grants for reading the new channel are
configured by the operator for the selected shop. Keep those values out of
the snapshot.
