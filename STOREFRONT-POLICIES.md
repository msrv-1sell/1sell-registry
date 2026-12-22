# Что происходит с данными витрины · Storefront lifecycle policies

[English](#integration-and-independent-authors)

Кабинет показывает политику до установки, смены и возврата к прежней витрине. Продавец видит последствия для текущей и выбранной версии, в том числе при окончании подписки. Действующий выбор, право публикации и реальные сроки берутся из API магазина и лицензии. Подтверждение относится к показанным версиям и точным текстам. Если они изменились, продавец подтверждает заново. Отмена сохраняет прежний выбор.

`storefront-policies.json` поставляется отдельно от `storefronts.json`. Идентификатор и версия должны точно совпасть. Если такой пары нет, показывайте «неизвестно» без подстановки записи другой версии. Версии можно хранить параллельно. Core отдаёт снимок только из доверенной поставки по `GET /seller/shops/{tenant_id}/appearance/storefront-policies` с правом чтения оформления этого магазина.

| Поле | Что поясняет |
|---|---|
| `saas`, `self_hosted` | Для какого способа установки предусмотрена эта версия. Фактический доступ проверяет Core. |
| `ai_ready` | Есть проверяемый способ подготовки дизайна ИИ-агентом для этой версии. Публикация остаётся за владельцем. |
| `verified` | Поставка этой версии проверена 1sell. Сторонний автор указывает `false`. |
| `storage` | Бизнес-данные хранит Core, есть внешнее хранилище или способ хранения неизвестен. Дополнительные файлы и различия в самостоятельной установке описываются отдельно. |
| `additional_data` | Что ещё создаётся или хранится и где. |
| `on_switch`, `on_expiry` | Что сохраняется и что уйдёт с витрины при смене, откате или окончании доступа. |
| `retention` | Какие данные могут быть удалены, кто этим распоряжается и когда. Неизвестные сроки и полномочия указываются явно. |
| `export_instructions` | Как получить доступную копию до смены, окончания доступа или удаления. Укажите неизвестные или отсутствующие способы. |

Все пять описаний содержат русский и английский текст. Укажите только способы переноса и выгрузки, которые действительно доступны. Для штатных витрин серверный слой витрины получает коммерческие данные через Core и обходится без собственной бизнес-БД. Сторонний поставщик выбирает стек. Для SaaS дополнительные данные изолируются в отдельном внешнем сервисе, Core остаётся источником коммерческих данных, а обмен идёт через API. Доступ к БД и админским операциям Core закрыт, служебные секреты остаются на сервере. При самостоятельной установке хостинг выбирает владелец.

В снимке Studio Pro привязан к фактической версии пакета `1.0.0`. Его запись описывает подготовленные режимы и правила жизненного цикла. Текущая карточка каталога остаётся демонстрационной до отдельного решения по поставке. Forma соответствует `independent-demo` версии `1.0.0` и работает как отдельная статическая витрина.

## Integration and independent authors

The seller reviews the current and target storefront policies before installing, switching or restoring a version. Current selection, deadlines and publishing rights come from the existing store and licensing APIs. The confirmation applies to the exact versions and policy text displayed. Ask again if either changes. Cancellation leaves the selection as it was.

Match the exact `id` and `version` in the trusted `storefront-policies.json` snapshot. If there is no match, show the policy as unknown. Earlier policy rows can coexist with newer ones. The catalog schema and its independent validation continue to use `storefronts.json`.

The four booleans describe deployment mode, agent workflow and verified 1sell release provenance. They grant no purchase or publishing rights. Third-party authors declare `verified: false`. Certification is optional for third-party publication. An external author can choose a stack. On SaaS, any additional data lives in an isolated external service. Core supplies commercial data over its APIs without database access, administrative rights or service credentials in the browser.

Describe where additional data lives, what stays available and stops appearing on a switch or expiry, who can delete it and when, and how the seller can obtain any available copy beforehand. Use both `ru` and `en` in each text field. Mark unknown facts explicitly. Describe implemented transfers and export methods only. Keep the two texts plain and omit shop-specific values.

[The external policy example](examples/external-storefront/policy.json) is illustrative. For an actual submission, copy it and use the exact ID and version agreed independently for the card. Validate the original submitted file before review and include it in the Core snapshot only through the trusted update process.

```bash
python validate_storefront_policies.py
python validate_storefront_policies.py --submission example-external 1.0.0 examples/external-storefront/policy.json
sha256sum storefront-policies.json storefront-policies.schema.json
```

Pin the reviewed files by commit or digest. Local checks reject duplicate keys and duplicate release pairs, invalid fields or display text, identity substitution and third-party verification claims. Schema validation checks the document format. Release verification still requires independent provenance and review of the submitted facts.
