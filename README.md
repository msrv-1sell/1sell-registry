# 1sell connector registry

This local v1 catalog describes integration profiles. `registry.json` contains one
profile for each stable connector ID. Its schema and validator run without Core,
GitSell, the storefront, or network access once `jsonschema` is installed.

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

Use the same epoch for repeated archives. The snapshot is suitable for local
validation. Confirm the registry's own license before public distribution.
The license entries in the catalog apply to the listed connectors.

Each card's `version` identifies the revision of the integration profile.
The connector package or extension has its own release version. A card
neither installs the package nor enables an integration.

`license.type: pending` means the license is unconfirmed. Such cards require
`status: preview` and must omit both `license.provider` and `repository`.
`schema_version` remains 1 and existing v1 examples remain valid. Update the
seller application's parser and any other strict readers to support `pending`
before importing a snapshot containing it. Older readers reject the new value.

`compatibility.core` is a range of Core
HTTP API versions, with 0.1.37 as the current baseline. `connector_api` is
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

## Add an independent connector

Use the open SDK and template to build a worker with its own Core channel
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

## Подключение самостоятельно написанного коннектора

1. Возьмите `connector.example` как пример карточки. Выберите свой стабильный
   `connector.<id>`, укажите издателя, фактические возможности и права.
   Удалите ссылку на шаблон или укажите проверенный публичный репозиторий
   своего коннектора. При неподтверждённой лицензии задайте `license.type`
   равным `pending`, оставьте `preview` и исключите `license.provider` и `repository`.
2. Запустите `python validate.py /path/to/registry.json`. Для новой карточки
   используйте `preview` до отдельной приёмки.
3. Подключите воркер на SDK к Core. Оператор выдаёт ключ очереди для одного
   магазина и канала. Если обработчик записывает данные, ему нужен отдельный
   ключ интеграции этого магазина. Синтетический шаблон работает без GitSell.
4. Запускайте проверку на локальных данных. Передавайте ключи через окружение
   воркера. В карточке и в примерах ключи отсутствуют.
