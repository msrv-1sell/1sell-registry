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
            self.assertEqual((card["package_version"], card["state"]), ("0.2.3", "paid_listing"))
            self.assertEqual(card["listings"], {"ru": f"https://gitsell.ru/msrv-1sell/1sell-connector-{name}"})

    def test_paid_listing_requires_its_confirmed_ru_card(self):
        paid = self.delivery["connectors"]["connector.ozon"]
        correct = paid["listings"]
        for listings in (
            None,
            {},
            {"ru": "https://gitsell.ru/other-publisher/1sell-connector-ozon"},
            {"ru": "https://gitsell.ru/msrv-1sell/1sell-connector-wildberries"},
            {"tech": "https://gitsell.tech/catalog/msrv-1sell/1sell-connector-ozon/"},
            {**correct, "tech": "https://gitsell.tech/catalog/msrv-1sell/1sell-connector-ozon/"},
        ):
            with self.subTest(listings=listings):
                if listings is None:
                    paid.pop("listings")
                else:
                    paid["listings"] = listings
                self.assertTrue(validate_delivery(self.delivery, self.registry, self.storefronts))

    def test_paid_listing_rejects_noncommercial_profiles(self):
        profile = next(card for card in self.registry["connectors"] if card["id"] == "connector.ozon")
        profile["license"]["type"] = "open-source"
        errors = validate_delivery(self.delivery, self.registry, self.storefronts)
        self.assertTrue(any(error.endswith("/state conflicts with its catalog profile") for error in errors))

    def test_paid_listing_requires_gitsell_as_provider(self):
        profile = next(card for card in self.registry["connectors"] if card["id"] == "connector.ozon")
        profile["license"].pop("provider")
        errors = validate_delivery(self.delivery, self.registry, self.storefronts)
        self.assertTrue(any(error.endswith("/state requires GitSell as the licensing provider") for error in errors))

    def test_sales_closed_remains_supported(self):
        self.delivery["connectors"]["connector.ozon"]["state"] = "sales_closed"
        self.assertEqual(validate_delivery(self.delivery, self.registry, self.storefronts), [])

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
                document["connectors"]["connector.ozon"]["state"] = "sales_closed"
                document["connectors"]["connector.ozon"].update(update)
                self.assertTrue(validate_delivery(document, self.registry, self.storefronts))

    def test_delivery_rejects_a_different_storefront_version(self):
        self.delivery["storefronts"]["studio-pro"]["version"] = "1.1.0"
        self.assertTrue(validate_delivery(self.delivery, self.registry, self.storefronts))
