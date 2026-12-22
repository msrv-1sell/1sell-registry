# Манифест витрины GitSell · GitSell storefront manifest

[English](#publisher-and-agent-workflow)

Положите [манифест](examples/external-storefront/1sell.storefront.json) в корень репозитория под именем `1sell.storefront.json` и проверьте его перед коммитом. Это обычный UTF-8 JSON размером до 64 КиБ. Укажите целое `schema_version: 1`, идентификатор и точную версию приложения, три булевых признака и способ хранения. Для каждого из пяти описаний нужны строки `ru` и `en` длиной от 1 до 1200 знаков. Лишние и повторные ключи отклоняются.

ИИ-агент сначала сверяет фактическое размещение и доступные операции по коду, инструкции издателя и подтверждённым условиям. Для каждого языка он описывает, где хранятся дополнительные данные, что сохранится и перестанет отображаться при смене, что случится при окончании доступа, кто и когда может удалить данные и как получить доступную копию заранее. Если срок, ответственное лицо или выгрузка неизвестны, это указывается прямо. В манифест включается обычный текст без разметки, ссылок, данных покупателей и секретов. Поле `verified` отсутствует. Источник версии — пакет или карточка этого же приложения.

```sh
python -B validate_storefront_manifest.py /path/to/1sell.storefront.json
```

Для GitSell действуют идентификаторы 098, включая начальную цифру у `1sell-storefront`. Для передачи в Core действуют пары из каталога. У приложения и встроенного шаблона `starter-basic` разные идентичности. Основной каталог по-прежнему поставляется в `storefronts.json`.

## Сверка и подготовка кандидата

Поставщик открывает файл в кабинете GitSell, проверяет отличия, подтверждает точный источник и разрешает передачу в реестр для допустимой пары. Команда `compare` только читает сохранённое публичное описание и файл на точном коммите GitHub. Команда `prepare` читает свежий `GET /api/storefronts/{repo_id}/registry` в нужном регионе и сверяет его с GitHub и [независимым допуском совместимости](reviews/forma-tech.json). GitHub читается по точному коммиту, его корневому дереву и обычному blob. Для файла проверяются размер и SHA-256 исходных байтов. [Деревья GitHub API](https://docs.github.com/en/rest/git/trees#get-a-tree) · [Файлы GitHub API](https://docs.github.com/en/rest/git/blobs#get-a-blob)

Допуск закрепляет регион, карточку GitSell, идентификаторы репозитория и автора GitHub, коммит, SHA манифеста, пару каталога и совместимость. GitSell проверяет своего текущего владельца на сервере. Когда допуск дополнительно закрепляет его локальный `owner_id`, передайте полученный штатным способом закрытый `/export` через `--owner-export FILE`. Локальный `owner_id` и публичный `github_owner_id` проверяются как разные значения. Сырые закрытые ответы оставляйте в защищённом временном каталоге.

```sh
python -B sync_storefront_policy.py compare tech msrv-1sell/1sell-storefront-independent-demo a28850636e320e998ae4ee11eb238c2193c91c9d
work=$(mktemp -d)
python -B sync_storefront_policy.py prepare --review reviews/forma-tech.json \
  --candidate "$work/storefront-policies.json"
```

Для согласованной пары команда сообщает имена изменённых полей и записывает снимок только в новый файл. Отчёт `not_shared` означает, что подтверждённая декларация не доступна для передачи. `source_stale` требует новой проверки поставщиком. `catalog_review_required` направляет неизвестный идентификатор или версию на рассмотрение для включения в каталог. `release_review_required` показывает новую подтверждённую версию или изменившийся коммит либо файл для повторной независимой приёмки. Эти состояния не создают файла кандидата. Для нового идентификатора поставщик также проходит обычное рассмотрение карточки по [руководству каталога](STOREFRONTS.md). GitSell-отметка выводится в отчёте отдельно. Отметку реестра подтверждает отдельная проверка поставки 1sell. Core принимает новый снимок отдельно.

Workflow `Reconcile confirmed storefront policies` ежедневно и по ручному запуску проверяет все записи из `reviews/*.json`. По каждому источнику он сохраняет отдельный отчёт и при наличии отдельный кандидат. Закрытые экспорты в этот workflow не передаются. Встроенный токен с правом чтения используется только для запросов к публичному GitHub API. Запрос публичного GitSell не получает токена. Тот же запуск локально доступен как `python -B sync_storefront_policy.py batch --reviews reviews --output "$work/public"`.

Ответ GitSell 503 даёт временный статус `source_unavailable` и ненулевой код для незавершённой сверки. Для этого источника сохраняется только отчёт. При одном корректном `Retry-After` от 1 до 86400 секунд отчёт указывает `retry_after_seconds` и ближайшее время `retry_at` в UTC. Для задержки до трёх секунд включительно выполняется один повтор. Более длительное ожидание остаётся для следующего запуска. Повторный 503 сохраняет только новую подсказку сервера. Тело ошибки не читается. Даже после успешного повтора команда сверяет все данные по обычным правилам.

## Publisher and agent workflow

Put the UTF-8 `1sell.storefront.json` at the repository root and validate it with the command above. Keep the exact application ID and version. GitSell accepts its declaration ID format. Core matches reviewed catalog versions separately.

An agent checks the actual code and publisher instructions before drafting. In both Russian and English, explain where extra data lives, what stays and disappears when switching, what expiry does, who may delete data and when, and how to obtain an available copy in time. State unknown facts explicitly. Include plain text only, within 1200 characters per translation. The publisher reviews the draft and confirms it in GitSell. Verification is decided separately.

The registry rechecks a confirmed export against a pinned GitHub commit, repository, author and manifest digest. New or incompatible versions go to review. A passing run can create a separate policy candidate. Core admission remains a separate decision and does not change purchase or installation rights.
