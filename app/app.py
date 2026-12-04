from fastapi import FastAPI
from app.routes import router
import uvicorn
from contextlib import asynccontextmanager
from app.service import StockService
from app.config import Config
from aiohttp import ClientSession, ClientTimeout
from app.ms_client import MSClient
from app.scheduler import init_scheduler

@asynccontextmanager
async def lifespan(app: FastAPI):
    session = ClientSession(timeout=ClientTimeout(total=60))
    try:
        ms_client = MSClient(token_ms=Config.ms_token, session=session)
        stock_service = StockService(ms_client=ms_client)
        app.state.http_session = session
        app.state.stock_service = stock_service
        await stock_service.get_ms_stocks()
        await init_scheduler(stock_service=stock_service)
        yield
    finally:
        # Выполняется и при ошибке до yield, и при остановке приложения.
        await session.close()


app = FastAPI(lifespan=lifespan)
app.include_router(router)

if __name__ == "__main__":
    uvicorn.run("app.app:app", port=8000, reload=True)


