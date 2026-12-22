# 1sell storefront catalog v1 · Каталог витрин

[English](#independent-author-guide) · [MIT](LICENSE) · [License scope / Границы лицензии](NOTICE.md)

Последствия смены витрины, окончания доступа и доступные способы выгрузки описаны в отдельном [снимке политик витрин](STOREFRONT-POLICIES.md).
Для импорта декларации из GitHub используйте [манифест поставщика](STOREFRONT-MANIFEST.md).

## Локальная поставка

В `storefronts.json` четыре демонстрационные карточки. Встроенный Starter Basic и бесплатный Atelier Paper доступны для выбора после серверной проверки. Studio Pro и отдельное приложение Independent Demo доступны для ознакомления. Каталог предназначен для кабинета продавца. Покупатель получает только опубликованное оформление от Core. Доступ к кабинету, право выбора и допустимое сочетание версии с шаблоном проверяет Core.

Схема, справочники стран ISO 3166-1 alpha-2 и языков ISO 639-1 входят в `storefronts.schema.json`. Для проверки достаточно Python 3.11 и зависимостей `requirements.txt`. Сеть, другие проекты, токены и сервисы 1sell не используются. Реестр коннекторов со своим `package.sh` поставляется отдельно.

### Сборка без сети

Выполните из каталога с этим документом. Укажите в `WHEELHOUSE` абсолютный путь к локальным wheel для jsonschema и его зависимостей. Для архива нужны GNU tar и gzip.

```bash
OUT="$(mktemp -d)"
python3.11 -m venv "$OUT/venv"
export PATH="$OUT/venv/bin:$PATH"
python -m pip install --no-index --find-links "$WHEELHOUSE" -r requirements.txt
python -m pip check
python validate_storefronts.py
python -m unittest discover -s tests -p test_storefronts.py
SOURCE_DATE_EPOCH=0 bash package-storefronts.sh "$OUT/storefront-kit.tar.gz"
mkdir "$OUT/clean"
tar -xzf "$OUT/storefront-kit.tar.gz" -C "$OUT/clean"
(cd "$OUT/clean" && SOURCE_DATE_EPOCH=0 bash package-storefronts.sh "$OUT/rebuilt.tar.gz")
cmp "$OUT/storefront-kit.tar.gz" "$OUT/rebuilt.tar.gz"
```

Архив включает только явно перечисленные файлы набора проверки. Для официального снимка из четырёх карточек передавайте проверенные исходные байты `storefronts.json` и их SHA-256. Пересериализация JSON изменяет хеш. Контрольная сумма воспроизводимой сборки зависит от входных данных и порядка карточек.

### Приём карточки независимого автора

1. Автор готовит один обычный UTF-8 файл JSON по образцу `examples/nordic-grid/card.json`. В нём нет внешних ресурсов и исполняемого кода. `examples/atelier-paper/card.json` воспроизводит уже принятую карточку. Повторное добавление того же ID отклоняется даже при другой версии.
2. Рецензент сверяет издателя, лицензию, страны и языки, отдельно согласует ожидаемый идентификатор. Текстовые поля допускают обычный текст без разметки, URL и стилей. Проверка типовых признаков секретов не заменяет просмотр всех значений. Авторские строки не подтверждают личность автора или права на публикацию.
3. Для проверки одного пакета флаг `--card` создаёт отдельный снимок из одной карточки. Чтобы принять новую карточку, передайте исходный файл автора и независимо согласованный ID через `--add-card`. Для этого режима требуется новый выходной файл. Операция проверяет исходный каталог, карточку и результат, исключает заявку стороннего автора на `builtin` и сохраняет порядок ранее принятых карточек. Существующие файлы не перезаписываются.

```bash
mkdir "$OUT/review"
card=examples/nordic-grid/card.json
python validate_storefronts.py --card "$card" -o "$OUT/nordic-grid-1.0.0.json"
python validate_storefronts.py storefronts.json --add-card nordic-grid "$card" \
  --output "$OUT/review/storefronts.json"
python validate_storefronts.py "$OUT/review/storefronts.json"
(cd "$OUT/review" && sha256sum storefronts.json > SHA256SUMS && sha256sum -c SHA256SUMS)
```

Получится новый файл с пятью карточками. Передайте его и хеш рецензенту Core. Для принятия требуется отдельное решение о включении именно этих байтов в проверенную поставку Core и проверка прав выбора. Автоматической публикации, выдачи лицензии, смены шаблона у продавцов или загрузки внешнего приложения нет. Закрытые каталоги не участвуют.

### Формат

Каждая запись имеет уникальный `id` из 3–64 строчных букв ASCII, цифр и дефисов с буквой в начале. Версия состоит из трёх десятичных чисел через точку. Издатель, лицензия, название и описание обязательны. Для названия и описания требуются обе строки `ru` и `en`. Пустой список стран означает все страны. Список языков непустой. Повторы и дополнительные поля недопустимы.

В версии `appearance-v1` шаблон содержит `preset` с темой `classic` или `soft`, цветом `#RRGGBB` и компоновкой `standard` или `editorial`. У отдельного приложения `preset` равен `null`. Редактор может изменить тему и цвет. Компоновку определяет Core по опубликованной паре идентификатора и версии.

## Independent author guide

The four reviewed listings are the seller catalog. Only free compatible templates can be selected. Commercial templates and standalone apps are previews. Every publisher except 1sell in this example is fictional. License labels describe the listings. Public distribution of the kit requires separate approval.

1. Copy `examples/nordic-grid/card.json` into a separate directory and edit the declarative fields. Choose a new stable lowercase ASCII ID and a three-part version. Include both Russian and English display strings, ISO country and language codes and a license. An empty country list means worldwide. Never include a URL, script, markup, stylesheet, customer detail or credential.
2. Use the offline setup above. Run `python validate_storefronts.py --card /path/to/card.json` to validate your submission. Share the single JSON card and evidence of authorship with the reviewer. Do not send code or private configuration.
3. The reviewer independently confirms the expected ID and checks publisher rights, licensing, display text and privacy. Use the `--add-card` command above with that agreed ID and the original author file. The tool rejects ID substitution, collisions and a third-party claim to built-in status. The new JSON file must have a fresh output path.
4. Send the reviewed snapshot and SHA-256 to the Core maintainer for independent review and pinning. This tool performs no deployment or activation. Keep user rights and layout decisions on the server.

For reproducible source archives use the same source files, GNU tar, gzip and epoch. The first command block rebuilds the kit from a clean directory and compares both archives byte for byte.
