import unittest
from unittest.mock import AsyncMock, Mock

from aiohttp import ClientResponseError, RequestInfo
from multidict import CIMultiDict, CIMultiDictProxy
from yarl import URL

from app.ms_client import MSClient


def item(item_id, kind="product", **fields):
    return {
        "id": item_id,
        "meta": {
            "href": f"{MSClient.BASE_URL}/entity/{kind}/{item_id}",
            "type": kind,
            "mediaType": "application/json",
        },
        "name": f"Позиция {item_id}",
        **fields,
    }


def mock_catalog(*pages):
    return AsyncMock(side_effect=[{
        "rows": [{"id": "meter", "code": "006", "name": "м"}],
    }, *pages])


class AssortmentTests(unittest.IsolatedAsyncioTestCase):
    async def test_pagination_projection_and_lookup_by_report_id(self):
        client = MSClient("test-token", session=Mock(closed=False))
        price = {"value": 12345, "currency": {"meta": {"href": "rub"}},
                 "priceType": {"id": "retail", "name": "Розница"}}
        first = item("1", article="A-1", salePrices=[price],
                     uom={"meta": {"href": f"{client.BASE_URL}/entity/uom/meter"}},
                     buyPrice={"value": 8000}, minPrice={"value": 9000},
                     description="Не сохранять", images={"rows": []})
        client.make_request = mock_catalog(
            {"meta": {"size": 1001}, "rows": [first] + [item(str(i)) for i in range(2, 1001)]},
            {"meta": {"size": 1001}, "rows": [item("1001")]},
        )
        cache = await client.update_assortment()
        self.assertIs(cache, client.assortment)
        self.assertEqual(len(cache), 1001)
        uom_call = client.make_request.call_args_list[0]
        self.assertEqual(uom_call.args, ("GET", f"{client.BASE_URL}/entity/uom"))
        self.assertEqual(uom_call.kwargs, {
            "params": {"limit": 1000, "offset": 0},
        })
        for call, offset in zip(client.make_request.call_args_list[1:], (0, 1000)):
            self.assertEqual(call.args, ("GET", f"{client.BASE_URL}/entity/assortment"))
            self.assertEqual(call.kwargs["params"], {
                "limit": 1000, "offset": offset,
                "filter": "type=product;type=variant;type=bundle",
                "stockMode": "all",
            })
            self.assertNotIn("headers", call.kwargs)
        self.assertEqual(client.get_assortment_by_id("1"), {
            "meta": first["meta"], "article": "A-1", "name": "Позиция 1",
            "prices": {"retail": price}, "buyPrice": {"value": 8000},
            "minPrice": {"value": 9000}, "uom": {"code": "006", "name": "м"},
        })
        self.assertIsNone(client.get_assortment_by_id("unknown"))

    async def test_variant_and_consignment_inherit_parent_fields_across_pages(self):
        client = MSClient("test-token", session=Mock(closed=False))
        parent = item("p", article="P-1", salePrices=[{
            "value": 15000, "priceType": {"id": "retail"},
        }], uom={"meta": {"href": f"{client.BASE_URL}/entity/uom/meter"}})
        variant = item("v", "variant", product={"meta": parent["meta"]}, salePrices=[{
            "value": 0, "priceType": {"id": "retail"},
        }])
        party = item("c", "consignment", assortment={"meta": variant["meta"]})
        client.make_request = mock_catalog(
            {"meta": {"size": 3}, "rows": [party, variant]},
            {"meta": {"size": 3}, "rows": [parent]},
        )
        cache = await client.update_assortment()
        for key in ("v", "c"):
            self.assertEqual(cache[key]["article"], "P-1")
            self.assertEqual(cache[key]["uom"], {"code": "006", "name": "м"})
            self.assertEqual(cache[key]["prices"]["retail"]["value"], 0)
            self.assertEqual(cache[key]["meta"]["type"], "variant" if key == "v" else "consignment")
            self.assertEqual(cache[key]["name"], f"Позиция {key}")

    async def test_optional_fields(self):
        client = MSClient("test-token", session=Mock(closed=False))
        client.make_request = mock_catalog({"rows": [item("p", salePrices=None)]})
        cache = await client.update_assortment()
        self.assertEqual(cache["p"]["article"], "")
        self.assertEqual(cache["p"]["prices"], {})
        self.assertIsNone(cache["p"]["buyPrice"])
        self.assertEqual(cache["p"]["uom"], {"code": None, "name": None})

    async def test_failed_refresh_preserves_cache(self):
        client = MSClient("test-token", session=Mock(closed=False))
        client.make_request = mock_catalog({"rows": [item("old")]})
        previous = await client.update_assortment()
        client.make_request = mock_catalog(
            {"meta": {"size": 2}, "rows": [item("new")]}, RuntimeError("API unavailable"),
        )
        with self.assertRaisesRegex(RuntimeError, "API unavailable"):
            await client.update_assortment()
        self.assertIs(client.assortment, previous)
        self.assertIsNone(client.get_assortment_by_id("new"))

    async def test_empty_refresh_clears_cache(self):
        client = MSClient("test-token", session=Mock(closed=False))
        client.make_request = mock_catalog({"rows": [item("p")]})
        await client.update_assortment()
        client.make_request = mock_catalog({"meta": {"size": 0}, "rows": []})
        self.assertEqual(await client.update_assortment(), {})

    async def test_next_page_without_size(self):
        client = MSClient("test-token", session=Mock(closed=False))
        client.make_request = mock_catalog(
            {"meta": {"nextHref": "next"}, "rows": [item("a")]},
            {"rows": [item("b")]},
        )
        self.assertEqual(len(await client.update_assortment()), 2)
        self.assertEqual(client.make_request.call_args.kwargs["params"]["offset"], 1)

    async def test_incomplete_page_does_not_publish_cache(self):
        client = MSClient("test-token", session=Mock(closed=False))
        client.make_request = mock_catalog(
            {"meta": {"size": 2}, "rows": [item("p")]},
            {"meta": {"size": 2}, "rows": []},
        )
        with self.assertRaises(ValueError):
            await client.update_assortment()
        self.assertEqual(client.assortment, {})


class StockTests(unittest.IsolatedAsyncioTestCase):
    async def test_current_report_is_list_and_matches_assortment(self):
        client = MSClient("test-token", session=Mock(closed=False))
        client.make_request = mock_catalog({"rows": [item("p")]})
        await client.update_assortment()
        rows = [
            {"assortmentId": "p", "storeId": "s", "freeStock": 4.5},
            {"assortmentId": "p", "storeId": None, "freeStock": -5},
            {"assortmentId": "p", "storeId": "s2", "freeStock": 0},
        ]
        client.make_request = AsyncMock(return_value=rows)
        self.assertIs(await client.get_stock_by_stores(), rows)
        client.make_request.assert_awaited_once_with(
            "GET", f"{client.BASE_URL}/report/stock/bystore/current",
            params={"stockType": "freeStock"},
        )
        for row in rows:
            self.assertEqual(client.get_assortment_by_id(row["assortmentId"])["name"], "Позиция p")

class RequestTests(unittest.IsolatedAsyncioTestCase):
    async def test_json_params_auth_and_shared_session_ownership(self):
        client = MSClient("test-token", session=Mock(closed=False))
        response = Mock()
        response.json = AsyncMock(return_value={"rows": []})
        context = AsyncMock()
        context.__aenter__.return_value = response
        session = Mock(closed=False)
        session.request.return_value = context
        session.close = AsyncMock()
        client.session = session
        result = await client.make_request(
            "GET", "https://example.test", params={"offset": 100},
        )
        self.assertEqual(result, {"rows": []})
        response.raise_for_status.assert_called_once_with()
        session.request.assert_called_once_with(
            method="GET", url="https://example.test", json=None,
            params={"offset": 100}, headers=client.ms_headers,
        )
        self.assertNotIn("X-Lognex-Remap-Beta-Feature", client.ms_headers)
        session.close.assert_not_awaited()

    async def test_http_error_is_propagated_before_reading_json(self):
        client = MSClient("test-token", session=Mock(closed=False))
        response = Mock()
        response.json = AsyncMock()
        request_info = RequestInfo(URL("https://example.test"), "GET", CIMultiDictProxy(CIMultiDict()))
        response.raise_for_status.side_effect = ClientResponseError(request_info, (), status=401)
        context = AsyncMock()
        context.__aenter__.return_value = response
        client.session = Mock(closed=False)
        client.session.request.return_value = context
        with self.assertRaises(ClientResponseError):
            await client.make_request("GET", "https://example.test")
        response.json.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
