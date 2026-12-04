from collections.abc import AsyncIterator
from typing import Any, TypedDict
from urllib.parse import urlsplit

from aiohttp import ClientSession

class AssortmentData(TypedDict):
    meta: dict[str, Any]
    article: str
    name: str
    prices: dict[str, dict[str, Any]]
    buyPrice: dict[str, Any] | None
    minPrice: dict[str, Any] | None
    uom: dict[str, str | None]


class StockRow(TypedDict):
    assortmentId: str
    storeId: str | None
    freeStock: float | None


class MSClient:
    BASE_URL = "https://api.moysklad.ru/api/remap/1.2"
    PAGE_SIZE = 1000

    def __init__(self, token_ms: str, session: ClientSession):
        self.token_ms = token_ms
        self.ms_headers = {
            "Authorization": f"Bearer {token_ms}",
            "Content-Type": "application/json",
            "Accept-Encoding": "gzip",
        }

        # Сессией владеет приложение. Клиент только использует общий пул.
        self.session = session
        self.assortment: dict[str, AssortmentData] = {}

    async def make_request(self, method: str, url: str, data=None, *, params=None):
        async with self.session.request(
            method=method, url=url, json=data, params=params,
            headers=self.ms_headers,
        ) as response:
            response.raise_for_status()
            return await response.json()

    @staticmethod
    def _entity_id(href: str) -> str:
        return urlsplit(href).path.rstrip("/").rsplit("/", 1)[-1]

    def get_assortment_by_id(self, assortment_id: str) -> AssortmentData | None:
        """Найти позицию по assortmentId из краткого отчета без запроса к API."""
        return self.assortment.get(assortment_id)

    async def _iter_rows(self, path: str, *, params=None) -> AsyncIterator[dict]:
        offset = 0
        while True:
            page = await self.make_request(
                "GET", f"{self.BASE_URL}/{path}",
                params={**(params or {}), "limit": self.PAGE_SIZE, "offset": offset},
            )
            rows = page["rows"]
            page_meta = page.get("meta", {})
            if not rows:
                if offset < page_meta.get("size", offset):
                    raise ValueError("МойСклад вернул пустую страницу до конца списка")
                break
            for row in rows:
                yield row

            offset += len(rows)
            if "size" in page_meta:
                if offset >= page_meta["size"]:
                    break
            elif not page_meta.get("nextHref") and len(rows) < self.PAGE_SIZE:
                break

    async def update_assortment(self) -> dict[str, AssortmentData]:
        """Обновить компактный кеш ассортимента, исключая услуги.

        Ключ — id позиции, совпадающий с assortmentId в bystore/current.
        Цены продажи индексируются по priceType.id, значения не пересчитываются.
        Предыдущий кеш заменяется только после успешной загрузки всех данных.
        """
        # Единицы загружаем одним справочником вместо отдельных запросов на товар.
        uoms = {}
        async for row in self._iter_rows("entity/uom"):
            uoms[row["id"]] = {"code": row.get("code"), "name": row.get("name")}

        assortment: dict[str, AssortmentData] = {}
        parents: dict[str, str] = {}
        async for row in self._iter_rows(
            "entity/assortment",
            params={
                "filter": "type=product;type=variant;type=bundle",
                "stockMode": "all",
            },
        ):
            item_id = row["id"]
            uom = row.get("uom") or {}
            if href := uom.get("meta", {}).get("href"):
                uom = uoms.get(self._entity_id(href), uom)

            assortment[item_id] = {
                "meta": row["meta"],
                "article": row.get("article") or "",
                "name": row["name"],
                "prices": {
                    price["priceType"]["id"]: price
                    for price in row.get("salePrices") or []
                },
                "buyPrice": row.get("buyPrice"),
                "minPrice": row.get("minPrice"),
                "uom": {"code": uom.get("code"), "name": uom.get("name")},
            }
            # Модификация ссылается на product, партия — на assortment.
            parent = row.get("product") or row.get("assortment") or {}
            if href := parent.get("meta", {}).get("href"):
                parents[item_id] = self._entity_id(href)

        # Родитель может прийти на более поздней странице. Разрешаем цепочки
        # партия -> модификация -> товар после загрузки всего справочника.
        resolving: set[str] = set()
        resolved: set[str] = set()

        def inherit(item_id: str) -> None:
            if item_id in resolved:
                return
            if item_id in resolving:
                raise ValueError("Циклическая ссылка в ассортименте МойСклад")
            resolving.add(item_id)
            parent_id = parents.get(item_id)
            if parent_id in assortment:
                inherit(parent_id)
                item, parent = assortment[item_id], assortment[parent_id]
                for field in ("article", "prices", "buyPrice", "minPrice"):
                    if not item[field]:
                        item[field] = parent[field]
                for field in ("code", "name"):
                    if item["uom"][field] is None:
                        item["uom"][field] = parent["uom"][field]
            resolving.remove(item_id)
            resolved.add(item_id)

        for item_id in assortment:
            inherit(item_id)

        self.assortment = assortment
        return self.assortment

    async def get_stock_by_stores(self) -> list[StockRow]:
        return await self.make_request(
            "GET", f"{self.BASE_URL}/report/stock/bystore/current",
            params={"stockType": "freeStock"},
        )

    async def get_stocks(self):
        pass
