import asyncio
import os
import unittest
from unittest.mock import AsyncMock, patch

from aiohttp import ClientSession
from apscheduler.events import EVENT_SCHEDULER_SHUTDOWN
from fastapi import FastAPI

with patch.dict(os.environ, {"MS_STORES": "{}"}):
    from app.app import lifespan
    from app.ms_client import MSClient
    from app.scheduler import init_scheduler
    from app.service import StockService


class SessionLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_session_is_shared_and_closed_on_shutdown(self):
        app = FastAPI()
        with patch.object(StockService, "get_ms_stocks", new_callable=AsyncMock):
            async with lifespan(app):
                session = app.state.http_session
                client = app.state.stock_service.ms_client
                self.assertIs(client.session, session)
                self.assertFalse(session.closed)
                another_client = MSClient("another-token", session)
                self.assertIs(another_client.session, client.session)
                self.assertNotEqual(another_client.ms_headers, client.ms_headers)
                self.assertEqual(session.timeout.total, 60)
            self.assertTrue(session.closed)

    async def test_session_is_closed_if_startup_fails(self):
        app = FastAPI()
        with patch.object(
            StockService, "get_ms_stocks", new_callable=AsyncMock,
            side_effect=RuntimeError("API unavailable"),
        ):
            with self.assertRaisesRegex(RuntimeError, "API unavailable"):
                async with lifespan(app):
                    self.fail("Application must not start after failed initialization")
        self.assertTrue(app.state.http_session.closed)

    async def test_session_is_closed_if_application_fails(self):
        app = FastAPI()
        with patch.object(StockService, "get_ms_stocks", new_callable=AsyncMock):
            with self.assertRaisesRegex(RuntimeError, "application failed"):
                async with lifespan(app):
                    raise RuntimeError("application failed")
        self.assertTrue(app.state.http_session.closed)

    async def test_closed_session_is_not_recreated_by_client(self):
        session = ClientSession()
        client = MSClient("test-token", session)
        await session.close()
        with self.assertRaisesRegex(RuntimeError, "Session is closed"):
            await client.make_request("GET", "https://example.test")
        self.assertIs(client.session, session)

    async def test_scheduler_reuses_existing_service(self):
        async with ClientSession() as session:
            service = StockService(MSClient("test-token", session))
            scheduler = await init_scheduler(service)
            try:
                job = scheduler.get_job("update_stock")
                self.assertIs(job.func.__self__, service)
                self.assertIs(job.func.__self__.ms_client.session, session)
                self.assertEqual(job.max_instances, 1)
                self.assertFalse(session.closed)
            finally:
                stopped = asyncio.Event()
                scheduler.add_listener(lambda event: stopped.set(), EVENT_SCHEDULER_SHUTDOWN)
                scheduler.shutdown(wait=False)
                await asyncio.wait_for(stopped.wait(), timeout=2)
            self.assertFalse(session.closed)


if __name__ == "__main__":
    unittest.main()
