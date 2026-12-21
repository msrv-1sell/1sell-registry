import copy
import unittest

from validate import ROOT, read_json, validate_delivery


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.registry = read_json(ROOT / "registry.json")
        self.storefronts = read_json(ROOT / "storefronts.json")
        self.delivery = read_json(ROOT / "delivery.json")

    def test_delivery_matches_the_published_profiles(self):
        self.assertEqual(validate_delivery(self.delivery, self.registry, self.storefronts), [])
        for name in ("ozon", "wildberries", "yandex-market"):
            card = self.delivery["connectors"][f"connector.{name}"]
            self.assertEqual((card["package_version"], card["state"]), ("0.2.3", "sales_closed"))
            self.assertEqual(card["listings"], {"ru": f"https://gitsell.ru/msrv-1sell/1sell-connector-{name}"})

    def test_delivery_rejects_non_card_links_and_wrong_profile_claims(self):
        for update in (
            {"listings": {"ru": "https://gitsell.ru/?platform=1sell"}},
            {"listings": {"ru": "https://github.com/msrv-1sell/1sell-connector-ozon"}},
            {"listings": {"tech": "https://gitsell.tech/catalog/msrv-1sell/.."}},
            {"listings": {"ru": "https://gitsell.ru/msrv-1sell/1sell-connector-ozon?token=synthetic"}},
            {"state": "public_source"},
            {"price": 1},
        ):
            with self.subTest(update=update):
                document = copy.deepcopy(self.delivery)
                document["connectors"]["connector.ozon"].update(update)
                self.assertTrue(validate_delivery(document, self.registry, self.storefronts))

    def test_delivery_rejects_a_different_storefront_version(self):
        self.delivery["storefronts"]["studio-pro"]["version"] = "1.1.0"
        self.assertTrue(validate_delivery(self.delivery, self.registry, self.storefronts))
