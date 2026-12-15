import copy
import unittest

from validate import ROOT, read_json, validate


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.document = read_json(ROOT / "fixtures" / "valid.json")

    def test_initial_catalog(self):
        document = read_json(ROOT / "registry.json")
        self.assertEqual(validate(document), [])
        by_id = {card["id"]: card for card in document["connectors"]}
        self.assertEqual(set(by_id), {f"connector.{name}" for name in
                                     ("ozon", "wildberries", "yandex-market", "1c", "example", "yookassa", "cdek")})
        self.assertEqual({name for name, card in by_id.items() if card["license"]["type"] == "commercial"},
                         {"connector.ozon", "connector.wildberries", "connector.yandex-market"})
        self.assertTrue(all(card["status"] == "preview" for card in by_id.values()))
        self.assertEqual(by_id["connector.1c"]["license"], {"type": "pending"})
        self.assertEqual(
            {name: card["repository"] for name, card in by_id.items() if "repository" in card},
            {f"connector.{name}": f"https://github.com/msrv-1sell/1sell-connector-{slug}"
             for name, slug in (("example", "template"), ("cdek", "cdek"), ("yookassa", "yookassa"))},
        )

    def test_pending_requires_preview_without_repository_or_provider(self):
        card = self.document["connectors"][0]
        repository = card.pop("repository")
        card.update(license={"type": "pending"}, status="preview")
        self.assertEqual(validate(self.document), [])
        for change in (
            {"status": "available"},
            {"repository": repository},
            {"license": {"type": "pending", "provider": "gitsell"}},
            {"license": {"type": "unknown"}},
        ):
            with self.subTest(change=change):
                document = copy.deepcopy(self.document)
                document["connectors"][0].update(change)
                self.assertTrue(validate(document))

    def test_test_checkout_profiles(self):
        document = read_json(ROOT / "registry.json")
        for short_id, category, capabilities in (
            ("yookassa", "payments", ["payments.create", "payments.refund", "payments.cancel"]),
            ("cdek", "shipping", ["shipping.quote", "shipping.pickup-points"]),
        ):
            with self.subTest(provider=short_id):
                card = next(card for card in document["connectors"] if card["id"] == "connector." + short_id)
                self.assertEqual((card["category"], card["countries"], card["runtime"], card["scope"]),
                                 (category, ["RU"], "core", "tenant"))
                self.assertEqual((card["publisher"], card["version"], card["status"]), ("1sell", "0.1.0", "preview"))
                self.assertEqual(card["license"], {"type": "open-source"})
                self.assertEqual(card["compatibility"], {"core": ">=0.1.39 <0.2.0", "connector_api": "1"})
                self.assertEqual(set(card["name"]), {"en", "ru"})
                self.assertEqual(card["permissions"], [])
                self.assertEqual(card["capabilities"], capabilities)

    def test_fixtures(self):
        self.assertEqual(self.document["connectors"][0]["name"], {"en": "External author example"})
        self.assertEqual(validate(self.document), [])
        for name in ("duplicate-id", "unsafe-repository"):
            with self.subTest(name=name):
                self.assertTrue(validate(read_json(ROOT / "fixtures" / f"{name}.json")))

    def test_rejects_bad_fields(self):
        for key, value in [
            ("id", "example"),
            ("version", "01.2.3"),
            ("version", "1.2.3-01"),
            ("version", "1.2.3\n"),
            ("name", {"ru": "Пример"}),
            ("countries", ["ZZ"]),
            ("languages", ["ru", "ru"]),
            ("runtime", "remote-service"),
            ("compatibility", {"core": "0.1.37", "connector_api": 1}),
            ("license", {"type": "open-source", "provider": "gitsell"}),
            ("repository", "https://user@example.com/connector"),
            ("repository", "http://example.com/connector"),
            ("secret", "synthetic-placeholder"),
        ]:
            with self.subTest(key=key):
                document = copy.deepcopy(self.document)
                document["connectors"][0][key] = value
                self.assertTrue(validate(document))


if __name__ == "__main__":
    unittest.main()
