import copy
import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

# Тесты не требуют пользовательского .env или учетной записи МойСклад.
with patch.dict(os.environ, {"MS_STORES": "{}"}):
    from app.config import Config
    from app.service import StockService
    from app.ms_client import MSClient


def catalog_item(article, prices=None):
    return {
        "meta": {"href": f"entity/product/{article}"},
        "article": article,
        "name": f"Товар {article}",
        "uom": {"code": "055", "name": "м2"},
        "prices": prices or {},
    }


class StockServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        config = patch.multiple(
            Config,
            stores={"s1": "Уральская", "s2": "Лесная", "s3": "Новоселье"},
            contractor_inn="7806446322",
            contractor_name='ООО "Эталон-Паркет"',
            price_opt_id="opt",
            price_rrc_id="rrc",
        )
        config.start()
        self.addCleanup(config.stop)
        client = MSClient("test-token", session=Mock(closed=False))
        self.service = StockService(client)
        self.service.save_json = Mock()
        client = self.service.ms_client
        client.assortment = {
            "A": catalog_item("A", {
                "opt": {"value": 155000}, "rrc": {"value": 258099},
            }),
            "B": catalog_item("B", {"opt": {"value": 0}}),
            "C": catalog_item("C", {"rrc": {"value": None}}),
        }
        client.update_assortment = AsyncMock(return_value=client.assortment)
        client.get_stock_by_stores = AsyncMock(return_value=[])

    async def get_saved_result(self):
        result = await self.service.get_ms_stocks()
        self.assertIs(result, True)
        return self.service.save_json.call_args.args[0]

    async def test_unordered_rows_and_zero_stores_in_complete_result(self):
        self.service.ms_client.get_stock_by_stores.return_value = [
            {"assortmentId": "A", "storeId": "s2", "freeStock": 65.09},
            {"assortmentId": "B", "storeId": "s1", "freeStock": 2},
            {"assortmentId": "A", "storeId": "s3", "freeStock": 3.43},
            {"assortmentId": "B", "storeId": "s2", "freeStock": -10},
            {"assortmentId": "A", "storeId": "other", "freeStock": 99},
            {"assortmentId": "A", "storeId": None, "freeStock": -5},
            {"assortmentId": "deleted", "storeId": "s1", "freeStock": 12},
        ]
        before = copy.deepcopy(self.service.ms_client.assortment)
        result = await self.get_saved_result()

        self.assertEqual(set(result), {
            "last_modified", "contractor", "warehouses", "items",
        })
        datetime.strptime(result["last_modified"], "%Y-%m-%d %H:%M:%S")
        self.assertEqual(result["contractor"], {
            "inn": "7806446322", "name": 'ООО "Эталон-Паркет"',
        })
        self.assertEqual(result["warehouses"], [
            {"id": 1, "name": "Уральская", "address": ""},
            {"id": 2, "name": "Лесная", "address": ""},
            {"id": 3, "name": "Новоселье", "address": ""},
        ])
        self.assertEqual([i["article"] for i in result["items"]], ["A", "B", "C"])
        self.assertEqual(result["items"][0], {
            "article": "A", "name": "Товар A", "unit": "м2", "unit_okey": "055",
            "prices": {"opt": 1550, "rrc": 2580.99},
            "store": [
                {"warehouse_id": 1, "quantity": 0},
                {"warehouse_id": 2, "quantity": 65.09},
                {"warehouse_id": 3, "quantity": 3.43},
            ],
            "arrival": [],
        })
        self.assertEqual(result["items"][1]["store"], [
            {"warehouse_id": 1, "quantity": 2},
            {"warehouse_id": 2, "quantity": 0},
            {"warehouse_id": 3, "quantity": 0},
        ])
        self.assertTrue(all(s["quantity"] == 0 for s in result["items"][2]["store"]))
        self.assertTrue(all(i["arrival"] == [] for i in result["items"]))
        self.assertEqual(result["items"][1]["prices"], {"opt": 0, "rrc": 0})
        self.assertEqual(result["items"][2]["prices"], {"opt": 0, "rrc": 0})
        self.assertEqual(self.service.ms_client.assortment, before)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.service.ms_client.update_assortment.assert_awaited_once_with()
        self.service.ms_client.get_stock_by_stores.assert_awaited_once_with()

    async def test_empty_report_includes_all_catalog_items_with_zero_stock(self):
        result = await self.get_saved_result()
        self.assertEqual(len(result["items"]), 3)
        for item in result["items"]:
            self.assertEqual(len(item["store"]), 3)
            self.assertTrue(all(s["quantity"] == 0 for s in item["store"]))

    async def test_refresh_does_not_reuse_previous_stock(self):
        self.service.ms_client.get_stock_by_stores.side_effect = [
            [{"assortmentId": "A", "storeId": "s1", "freeStock": 10}], [],
        ]
        first = await self.get_saved_result()
        second = await self.get_saved_result()
        self.assertEqual(first["items"][0]["store"][0]["quantity"], 10)
        self.assertEqual(second["items"][0]["store"][0]["quantity"], 0)

    async def test_warehouse_count_comes_from_configuration(self):
        Config.stores = {f"s{i}": f"Склад {i}" for i in range(1, 5)}
        result = await self.get_saved_result()
        self.assertEqual([w["id"] for w in result["warehouses"]], [1, 2, 3, 4])
        for item in result["items"]:
            self.assertEqual([s["warehouse_id"] for s in item["store"]], [1, 2, 3, 4])

    async def test_null_stock_is_written_as_zero(self):
        self.service.ms_client.get_stock_by_stores.return_value = [
            {"assortmentId": "A", "storeId": "s1", "freeStock": None},
        ]
        result = await self.get_saved_result()
        self.assertEqual(result["items"][0]["store"][0]["quantity"], 0)

    async def test_report_failure_is_not_treated_as_zero_stock(self):
        self.service.ms_client.get_stock_by_stores.side_effect = RuntimeError("API unavailable")
        with self.assertRaisesRegex(RuntimeError, "API unavailable"):
            await self.get_saved_result()

    def test_file_creation_and_failed_replace_preserve_previous_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "export" / "stock.json"
            data = {"items": [{"name": "Товар"}]}
            StockService.save_json(self.service, data, filename=path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), data)
            with self.assertRaises(TypeError):
                StockService.save_json(self.service, {"invalid": object()}, filename=path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), data)
            self.assertEqual(list(path.parent.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
