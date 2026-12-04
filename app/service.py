from datetime import datetime
from zoneinfo import ZoneInfo

from app.config import Config
from app.ms_client import MSClient

import json
import os
import tempfile
from pathlib import Path


class StockService:
    def __init__(self, ms_client: MSClient):
        self.ms_client = ms_client
        self.assortment = None

    async def make_request(self, method: str, url: str, data=None):
        pass

    
    async def get_ms_stocks(self):
        await self.ms_client.update_assortment()
        assortment = self.ms_client.assortment

        # Config.stores: {UUID МойСклад: название}. ID файла — 1, 2, 3...
        warehouse_ids = {
            ms_id: number
            for number, ms_id in enumerate(Config.stores, start=1)
        }
        warehouses = [
            {"id": warehouse_ids[ms_id], "name": name, "address": ""}
            for ms_id, name in Config.stores.items()
        ]

        # Нули заранее не храним: они появятся при формировании store.
        stock_by_item = {}
        for row in await self.ms_client.get_stock_by_stores():
            item_id = row["assortmentId"]
            warehouse_id = warehouse_ids.get(row["storeId"])
            if warehouse_id is None or item_id not in assortment:
                continue

            quantity = row["freeStock"]
            if quantity is None:
                print(f"Пустое quantity в ассортементе {row["assortmentId"]}")
                stock_by_item.setdefault(item_id, {})[warehouse_id] = 0
                continue
            if quantity > 0:
                stock_by_item.setdefault(item_id, {})[warehouse_id] = quantity

        def get_price(prices, price_type_id):
            price = prices.get(price_type_id)
            if price is None or price.get("value") is None:
                return 0
            # МойСклад возвращает копейки, в итоговом файле нужны рубли.
            return price["value"] / 100

        items = []
        for item_id, item in assortment.items():
            quantities = stock_by_item.pop(item_id, {})
            items.append({
                "article": item["article"],
                "name": item["name"],
                "unit": item["uom"]["name"],
                "unit_okey": item["uom"]["code"],
                "prices": {
                    "opt": get_price(item["prices"], Config.price_opt_id),
                    "rrc": get_price(item["prices"], Config.price_rrc_id),
                },
                "store": [
                    {
                        "warehouse_id": warehouse_id,
                        "quantity": quantities.get(warehouse_id, 0),
                    }
                    for warehouse_id in warehouse_ids.values()
                ],
                "arrival": [],
            })

        raw_file = {
            "last_modified": datetime.now(
                ZoneInfo("Europe/Moscow")
            ).strftime("%Y-%m-%d %H:%M:%S"),
            "contractor": {
                "inn": Config.contractor_inn,
                "name": Config.contractor_name,
            },
            "warehouses": warehouses,
            "items": items,
        }

        self.save_json(raw_file)

        return True


    def save_json(self, data, filename=None):
        target = (
            Path(filename) if filename is not None
            else Path(__file__).resolve().parent.parent / "temp" / "stock.json"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=target.parent, delete=False,
            ) as file:
                temporary = Path(file.name)
                json.dump(data, file, ensure_ascii=False, indent=2)

            os.replace(temporary, target)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

